"""Untrusted scoped readers must reuse digest-derived projections without inheriting trust."""

from __future__ import annotations

import asyncio
import threading
from types import SimpleNamespace

from boltzmann.blocks.memory_type import MemoryType
from boltzmann.blocks.provenance import Actor, ActorKind
from boltzmann.brain import Brain
from boltzmann.distribution.local import LocalLayoutRegistry
from boltzmann.identity.digest import OciDigest
from boltzmann.ingest.register import RegistrationRequest
from empireo_api.brains.clients import RegistryAccess
from empireo_api.brains.reader import cache
from empireo_api.brains.reader.cache import forget, scoped_reader
from empireo_api.brains.reader.sdk import Reader
from empireo_api.brains.reader.service import install, install_root, open_service
from empireo_api.settings import settings
from spikes.structural_reader import CONTENT, REFERENCE, fixture

from tests.test_sdk_reader import signed_brain

REQUESTS = 8


def _install_published(tmp_path, monkeypatch, source, tag="latest"):
    monkeypatch.setattr(settings, "cache_dir", tmp_path / "cache")
    registry = LocalLayoutRegistry(tmp_path / "registry")
    asyncio.run(source.push(registry, REFERENCE, tag))
    digest = str(asyncio.run(registry.resolve(REFERENCE, tag)).digest)
    access = RegistryAccess(registry, REFERENCE, REFERENCE, "registry.example", False, True)
    outcome = install(access, tag, digest)
    reader = open_service(install_root(REFERENCE, digest))
    row = SimpleNamespace(repository=REFERENCE, tag=tag, signature_refs=list(outcome.signature_refs))
    return registry, access, digest, outcome, reader, row


def _unsigned_source(tmp_path):
    actor = Actor(id="author@example.org", kind=ActorKind.HUMAN)
    source = Brain.open(tmp_path / "source", actor=actor)
    source.ingest(CONTENT, RegistrationRequest(media_type="text/plain", actor=actor), fixture)
    return source


def _untrusted_baseline(reader):
    return Reader(reader.brain, trusted=False, audits=reader.audits)


def _observe(view):
    canonical = view.blocks("canonical")
    provenance = view.blocks("provenance")
    block_id = canonical["rows"][0]["block_id"]
    blob = canonical["rows"][0].get("blob")
    return {
        "canonical": canonical,
        "provenance": provenance,
        "related": view.related(block_id, limit=50),
        "history": view.history(offset=0, limit=20),
        "catalog": view.catalog_tree(),
        "has_content": view.has_content(blob) if blob else False,
        "records": view.records,
        "canonical_blobs": view.canonical_blobs,
        "verified_records": view.verified_records,
        "trusted": view.trusted,
    }


def _assert_untrusted_hides_trust(observed, trusted):
    assert observed["trusted"] is False
    assert observed["verified_records"] == {}
    assert trusted.verified_records
    for page in (observed["canonical"], observed["provenance"]):
        for row in page["rows"]:
            for claim in row.get("authorship", {}).get("claims", []):
                assert claim["actor_verified"] is False
    for commit in observed["history"]["commits"]:
        assert commit["authenticity"] == "unknown"
        assert commit["authorized"] is None
        assert commit["actors"] is None
    trusted_history = trusted.history(offset=0, limit=20)
    assert any(commit["actors"] is not None for commit in trusted_history["commits"])
    assert any(
        claim["actor_verified"]
        for row in trusted.blocks("canonical")["rows"]
        for claim in row.get("authorship", {}).get("claims", [])
    )


def test_second_tag_reuses_trusted_projections(tmp_path, monkeypatch):
    source = _unsigned_source(tmp_path)
    registry, _access, digest, _outcome, reader, row = _install_published(tmp_path, monkeypatch, source, "latest")
    asyncio.run(source.push(registry, REFERENCE, "v1.0"))
    assert str(asyncio.run(registry.resolve(REFERENCE, "v1.0")).digest) == digest

    head = SimpleNamespace(tag="v1.0", signature_refs=list(row.signature_refs))
    brain = SimpleNamespace(repository=REFERENCE)
    trusted_records = reader.records
    trusted_blobs = reader.canonical_blobs
    views = [scoped_reader(reader, row, brain, head) for _ in range(REQUESTS)]
    assert all(view is not reader and view.trusted is False for view in views)
    for view in views:
        view.blocks("canonical")
        view.related(view.blocks("canonical")["rows"][0]["block_id"], limit=10)
        view.has_content(next(iter(view.canonical_blobs)))
        assert view.records is trusted_records
        assert view.canonical_blobs is trusted_blobs
        assert view.verified_records == {}
    forget(digest)


