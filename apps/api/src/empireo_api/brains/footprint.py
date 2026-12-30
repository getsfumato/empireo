"""What a hosted brain occupies in the registry: every blob its tags reach, by digest (ADR-0016).

It reads manifests as OCI documents, not as brains, so whatever was pushed counts. A size is the one the registry has
for the blob: the one written in a manifest is whatever its publisher wrote there.
"""

from __future__ import annotations

import asyncio
import functools
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from typing import Any

from boltzmann.branches import BRANCH_TAG_PREFIX
from boltzmann.exceptions import ReferenceNotFoundError
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from empireo_api.brains.clients import RegistryAccess, access_for, hosted_access
from empireo_api.db import Brain
from empireo_api.db.base import utcnow
from empireo_api.db.models import BrainFootprint
from empireo_api.registry_token.keys import SigningKey

ACCEPT = ", ".join(
    (
        "application/vnd.oci.image.manifest.v1+json",
        "application/vnd.oci.image.index.v1+json",
        "application/vnd.docker.distribution.manifest.v2+json",
        "application/vnd.docker.distribution.manifest.list.v2+json",
    )
)


class FootprintError(Exception):
    """The registry did not answer everything. Nothing is written: half a count would read as room left."""


@dataclass(frozen=True)
class Footprint:
    blobs: dict[str, int]
    branches: int


DIGEST = re.compile(r"sha(?:256|384|512):[0-9a-f]{64,128}")
ESCAPED = re.compile(r"\\u00([0-7][0-9a-fA-F])")


def _fields(document: Any) -> dict[str, list[Any]]:
    """An object's fields, each as a list. The registry reads a field's name in any case, so `Layers` is `layers`."""
    found: dict[str, list[Any]] = {}
    for name, value in document.items() if isinstance(document, dict) else ():
        found.setdefault(name.casefold(), []).extend(value if isinstance(value, list) else [value])
    return found


def references(content: bytes) -> tuple[set[str], set[str]]:
    """The blobs and the manifests a manifest refers to, as the registry reads it."""
    try:
        # numbers stay text: Python refuses to read a very long one
        fields = _fields(json.loads(content, parse_int=str))
    except (ValueError, RecursionError):
        # the registry took it and this parser does not: whatever it names is asked for as both
        text = ESCAPED.sub(lambda m: chr(int(m[1], 16)), content.decode("utf-8", "replace"))
        named = set(DIGEST.findall(text))
        return named, named

    def digests(*names: str) -> set[str]:
        listed = (item for name in names for item in fields.get(name, []))
        return {
            d for item in listed for d in _fields(item).get("digest", []) if isinstance(d, str) and DIGEST.fullmatch(d)
        }

    return digests("config", "layers"), digests("manifests")


def read_footprint(access: RegistryAccess, known: Mapping[str, int], default_tag: str = "latest") -> Footprint:
    """Blocking; run it in a thread. `known` are sizes already asked for: a digest never changes size."""
    registry = access.client.registry
    host, _, name = access.repository.partition("/")
    base = f"{registry.prefix}://{host}/v2/{name}"
    # without the client's own retries, which wait minutes on a 500: the job tries again by itself
    ask = getattr(type(registry).do_request, "__wrapped__", type(registry).do_request)
    try:
        tags = asyncio.run(access.client.list_tags(access.repository))
    except ReferenceNotFoundError:
        return Footprint({}, 0)  # nothing was pushed yet

    blobs: dict[str, int] = {}
    layers: set[str] = set()
    read: set[str] = set()
    waiting = list(tags)
    while waiting:
        reference = waiting.pop()
        if reference in read:
            continue
        read.add(reference)
        answer = ask(registry, f"{base}/manifests/{reference}", "GET", headers={"Accept": ACCEPT})
        if answer.status_code == 404:
            continue  # deleted since it was listed
        if answer.status_code != 200 and reference not in tags:
            continue  # what a document names need not be a manifest, and the registry answers 500 for a blob
        if answer.status_code != 200:
            raise FootprintError(f"manifest {reference}: {answer.status_code}")
        digest = "sha256:" + sha256(answer.content).hexdigest()
        if digest in blobs:
            continue  # another tag of the same manifest
        blobs[digest] = len(answer.content)
        named, manifests = references(answer.content)
        layers |= named
        waiting.extend(manifests)
    for digest in layers - blobs.keys():
        size = known.get(digest)
        if size is None:
            answer = ask(registry, f"{base}/blobs/{digest}", "HEAD", headers={})
            if answer.status_code == 404:
                continue  # it names a blob that is not here: it takes no room
            length = answer.headers.get("Content-Length", "")
            if answer.status_code != 200 or not length.isdecimal():
                raise FootprintError(f"blob {digest}: {answer.status_code}")
            size = int(length)
        blobs[digest] = size
    return Footprint(blobs, sum(tag.startswith(BRANCH_TAG_PREFIX) for tag in {*tags} - {default_tag}))


async def write_footprint(session: AsyncSession, brain_id: Any, found: Footprint, at: datetime) -> None:
    """Keep the newest: of two that ran at once, the one that started later saw every push the other did."""
    row = insert(BrainFootprint).values(brain_id=brain_id, blobs=found.blobs, branches=found.branches, measured_at=at)
    new = row.excluded
    await session.execute(
        row.on_conflict_do_update(
            index_elements=[BrainFootprint.brain_id],
            set_={"blobs": new.blobs, "branches": new.branches, "measured_at": new.measured_at},
            where=BrainFootprint.measured_at < new.measured_at,
        )
    )
    await session.commit()


async def measure_brain(session: AsyncSession, brain: Brain, key: SigningKey | None) -> Footprint | None:
    """Its drafts count too. None for a brain that lives in a registry of somebody else: it takes no room here,
    and neither would a temporary draft of that brain."""
    if brain.provider != "hosted":
        return None
    at = utcnow()
    brain_id, default_tag, drafts = brain.id, brain.default_tag, brain.draft_repository
    access = await access_for(session, brain, key)
    before = await session.get(BrainFootprint, brain_id)
    known = dict(before.blobs) if before else {}
    await session.commit()  # no transaction stays open while the registry is read
    # this client is only for this count: a registry that stops answering must not hold the thread
    session_ = access.client.registry.session
    session_.request = functools.partial(session_.request, timeout=30)
    found = await asyncio.to_thread(read_footprint, access, known, default_tag)
    if drafts is not None and key is not None:
        pending = hosted_access(drafts, key, timeout=30)
        more = await asyncio.to_thread(read_footprint, pending, {**known, **found.blobs})
        found = Footprint({**found.blobs, **more.blobs}, found.branches)
    await write_footprint(session, brain_id, found, at)
    return found
