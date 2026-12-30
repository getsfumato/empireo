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


def confirmation_ready(confirmation: str) -> bool:
    return confirmation in ("passkey", "ssh") and not (
        (confirmation == "ssh" and not settings.allow_ssh_approval)
        or (confirmation == "passkey" and not settings.passkey_origin)
    )


def enabled(repository: str, confirmation: str) -> None:
    if (
        not settings.promotion_enabled
        or repository not in settings.protected_repositories
        or repository.partition("/")[0] != settings.registry_host
        or not confirmation_ready(confirmation)
    ):
        raise HTTPException(403, {"code": "promotion_disabled"})


def allowed(brain, confirmation: str) -> None:
    """Hosted publication stays exclusive. BYO publication uses the external runtime flag."""
    if getattr(brain, "provider", "hosted") == "external":
        if not settings.external_runtime_enabled or not confirmation_ready(confirmation):
            raise HTTPException(403, {"code": "promotion_disabled"})
        return
    enabled(brain.repository if hasattr(brain, "repository") else brain, confirmation)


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


def prepare(root, key, job, brain, item, record, *, base=None, source=None):
    base = base or hosted_access(item.repository, key, timeout=20)
    source = source or hosted_access(brain.draft_repository, key, timeout=20)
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


def _signature_manifest(record, manifest):
    subject = Descriptor(media_type=MANIFEST_MEDIA_TYPE, digest=manifest.digest, size=len(manifest.to_bytes()))
    return build_signature_manifest(
        record_digest=record.digest,
        record_size=len(record.canonical_bytes()),
        key=record.key,
        snapshot=record.snapshot,
        subject=subject,
    )


def _push_manifest_by_digest(remote, repository, manifest, store):
    """Upload missing blobs, then PUT the manifest at its digest."""
    container = remote.registry.get_container(f"{repository}:latest")
    for descriptor in [manifest.config, *manifest.layers]:
        layer = descriptor.model_dump(mode="json", by_alias=True, exclude_defaults=False, exclude_none=True)
        if not descriptor.annotations:
            layer.pop("annotations", None)
        if remote.registry.blob_exists(layer, container):
            continue
        remote._authorize_write(repository)
        with remote._as_file(descriptor, store) as path:
            response = remote.registry.upload_blob(str(path), container, layer)
        remote._confirm_blob(response, descriptor, layer, container)
    payload = manifest.to_bytes()
    digest = str(manifest.digest)
    remote._authorize_write(repository)
    response = remote.registry.do_request(
        remote._manifest_url(repository, digest),
        "PUT",
        headers={"Content-Type": MANIFEST_MEDIA_TYPE},
        data=payload,
    )
    if response.status_code not in (200, 201, 202):
        raise gateway.changed()
    stored = response.headers.get("Docker-Content-Digest")
    if stored is not None and stored != digest:
        raise gateway.changed()
    return digest


def publish_external(job, item, record, draft, manifest, target, authorize, *, if_match=False):
    """Copy the signed snapshot by digest, then move the tag only after the caller rechecks the live head."""
    remote = target.client
    signature = _signature_manifest(record, manifest)
    asyncio.run(remote.push_referrer(target.repository, signature, draft.store))
    _push_manifest_by_digest(remote, target.repository, manifest, draft.store)
    registry = remote.registry
    request = registry.do_request
    path = f"/v2/{target.repository.partition('/')[2]}/manifests/{job.tag}"

    def guarded(url, method, *args, **kwargs):
        if method.upper() == "PUT" and "/manifests/" in urlsplit(url).path:
            if urlsplit(url).path != path or kwargs.get("data") != manifest.to_bytes():
                raise gateway.changed()
            authorize()
            if if_match:
                headers = dict(kwargs.get("headers") or {})
                headers["If-Match"] = job.manifest_digest
                kwargs["headers"] = headers
        return request(url, method, *args, **kwargs)

    registry.do_request = guarded
    actual = asyncio.run(remote.push(target.repository, job.tag, manifest, draft.store))
    if str(actual) != item.draft_digest:
        raise gateway.changed()


def mirror_review_base(root, source, target, tag, digest):
    """Copy the pinned external head onto Empireo's registry so the released CLI can review it."""
    brain, manifest = load_verified(root, source, tag, digest)
    asyncio.run(target.client.push(target.repository, tag, manifest, brain.store))
    referrers = getattr(source.client, "referrers", None)
    push_referrer = getattr(target.client, "push_referrer", None)
    if referrers is None or push_referrer is None:
        return
    listing = asyncio.run(referrers(source.repository, manifest.digest))
    pull_referrer = getattr(source.client, "pull_referrer", None)
    if pull_referrer is None:
        return
    for item in listing:
        signature = asyncio.run(pull_referrer(source.repository, item.digest))
        asyncio.run(push_referrer(target.repository, signature, brain.store))


def workspace():
    return TemporaryDirectory(prefix="empireo-promote-")