def test_new_signature_reuses_trusted_projections(tmp_path, monkeypatch):
    source = signed_brain(tmp_path)
    registry, _access, digest, outcome, reader, row = _install_published(tmp_path, monkeypatch, source, "latest")
    from boltzmann.authenticity import Scope, SshPublicKey, rfc4253_signature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    private = Ed25519PrivateKey.generate()

    class ExtraSigner:
        public_key = SshPublicKey.parse(
            private.public_key().public_bytes(Encoding.OpenSSH, PublicFormat.OpenSSH).decode()
        )

        def sign_blob(self, data):
            return rfc4253_signature("ssh-ed25519", private.sign(data))

    source.sign(ExtraSigner(), scopes=(Scope.COMMIT,))
    asyncio.run(source.push(registry, REFERENCE, "latest"))
    assert str(asyncio.run(registry.resolve(REFERENCE, "latest")).digest) == digest
    listed = [str(item.digest) for item in asyncio.run(registry.referrers(REFERENCE, OciDigest.parse(digest)))]
    assert set(listed) != set(outcome.signature_refs)

    head = SimpleNamespace(tag="latest", signature_refs=listed)
    brain = SimpleNamespace(repository=REFERENCE)
    trusted_records = reader.records
    trusted_blobs = reader.canonical_blobs
    for _ in range(REQUESTS):
        view = scoped_reader(reader, row, brain, head)
        assert view is not reader and view.trusted is False
        view.blocks("canonical")
        view.has_content(next(iter(view.canonical_blobs)))
        assert view.records is trusted_records
        assert view.canonical_blobs is trusted_blobs
        assert view.verified_records == {}
        assert reader.verified_records
    forget(digest)


def test_untrusted_view_matches_main_and_hides_verified_data(tmp_path, monkeypatch):
    source = signed_brain(tmp_path)
    _registry, _access, digest, _outcome, reader, row = _install_published(tmp_path, monkeypatch, source, "latest")
    head = SimpleNamespace(tag="v1.0", signature_refs=list(row.signature_refs))
    brain = SimpleNamespace(repository=REFERENCE)
    view = scoped_reader(reader, row, brain, head)
    baseline = _untrusted_baseline(reader)
    observed = _observe(view)
    expected = _observe(baseline)
    assert observed == expected
    _assert_untrusted_hides_trust(observed, reader)

    matched = scoped_reader(
        reader, row, brain, SimpleNamespace(tag=row.tag, signature_refs=list(row.signature_refs))
    )
    assert matched is reader
    trusted = _observe(reader)
    assert trusted["trusted"] is True
    assert trusted["verified_records"] == reader.verified_records
    assert trusted["history"] != observed["history"]
    forget(digest)


def test_eviction_or_reinstall_drops_shared_projections(tmp_path, monkeypatch):
    source = _unsigned_source(tmp_path)
    _registry, _access, digest, _outcome, reader, row = _install_published(tmp_path, monkeypatch, source, "latest")
    head = SimpleNamespace(tag="v1.0", signature_refs=list(row.signature_refs))
    brain = SimpleNamespace(repository=REFERENCE)
    first_records = reader.records
    first_blobs = reader.canonical_blobs
    view = scoped_reader(reader, row, brain, head)
    assert view.records is first_records
    cache._services[digest] = reader
    cache._opened_at[digest] = str(install_root(REFERENCE, digest))
    forget(digest)
    assert digest not in cache._services
    reopened = open_service(install_root(REFERENCE, digest))
    assert reopened is not reader
    assert "records" not in reopened.__dict__
    assert "canonical_blobs" not in reopened.__dict__
    rebuilt = scoped_reader(reopened, row, brain, head)
    assert rebuilt.records == first_records
    assert rebuilt.canonical_blobs == first_blobs
    assert rebuilt.records is reopened.records
    assert rebuilt.records is not first_records
    forget(digest)


def test_shared_projections_are_safe_for_concurrent_untrusted_reads(tmp_path, monkeypatch):
    source = signed_brain(tmp_path)
    _registry, _access, digest, _outcome, reader, row = _install_published(tmp_path, monkeypatch, source, "latest")
    head = SimpleNamespace(tag="v1.0", signature_refs=list(row.signature_refs))
    brain = SimpleNamespace(repository=REFERENCE)
    barrier = threading.Barrier(REQUESTS)
    seen: list[tuple[object, object, object]] = []
    errors: list[BaseException] = []

    def read():
        try:
            barrier.wait(5)
            view = scoped_reader(reader, row, brain, head)
            seen.append((view.records, view.canonical_blobs, view.blocks("canonical")))
        except BaseException as exc:  # noqa: BLE001 - collect so the main thread can fail the test
            errors.append(exc)

    threads = [threading.Thread(target=read) for _ in range(REQUESTS)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert errors == []
    assert len(seen) == REQUESTS
    records, blobs, page = seen[0]
    assert all(item[0] is records and item[1] is blobs and item[2] == page for item in seen)
    assert records is reader.records
    assert blobs is reader.canonical_blobs
    assert all(claim["actor_verified"] is False for row in page["rows"] for claim in row["authorship"]["claims"])
    forget(digest)


def test_canonical_scan_runs_once_for_repeated_untrusted_content_checks(tmp_path, monkeypatch):
    source = _unsigned_source(tmp_path)
    _registry, _access, digest, _outcome, reader, row = _install_published(tmp_path, monkeypatch, source, "latest")
    head = SimpleNamespace(tag="v1.0", signature_refs=list(row.signature_refs))
    brain = SimpleNamespace(repository=REFERENCE)
    scans = []
    real = Reader.live_ids

    def counted(self, kind):
        if kind == MemoryType.CANONICAL:
            scans.append(id(self))
        return real(self, kind)

    monkeypatch.setattr(Reader, "live_ids", counted)
    blob = next(iter(reader.canonical_blobs))
    scans.clear()
    for _ in range(REQUESTS):
        view = scoped_reader(reader, row, brain, head)
        assert view.has_content(blob)
    assert scans == []
    forget(digest)
