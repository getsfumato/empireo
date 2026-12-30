"""Publish an already signed, verified fast-forward to an exclusively managed repository."""

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from boltzmann.authenticity import sshsig
from boltzmann.authenticity.record import SignatureRecord
from boltzmann.blocks.provenance import Actor
from boltzmann.brain import Brain
from boltzmann.distribution.manifest import Descriptor, build_signature_manifest
from boltzmann.distribution.media_types import MANIFEST_MEDIA_TYPE
from fastapi import HTTPException

from empireo_api.brains.clients import hosted_access
from empireo_api.brains.reader import gateway
from empireo_api.brains.reader.service import READER_ACTOR, _PinnedPull
from empireo_api.settings import settings


def enabled(repository: str, confirmation: str) -> None:
    if (
        not settings.promotion_enabled
        or repository not in settings.protected_repositories
        or repository.partition("/")[0] != settings.registry_host
        or confirmation not in ("passkey", "ssh")
        or (confirmation == "ssh" and not settings.allow_ssh_approval)
        or (confirmation == "passkey" and not settings.passkey_origin)
    ):
        raise HTTPException(403, {"code": "promotion_disabled"})


def refused():
    return HTTPException(422, {"code": "signature_refused"})


def load_verified(root: Path, access, tag, digest):
    manifest = asyncio.run(access.client.resolve(access.repository, tag))
    if str(manifest.digest) != digest:
        raise gateway.changed()
    if manifest.config.size + sum(layer.size for layer in manifest.layers) > settings.max_brain_bytes:
        raise HTTPException(413, {"code": "too_large"})
    brain = Brain.open(root, actor=Actor(**READER_ACTOR))
    asyncio.run(brain.pull(_PinnedPull(access.client, manifest), access.repository, tag))
    if not brain.verify():
        raise refused()
    return brain, manifest


def verify_offer(base, draft, record: SignatureRecord):
    """The offered signature cannot itself grant authority or approve a new trust root."""
    head, proposed = base.snapshot(), draft.snapshot()
    if proposed.digest != record.snapshot or proposed.trust_root != head.trust_root:
        raise refused()
    if head.digest == proposed.digest or head.digest not in draft.reachable_history():
        raise gateway.changed()
    if head.trust_root and base.authenticate().state.value != "authorized":
        raise refused()
    if sshsig.verify(record.parsed, proposed.canonical_bytes()).fingerprint != record.key:
        raise refused()
    draft.add_signature(record)
    report = draft.authenticate()
    if report.undetermined or (head.trust_root and report.state.value != "authorized"):
        raise refused()
    if head.trust_root and not any(v.is_valid and v.embedded_key == record.key for v in report.signatures):
        raise refused()


def prepare(root, key, job, brain, item, record):
    base = hosted_access(item.repository, key, timeout=20)
    source = hosted_access(brain.draft_repository, key, timeout=20)
    target, _ = load_verified(root / "base", base, job.tag, job.manifest_digest)
    draft, manifest = load_verified(root / "draft", source, f"ingest-{job.upstream_id.hex}", item.draft_digest)
    verify_offer(target, draft, record)
    return draft, manifest


def publish(key, job, brain, item, record, draft, manifest, authorize):
    """Write referrer first. A crash can leave unattached metadata but never an unsigned target tag."""
    enabled(item.repository, item.confirmation)
    target = hosted_access(item.repository, key, ("pull", "push"), timeout=20)
    source = hosted_access(brain.draft_repository, key, timeout=20)
    subject = Descriptor(media_type=MANIFEST_MEDIA_TYPE, digest=manifest.digest, size=len(manifest.to_bytes()))
    signature = build_signature_manifest(
        record_digest=record.digest,
        record_size=len(record.canonical_bytes()),
        key=record.key,
        snapshot=record.snapshot,
        subject=subject,
    )
    remote = target.client
    asyncio.run(remote.push_referrer(target.repository, signature, draft.store))
    # ORAS uploads missing blobs inside push. Guard the manifest PUT itself,
    # after those potentially long transfers. This registry is private to the call.
    registry = remote.registry
    request = registry.do_request
    path = f"/v2/{target.repository.partition('/')[2]}/manifests/{job.tag}"

    def guarded(url, method, *args, **kwargs):
        if method.upper() == "PUT" and "/manifests/" in urlsplit(url).path:
            if urlsplit(url).path != path or kwargs.get("data") != manifest.to_bytes():
                raise gateway.changed()
            authorize(source, target)
        return request(url, method, *args, **kwargs)

    registry.do_request = guarded
    actual = asyncio.run(remote.push(target.repository, job.tag, manifest, draft.store))
    if str(actual) != item.draft_digest:
        raise gateway.changed()


def workspace():
    return TemporaryDirectory(prefix="empireo-promote-")
