"""What a hosted brain occupies in the registry: every blob its tags reach, by digest (ADR-0016).

It reads manifests as OCI documents, not as brains, so whatever was pushed counts. A size is the one the registry has
for the blob: the one written in a manifest is whatever its publisher wrote there.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from typing import Any

from boltzmann.branches import BRANCH_TAG_PREFIX
from boltzmann.exceptions import ReferenceNotFoundError
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from empireo_api.brains.clients import RegistryAccess, access_for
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


def _digests(document: Any, field: str) -> list[str]:
    given = document.get(field) if isinstance(document, dict) else None
    listed = given if isinstance(given, list) else [given]
    return [d["digest"] for d in listed if isinstance(d, dict) and isinstance(d.get("digest"), str)]


def read_footprint(access: RegistryAccess, known: Mapping[str, int]) -> Footprint:
    """Blocking; run it in a thread. `known` are sizes already asked for: a digest never changes size."""
    registry = access.client.registry
    host, _, name = access.repository.partition("/")
    base = f"{registry.prefix}://{host}/v2/{name}"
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
        answer = registry.do_request(f"{base}/manifests/{reference}", "GET", headers={"Accept": ACCEPT})
        if answer.status_code == 404:
            continue  # deleted since it was listed
        if answer.status_code != 200:
            raise FootprintError(f"manifest {reference}: {answer.status_code}")
        digest = "sha256:" + sha256(answer.content).hexdigest()
        if digest in blobs:
            continue  # another tag of the same manifest
        blobs[digest] = len(answer.content)
        document = answer.json()
        layers.update(_digests(document, "config"), _digests(document, "layers"))
        waiting.extend(_digests(document, "manifests"))
    for digest in layers - blobs.keys():
        size = known.get(digest)
        if size is None:
            answer = registry.do_request(f"{base}/blobs/{digest}", "HEAD", headers={})
            if answer.status_code == 404:
                continue  # it names a blob that is not here: it takes no room
            length = answer.headers.get("Content-Length", "")
            if answer.status_code != 200 or not length.isdecimal():
                raise FootprintError(f"blob {digest}: {answer.status_code}")
            size = int(length)
        blobs[digest] = size
    return Footprint(blobs, sum(tag.startswith(BRANCH_TAG_PREFIX) for tag in set(tags)))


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
    """None for a brain that lives in a registry of somebody else: it takes no room here."""
    if brain.provider != "hosted":
        return None
    at = utcnow()
    brain_id = brain.id
    access = await access_for(session, brain, key)
    before = await session.get(BrainFootprint, brain_id)
    known = dict(before.blobs) if before else {}
    await session.commit()  # no transaction stays open while the registry is read
    found = await asyncio.to_thread(read_footprint, access, known)
    await write_footprint(session, brain_id, found, at)
    return found
