"""The cheap index: what a brain's repository holds, read from the registry without installing the brain.

Per tag: the manifest (modules, counts, Merkle roots, protocol and schema versions), the snapshot document that
is its config (parents, trust root, labels), the history layer when it travels (every snapshot document of the
chain), and the signature manifests that refer to the brain manifest (each verified over the snapshot it names).
Network work runs in a thread with its own event loop, since the SDK's client is synchronous underneath; the
database writes happen on the API's loop afterwards.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from empireo_api.brains.clients import RegistryAccess, access_for, hosted_access
from empireo_api.db import Brain, BrainHead, IndexedSnapshot, Signature, SshKey, TrustRootKey
from empireo_api.db.base import utcnow
from empireo_api.locks import JobLock
from empireo_api.registry_token.keys import SigningKey
from empireo_api.settings import settings

log = logging.getLogger("empireo.index")

# A sync request waits this long for the repository lock, matching the worker job timeout.
_INDEX_LOCK_WAIT_S = 30 * 60


class IndexLockLost(Exception):
    """The per-repository lock disappeared while the index was running, or never arrived in time."""

    def __init__(self, repository: str) -> None:
        self.repository = repository
        super().__init__(f"the index lock for {repository} was lost")


@dataclass
class SignatureData:
    referrer_digest: str
    snapshot_digest: str
    fingerprint: str
    scopes: list[str]
    record_digest: str
    outcome: str  # valid | invalid | unreadable | other_snapshot


@dataclass
class TrustedKeyData:
    fingerprint: str
    public_key: str
    subject: str | None
    scopes: list[str]
    since: int
    retired_from: int | None
    compromised_from: str | None
    active: bool


@dataclass
class SnapshotData:
    digest: str
    parents: list[str]
    created_at: datetime | None
    labels: dict[str, Any] | None
    trust_root_digest: str | None
    block_count: int
    modules: dict[str, Any]


@dataclass
class HeadData:
    tag: str
    manifest_digest: str
    snapshot_digest: str
    protocol_version: int | None
    schema_versions: dict[str, Any] | None
    trust_root_digest: str | None
    module_summary: dict[str, Any]
    history_count: int | None
    signatures: list[SignatureData] = field(default_factory=list)
    trust_root_keys: list[TrustedKeyData] = field(default_factory=list)


@dataclass
class IndexResult:
    heads: dict[str, HeadData] = field(default_factory=dict)
    snapshots: dict[str, SnapshotData] = field(default_factory=dict)
    tags: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    errors: dict[str, str] = field(default_factory=dict)


# ------------------------------------------------------------------------------------------------ network


def service_client(repository_name: str, key: SigningKey):
    """Kept for callers that only know the hosted registry."""
    return hosted_access(f"{settings.registry_host}/{repository_name}", key).client


async def _fetch(client: Any, repository: str, tags: list[str] | None) -> IndexResult:
    from boltzmann.authenticity import sshsig
    from boltzmann.authenticity.record import SignatureRecord
    from boltzmann.distribution.layers import unpack_history
    from boltzmann.distribution.media_types import SIGNATURE_MEDIA_TYPE
    from boltzmann.module.snapshot import Snapshot
    from boltzmann.store.memory import MemoryBlockStore

    result = IndexResult()
    store = MemoryBlockStore()
    try:
        result.tags = await client.list_tags(repository)
    except Exception as exc:  # noqa: BLE001 - reported, not raised: the index is best effort per tag
        result.errors["tags"] = str(exc)
    wanted = tags or [t for t in result.tags if not t.startswith("sha256-")]

    def snapshot_doc(digest: Any) -> Snapshot | None:
        """The document under a digest the store holds (an OciDigest, never a string: the store keys by type)."""
        try:
            return Snapshot.from_document(store.get_bytes(digest))
        except Exception:  # noqa: BLE001
            return None

    for tag in wanted:
        try:
            manifest = await client.resolve(repository, tag)
            await client.pull_blob(repository, manifest.config.digest, store)
            head_snapshot = Snapshot.from_document(store.get_bytes(manifest.config.digest))
            annotations = manifest.annotations or {}
            schema_versions = None
            if raw := annotations.get("ai.gaussia.boltzmann.schema-versions"):
                import json

                try:
                    schema_versions = json.loads(raw)
                except ValueError:
                    schema_versions = None
            summary: dict[str, Any] = {}
            for layer in manifest.layers:
                kind = layer.memory_type
                if kind is None or layer.is_history:
                    continue
                entry = summary.setdefault(str(kind), {})
                if layer.is_vector_index:
                    entry["index_size"] = layer.size
                    entry["index_digest"] = str(layer.digest)
                else:
                    entry.update(
                        {
                            "size": layer.size,
                            "digest": str(layer.digest),
                            "block_count": int(layer.annotations.get("ai.gaussia.boltzmann.block-count", 0) or 0),
                            "root": layer.annotations.get("ai.gaussia.boltzmann.merkle-root"),
                            "layout": layer.annotations.get("ai.gaussia.boltzmann.merkle-layout"),
                            "embedding_model": layer.annotations.get("ai.gaussia.boltzmann.embedding-model"),
                        }
                    )
            history_count = None
            if manifest.history is not None:
                try:
                    await client.pull_blob(repository, manifest.history.digest, store)
                    digests = unpack_history(store.get_bytes(manifest.history.digest), store)
                    # The SDK also reports reachable parents missing from the archive.
                    # Only short-circuit pagination when this archive covers the whole graph.
                    archived = {head_snapshot.digest, *digests}
                    complete = set(head_snapshot.parents) <= archived
                    for digest in digests:
                        doc = snapshot_doc(digest)
                        if doc is not None:
                            result.snapshots[str(doc.digest)] = _snapshot_data(doc)
                            if not set(doc.parents) <= archived:
                                complete = False
                        else:
                            complete = False
                    if complete:
                        history_count = len(archived)
                except Exception as exc:  # noqa: BLE001
                    result.errors[f"{tag}:history"] = str(exc)
            result.snapshots[str(head_snapshot.digest)] = _snapshot_data(head_snapshot)
            head = HeadData(
                tag=tag,
                manifest_digest=str(manifest.digest),
                snapshot_digest=str(head_snapshot.digest),
                protocol_version=int(
                    annotations.get("ai.gaussia.boltzmann.protocol-version") or head_snapshot.boltzmann
                ),
                schema_versions=schema_versions,
                trust_root_digest=str(head_snapshot.trust_root.digest) if head_snapshot.trust_root else None,
                module_summary=summary,
                history_count=history_count,
            )
            if head_snapshot.trust_root is not None:
                root = head_snapshot.trust_root
                for entry in root.keys:
                    head.trust_root_keys.append(
                        TrustedKeyData(
                            fingerprint=entry.fingerprint,
                            public_key=entry.key.authorized_key,
                            subject=entry.subject,
                            scopes=[str(s) for s in entry.scopes],
                            since=entry.since,
                            retired_from=entry.retired_from,
                            compromised_from=str(entry.compromised_from) if entry.compromised_from else None,
                            active=not root.is_retired(entry),
                        )
                    )
            try:
                referrers = await client.referrers(repository, manifest.digest, artifact_type=SIGNATURE_MEDIA_TYPE)
            except Exception as exc:  # noqa: BLE001
                result.errors[f"{tag}:referrers"] = str(exc)
                referrers = []
            for descriptor in referrers:
                try:
                    signature_manifest = await client.pull_referrer(repository, descriptor.digest)
                    await client.pull_blob(repository, signature_manifest.record.digest, store)
                    record = SignatureRecord.from_document(store.get_bytes(signature_manifest.record.digest))
                except Exception as exc:  # noqa: BLE001
                    head.signatures.append(
                        SignatureData(str(descriptor.digest), "", "", [], "", f"unreadable: {exc}"[:32])
                    )
                    continue
                covered = snapshot_doc(record.snapshot)
                if covered is None:
                    outcome = "other_snapshot"
                else:
                    try:
                        key = sshsig.verify(record.parsed, covered.canonical_bytes())
                        outcome = "valid" if key.fingerprint == record.key else "key_mismatch"
                    except Exception:  # noqa: BLE001
                        outcome = "invalid"
                head.signatures.append(
                    SignatureData(
                        referrer_digest=str(descriptor.digest),
                        snapshot_digest=str(record.snapshot),
                        fingerprint=record.key,
                        scopes=[str(s) for s in record.scopes],
                        record_digest=str(record.digest),
                        outcome=outcome,
                    )
                )
            result.heads[tag] = head
        except Exception as exc:  # noqa: BLE001
            if "validation error for Snapshot" in str(exc) or "not a manifest" in str(exc):
                # a tag that is not a brain (the CLI's registry-check probe, for one): nothing to index, no error
                result.skipped.append(tag)
                continue
            result.errors[tag] = str(exc)
    return result


def _snapshot_data(doc: Any) -> SnapshotData:
    created = None
    try:
        created = datetime.fromisoformat(str(doc.created_at).replace("Z", "+00:00"))
    except ValueError:
        created = None
    return SnapshotData(
        digest=str(doc.digest),
        parents=[str(p) for p in doc.parents],
        created_at=created,
        labels=dict(doc.labels) if doc.labels else None,
        trust_root_digest=str(doc.trust_root.digest) if doc.trust_root else None,
        block_count=doc.block_count,
        modules={
            str(kind): {
                "block_count": ref.block_count,
                "root": str(ref.root),
                "composition": str(ref.composition),
                "embedding_model": ref.embedding_model,
                "tombstones": len(ref.tombstones or []),
            }
            for kind, ref in doc.modules.items()
        },
    )


def fetch_index(access: RegistryAccess, tags: list[str] | None) -> IndexResult:
    """Blocking: resolve everything the index needs through one registry access. Run it in a thread."""
    return asyncio.run(_fetch(access.client, access.repository, tags))


# ------------------------------------------------------------------------------------------------ database


def head_verdict(head: HeadData) -> tuple[str, list[dict[str, Any]]]:
    """The index's reading of the head: who signed it and whether the trust root lists them. The deep verifier
    (an install) judges scopes and quorum; this says what can be said from the registry alone."""
    active = {k.fingerprint for k in head.trust_root_keys if k.active}
    covering = [s for s in head.signatures if s.snapshot_digest == head.snapshot_digest]
    signers = []
    for s in covering:
        signers.append(
            {
                "fingerprint": s.fingerprint,
                "outcome": s.outcome,
                "scopes": s.scopes,
                "in_trust_root": s.fingerprint in active,
            }
        )
    if not covering:
        return "unsigned", signers
    if any(s.outcome != "valid" for s in covering):
        return "unauthorized", signers
    if all(s.fingerprint in active for s in covering):
        return "authorized", signers
    return "unauthorized", signers


async def apply_index(session: AsyncSession, brain: Brain, result: IndexResult) -> list[BrainHead]:
    fingerprints = {s.fingerprint for h in result.heads.values() for s in h.signatures} | {
        k.fingerprint for h in result.heads.values() for k in h.trust_root_keys
    }
    owners: dict[str, Any] = {}
    if fingerprints:
        # held until the commit, the unproved ones too: a key proved or removed meanwhile waits, and then corrects what
        # is written here
        rows = await session.execute(
            select(SshKey.fingerprint, SshKey.user_id, SshKey.verified_at)
            .where(SshKey.fingerprint.in_(fingerprints))
            .order_by(SshKey.id)
            .with_for_update(read=True)
        )
        owners = {fp: uid for fp, uid, verified_at in rows if verified_at is not None}
    from boltzmann.branches import branch_for_tag

    snapshot_digests = list(result.snapshots)
    existing_snapshots: dict[str, IndexedSnapshot] = {}
    if snapshot_digests:
        existing_snapshots = {
            s.digest: s
            for s in (
                await session.execute(
                    select(IndexedSnapshot).where(
                        IndexedSnapshot.brain_id == brain.id, IndexedSnapshot.digest.in_(snapshot_digests)
                    )
                )
            ).scalars()
        }
    for digest, snapshot_data in result.snapshots.items():
        snapshot = existing_snapshots.get(digest)
        if snapshot is None:
            snapshot = IndexedSnapshot(brain_id=brain.id, digest=digest, source="history_layer")
            session.add(snapshot)
            existing_snapshots[digest] = snapshot
        snapshot.parents = snapshot_data.parents
        snapshot.created_at = snapshot_data.created_at
        snapshot.labels = snapshot_data.labels
        snapshot.trust_root_digest = snapshot_data.trust_root_digest
        snapshot.block_count = snapshot_data.block_count
        snapshot.modules = snapshot_data.modules

    heads: list[BrainHead] = []
    existing_heads = {
        h.tag: h for h in (await session.execute(select(BrainHead).where(BrainHead.brain_id == brain.id))).scalars()
    }
    referrer_digests = [
        signature.referrer_digest
        for data in result.heads.values()
        for signature in data.signatures
        if signature.snapshot_digest
    ]
    existing_signatures: dict[str, Signature] = {}
    if referrer_digests:
        existing_signatures = {
            row.referrer_digest: row
            for row in (
                await session.execute(
                    select(Signature).where(
                        Signature.brain_id == brain.id, Signature.referrer_digest.in_(referrer_digests)
                    )
                )
            ).scalars()
        }
    key_pairs = [
        (data.snapshot_digest, key.fingerprint) for data in result.heads.values() for key in data.trust_root_keys
    ]
    existing_keys: dict[tuple[str, str], TrustRootKey] = {}
    if key_pairs:
        snapshot_ids = {snapshot_digest for snapshot_digest, _ in key_pairs}
        fingerprints = {fingerprint for _, fingerprint in key_pairs}
        existing_keys = {
            (row.snapshot_digest, row.fingerprint): row
            for row in (
                await session.execute(
                    select(TrustRootKey).where(
                        TrustRootKey.brain_id == brain.id,
                        TrustRootKey.snapshot_digest.in_(snapshot_ids),
                        TrustRootKey.fingerprint.in_(fingerprints),
                    )
                )
            ).scalars()
        }
    for tag, data in result.heads.items():
        head = existing_heads.get(tag)
        if head is None:
            head = BrainHead(brain_id=brain.id, tag=tag)
            session.add(head)
        verdict, signers = head_verdict(data)
        head.manifest_digest = data.manifest_digest
        head.snapshot_digest = data.snapshot_digest
        head.branch = branch_for_tag(tag, brain.default_tag)
        head.protocol_version = data.protocol_version
        head.schema_versions = data.schema_versions
        head.trust_root_digest = data.trust_root_digest
        head.module_summary = data.module_summary
        head.history_count = data.history_count
        head.signature_refs = [s.referrer_digest for s in data.signatures]
        head.authenticity = verdict
        head.signers = signers
        head.resolved_at = utcnow()
        heads.append(head)
        snapshot_row = existing_snapshots.get(data.snapshot_digest)
        if snapshot_row is not None:
            snapshot_row.authenticity = verdict
            snapshot_row.authorized = verdict == "authorized"

        for s in data.signatures:
            if not s.snapshot_digest:
                continue
            row = existing_signatures.get(s.referrer_digest)
            if row is None:
                row = Signature(brain_id=brain.id, referrer_digest=s.referrer_digest)
                session.add(row)
                existing_signatures[s.referrer_digest] = row
            row.snapshot_digest = s.snapshot_digest
            row.key_fingerprint = s.fingerprint
            row.scopes = s.scopes
            row.record_digest = s.record_digest
            row.outcome = s.outcome
            # a signature that does not verify only claims its key
            row.user_id = owners.get(s.fingerprint) if s.outcome == "valid" else None
        for k in data.trust_root_keys:
            key_row = existing_keys.get((data.snapshot_digest, k.fingerprint))
            if key_row is None:
                key_row = TrustRootKey(
                    brain_id=brain.id, snapshot_digest=data.snapshot_digest, fingerprint=k.fingerprint
                )
                session.add(key_row)
                existing_keys[(data.snapshot_digest, k.fingerprint)] = key_row
            key_row.public_key = k.public_key
            key_row.subject = k.subject
            key_row.scopes = k.scopes
            key_row.since = k.since
            key_row.retired_from = k.retired_from
            key_row.compromised_from = k.compromised_from
            key_row.active = k.active
            key_row.user_id = owners.get(k.fingerprint)
    if "tags" not in result.errors:
        live = {tag for tag in result.tags if not tag.startswith("sha256-")}
        live.update(result.heads)
        live.update(result.skipped)
        stale = [tag for tag in existing_heads if tag not in live]
        if stale:
            await session.execute(delete(BrainHead).where(BrainHead.brain_id == brain.id, BrainHead.tag.in_(stale)))
    await session.commit()
    # a push that contains an offered snapshot merges its proposal
    from empireo_api.proposals.planner import mark_merged

    for head in heads:
        if head.tag == brain.default_tag:
            await mark_merged(session, brain, set(result.snapshots), head.snapshot_digest)
    return heads


async def index_brain(
    session: AsyncSession, brain: Brain, key: SigningKey | None, tags: list[str] | None = None
) -> IndexResult:
    """Fetch in a thread, then apply. `tags=None` indexes every tag the repository publishes.

    Every caller (the worker, `POST /sync`, and linking a brain) holds the same Redis lock for this
    repository, so two indexes cannot write it at once. The lock is refreshed while the fetch runs.
    If it disappears mid-fetch, the rows are not written and `IndexLockLost` is raised.
    """
    lock = JobLock("index", brain.repository)
    deadline = time.monotonic() + _INDEX_LOCK_WAIT_S
    started_at = utcnow()
    while time.monotonic() < deadline:
        async with lock.hold() as got:
            if not got:
                await asyncio.sleep(0.05)
                continue
            access = await access_for(session, brain, key)
            result = await asyncio.to_thread(fetch_index, access, tags)
            if lock.lost or not await lock.owned():
                log.warning("index lock expired for %s before the rows were written", brain.repository)
                raise IndexLockLost(brain.repository)
            await apply_index(session, brain, result)
            if result.errors:
                log.warning("index of %s had errors: %s", brain.repository, result.errors)
            if brain.provider == "external":
                from empireo_api.registries.sync import index_failed, record_sync_failure, record_sync_success

                if index_failed(result, brain.default_tag):
                    brain.sync_pending = True
                    await record_sync_failure(session, brain, "index_failed")
                else:
                    tag_head = result.heads.get(brain.default_tag)
                    etag = tag_head.manifest_digest if tag_head is not None else None
                    await record_sync_success(session, brain, etag, started_at=started_at)
            return result
    raise IndexLockLost(brain.repository)
