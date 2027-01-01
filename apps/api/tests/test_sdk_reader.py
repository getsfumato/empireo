import asyncio
from importlib.util import find_spec

import pytest
from boltzmann.blocks.provenance import Actor, ActorKind
from boltzmann.brain import Brain
from boltzmann.distribution.local import LocalLayoutRegistry
from boltzmann.ingest.register import RegistrationRequest
from empireo_api.brains.clients import RegistryAccess
from empireo_api.brains.reader.service import install, install_root, open_service
from empireo_api.settings import settings
from spikes.structural_reader import CONTENT, REFERENCE, fixture


def test_sdk_install(tmp_path, monkeypatch):
    assert find_spec("vitruvio") is None
    monkeypatch.setattr(settings, "cache_dir", tmp_path / "cache")
    registry = LocalLayoutRegistry(tmp_path / "registry")
    actor = Actor(id="author@example.org", kind=ActorKind.HUMAN)
    source = Brain.open(tmp_path / "source", actor=actor)
    source.ingest(CONTENT, RegistrationRequest(media_type="text/plain", actor=actor), fixture)
    asyncio.run(source.push(registry, REFERENCE, "v1"))
    digest = str(asyncio.run(registry.resolve(REFERENCE, "v1")).digest)
    access = RegistryAccess(registry, REFERENCE, REFERENCE, "registry.example", False, True)
    outcome = install(access, "v1", digest)
    assert outcome.integrity
    assert outcome.block_count == source.snapshot().block_count
    reader = open_service(install_root(REFERENCE, digest))
    assert reader.has_content(reader.blocks("canonical")["rows"][0]["blob"])
    assert not reader.has_content(outcome.snapshot_digest)
    block = reader.blocks("semantic")["rows"][0]["block_id"]
    assert reader.resolve(block)["payload"]["statement"] == "x = 1"
    assert reader.related(block, limit=10)["count"]
    # a cut list of records still says where a source came from
    source_id = reader.blocks("canonical")["rows"][0]["block_id"]
    first = reader.related(source_id, limit=1)["records"][0]["record"]
    assert first["record_type"] == "registration" and first["block"] == source_id
    # a module the brain does not have has nothing to filter
    assert reader.blocks("procedural", contains="x")["rows"] == []
    assert reader.catalog_tree()["source_count"] == 1
    assert reader.history(offset=0, limit=1)["commits"][0]["digest"] == outcome.snapshot_digest
    # every row is verified once, whichever pages ask for it
    asked = []
    audit = reader.brain.audit_history
    monkeypatch.setattr(reader.brain, "audit_history", lambda **page: asked.append(page) or audit(**page))
    whole = reader.history(offset=0, limit=50)["commits"]
    assert reader.history(offset=0, limit=50)["commits"] == whole
    assert reader.history(offset=len(whole), limit=5)["commits"] == []
    assert sum(page["limit"] for page in asked) == len(whole) - 1
    assert [reader.place(row["digest"]) for row in whole] == list(range(len(whole)))
    assert reader.place("sha256:" + "0" * 64) is None
    from empireo_api.proposals.planner import _isolated_plan

    source.ingest(b"another", RegistrationRequest(media_type="text/plain", actor=actor), fixture)
    asyncio.run(source.push(registry, REFERENCE, "v2"))
    result = _isolated_plan(install_root(REFERENCE, digest), access, "v2")
    assert result["theirs"] == str(source.snapshot().digest)
    assert not result["contained"]
    assert reader.brain.snapshot().digest != source.snapshot().digest
    from empireo_api.brains.reader.service import InstallRefused

    with pytest.raises(InstallRefused, match="tag changed"):
        install(access, "v2", "sha256:" + "01" * 32)


def test_catalog_membership(tmp_path):
    from boltzmann import ClassDeclaration, MemoryType, PlacementDeclaration, SchemeDeclaration
    from empireo_api.brains.reader.sdk import Reader

    actor = Actor(id="author@example.org", kind=ActorKind.HUMAN)
    brain = Brain.open(tmp_path, actor=actor)
    brain.register(CONTENT, RegistrationRequest(media_type="text/plain", actor=actor))
    canonical = brain.module(MemoryType.CANONICAL).block_ids[0]
    category = ClassDeclaration(scheme="topic", label="example")
    brain.classify([SchemeDeclaration(scheme="topic", exclusive=True), category])
    brain.classify([PlacementDeclaration(source=canonical, class_id=category.block_id)])
    reader = Reader(brain)
    tree = reader.catalog_tree()
    assert tree["schemes"][0]["exclusive"]
    assert tree["schemes"][0]["roots"][0]["direct_source_count"] == 1
    assert "direct_sources" not in tree["schemes"][0]["roots"][0]
    assert reader.catalog_sources("topic/example", membership="direct")["rows"][0]["block_id"] == str(canonical)
    assert reader.catalog_browse(["topic/example"])["source_rows"][0]["block_id"] == str(canonical)
    assert tree["unclassified_count"] == 0
    assert "unclassified" not in tree
    from boltzmann.exceptions import CatalogError

    with pytest.raises(CatalogError):
        reader.catalog_browse(["topic/missing"])


async def test_tag_isolation_in_installed_routes(tmp_path, monkeypatch, client, auth, session_factory):
    from empireo_api.brains.indexer import apply_index, fetch_index
    from empireo_api.brains.reader.cache import forget
    from empireo_api.db import Brain as Resource
    from empireo_api.db import BrainInstall
    from sqlalchemy import select

    from tests.test_projects import onboard

    monkeypatch.setattr(settings, "cache_dir", tmp_path / "cache")
    monkeypatch.setattr(settings, "redis_url", "redis://localhost:6379/15")
    from empireo_api.brains.reader import cache

    monkeypatch.setattr(cache, "SessionLocal", session_factory)
    account = await onboard(client, auth, "alice")
    await client.post("/api/projects", json={"slug": "sample"}, headers=account)
    await client.post("/api/projects/alice/sample/brains", json={"slug": "notes"}, headers=account)
    base = "/api/b/alice/sample/notes"
    registry = LocalLayoutRegistry(tmp_path / "registry")
    actor = Actor(id="author@example.org", kind=ActorKind.HUMAN)
    source = Brain.open(tmp_path / "source", actor=actor)
    access = RegistryAccess(registry, REFERENCE, REFERENCE, "registry.example", False, True)
    heads = {}
    for tag, content in [("v1", CONTENT), ("latest", b"new source")]:
        source.ingest(content, RegistrationRequest(media_type="text/plain", actor=actor), fixture)
        await source.push(registry, REFERENCE, tag)
        heads[tag] = str(source.snapshot().digest)
    indexed = await asyncio.to_thread(fetch_index, access, list(heads))
    assert not indexed.errors
    async with session_factory() as db:
        resource = (await db.execute(select(Resource))).scalar_one()
        await apply_index(db, resource, indexed)
        for tag, head in indexed.heads.items():
            digest = head.manifest_digest
            outcome = await asyncio.to_thread(install, access, tag, digest)
            db.add(
                BrainInstall(
                    repository=resource.repository,
                    manifest_digest=digest,
                    tag=tag,
                    state="ready",
                    path=str(install_root(REFERENCE, digest)),
                    snapshot_digest=outcome.snapshot_digest,
                    integrity=True,
                )
            )
        await db.commit()

    async def read(path, tag):
        return await client.get(base + path, params={"tag": tag}, headers=account)

    try:
        rows = {}
        for tag, digest in heads.items():
            assert (await read("/history", tag)).json()[0]["digest"] == digest
            catalog = (await read("/catalog", tag)).json()
            assert catalog["snapshot"] == digest
            assert all(
                "direct_sources" not in item and "effective_sources" not in item
                for scheme in catalog["schemes"]
                for item in scheme["classes"]
            )
            unclassified = (
                await client.get(
                    base + "/catalog/sources",
                    params={"tag": tag, "membership": "unclassified"},
                    headers=account,
                )
            ).json()
            assert unclassified["membership"] == "unclassified"
            assert unclassified["matched"] == catalog["unclassified_count"]
            assert "unclassified" not in catalog
            missing = await client.get(
                base + "/catalog/class", params={"tag": tag, "reference": "topic/missing"}, headers=account
            )
            assert missing.status_code == 422
            assert missing.json()["detail"]["code"] == "protocol_error"
            page = (await read("/modules/canonical/blocks", tag)).json()
            rows[tag] = {r["block_id"]: r["blob"] for r in page["rows"]}
        (block,) = rows["latest"].keys() - rows["v1"].keys()
        blob = rows["latest"][block]
        assert (await read("/blocks/" + block, "latest")).json()["related"]["count"]
        assert (await read("/content/" + blob, "latest")).content == b"new source"
        assert (await read("/blocks/" + block, "v1")).status_code == 404
        assert (await read("/content/" + blob, "v1")).status_code == 404
        assert (await read("/content/" + heads["latest"], "latest")).status_code == 404
    finally:
        for head in indexed.heads.values():
            forget(head.manifest_digest)


def test_install_pins_preflight_manifest_and_cleans_partial_layout(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "cache_dir", tmp_path / "cache")
    registry = LocalLayoutRegistry(tmp_path / "registry")
    actor = Actor(id="author@example.org", kind=ActorKind.HUMAN)
    source = Brain.open(tmp_path / "source", actor=actor)
    source.register(CONTENT, RegistrationRequest(media_type="text/plain", actor=actor))
    asyncio.run(source.push(registry, REFERENCE, "latest"))
    resolve = registry.resolve
    manifest = asyncio.run(resolve(REFERENCE, "latest"))
    digest = str(manifest.digest)
    access = RegistryAccess(registry, REFERENCE, REFERENCE, "registry.example", False, True)
    calls = 0

    async def mutable_tag(*args):
        nonlocal calls
        calls += 1
        assert calls == 1, "the tag may now point to a larger artifact"
        return manifest

    async def failed_pull(*args):
        raise OSError("interrupted")

    monkeypatch.setattr(registry, "resolve", mutable_tag)
    assert install(access, "latest", digest).integrity
    calls = 0
    monkeypatch.setattr(registry, "pull_blob", failed_pull)
    with pytest.raises(OSError, match="interrupted"):
        install(access, "latest", digest)
    root = install_root(REFERENCE, digest)
    assert list(root.parent.iterdir()) == [root]
    assert open_service(root).brain.verify()


def test_redacted_pdf_is_a_placeholder_and_live_pdf_remains_available(tmp_path):
    from unittest.mock import Mock

    from boltzmann import MemoryType
    from boltzmann.retention.policy import RetentionPolicy
    from empireo_api.brains.reader.media import copy_media, verified_file
    from empireo_api.brains.reader.sdk import Reader

    actor = Actor(id="author@example.org", kind=ActorKind.HUMAN)
    brain = Brain.open(
        tmp_path / "brain", actor=actor, policy=RetentionPolicy(redactable_media_types={"application/pdf"})
    )
    request = RegistrationRequest(media_type="application/pdf", actor=actor)
    brain.register(b"%PDF-removed", request)
    removed = brain.module(MemoryType.CANONICAL).block_ids[0]
    previous = brain.resolve(removed).payload()["blob"]
    brain.register(b"%PDF-visible", request)
    brain.redact(removed, MemoryType.CANONICAL, "test")
    assert brain.verify()
    reader = Reader(brain)
    rows = reader.blocks("canonical")["rows"]
    placeholder, live = sorted(rows, key=lambda row: row["resolvable"])
    assert placeholder["block_id"] == str(removed) and "blob" not in placeholder
    assert not reader.has_content(previous)
    assert reader.has_content(live["blob"])
    assert reader.blocks("canonical", contains="pdf")["matched"] == 1
    assert reader.catalog_tree()["source_count"] == 2
    with verified_file(tmp_path, live["blob"]) as source:
        assert source.read() == b"%PDF-visible"
    storage = Mock()
    copy_media(reader, tmp_path, storage)
    storage.put.assert_called_once()


def signed_brain(tmp_path):
    from boltzmann.authenticity import Scope, SshPublicKey, TrustedKey, TrustRoot, rfc4253_signature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    actor = Actor(id="author@example.org", kind=ActorKind.HUMAN)
    private = Ed25519PrivateKey.generate()

    class Signer:
        public_key = SshPublicKey.parse(
            private.public_key().public_bytes(Encoding.OpenSSH, PublicFormat.OpenSSH).decode()
        )

        def sign_blob(self, data):
            return rfc4253_signature("ssh-ed25519", private.sign(data))

    signer = Signer()
    trust = TrustRoot(
        revision=1,
        govern_quorum=1,
        keys=(
            TrustedKey(
                key=signer.public_key, subject=actor.id, scopes=(Scope.INGEST, Scope.COMMIT, Scope.GOVERN), since=1
            ),
        ),
    )
    brain = Brain.init(tmp_path / "source", actor=actor, trust_root=trust, signers=[signer])
    brain.register(b"%PDF-test", RegistrationRequest(actor=actor, media_type="application/pdf", origin="manual.pdf"))
    brain.sign(signer)
    return brain


def test_shared_install_verification_requires_current_repository_and_referrers(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from empireo_api.brains.reader.cache import scoped_reader

    monkeypatch.setattr(settings, "cache_dir", tmp_path / "cache")
    registry = LocalLayoutRegistry(tmp_path / "registry")
    source = signed_brain(tmp_path)
    asyncio.run(source.push(registry, REFERENCE, "latest"))
    manifest = asyncio.run(registry.resolve(REFERENCE, "latest"))
    digest = str(manifest.digest)
    other = REFERENCE + "-other"
    asyncio.run(registry.push(other, "latest", manifest, source.store))
    for repo, alternate in [(REFERENCE, other), (other, REFERENCE)]:
        access = RegistryAccess(registry, repo, repo, "registry.example", False, True)
        outcome = install(access, "latest", digest)
        assert bool(outcome.signature_refs) == (repo == REFERENCE)
        reader = open_service(install_root(repo, digest))
        row = SimpleNamespace(repository=repo, tag="latest", signature_refs=outcome.signature_refs)
        head = SimpleNamespace(tag="latest", signature_refs=outcome.signature_refs)
        assert scoped_reader(reader, row, row, head) is reader
        for target in [SimpleNamespace(repository=alternate), row]:
            if target is row:
                head.signature_refs = [] if outcome.signature_refs else ["new"]
            scoped = scoped_reader(reader, row, target, head)
            commit = scoped.history(offset=0, limit=1)["commits"][0]
            assert commit["authenticity"] == "unknown" and commit["authorized"] is None
            assert commit["actors"] is None
        assert reader.trusted


def test_registration_origin_and_actor_verification(tmp_path):
    from empireo_api.brains.reader.sdk import Reader

    signed = signed_brain(tmp_path)
    actor = Actor(id="author@example.org", kind=ActorKind.HUMAN)
    unsigned = Brain.open(tmp_path / "unsigned", actor=actor)
    unsigned.register(b"%PDF-test", RegistrationRequest(actor=actor, media_type="application/pdf", origin="manual.pdf"))
    for reader, expected in [(Reader(signed), True), (Reader(unsigned), False), (Reader(signed, trusted=False), False)]:
        row = reader.blocks("canonical")["rows"][0]
        assert row["origin"] == "manual.pdf"
        assert row["authorship"]["claims"][0]["actor_verified"] is expected
    signed.register(b"%PDF-other", RegistrationRequest(actor=actor, media_type="application/pdf", origin="other.pdf"))
    rows = Reader(signed).blocks("canonical")["rows"]
    assert {row["origin"]: row["authorship"]["claims"][0]["actor_verified"] for row in rows} == {
        "manual.pdf": True,
        "other.pdf": False,
    }


def test_audits_follow_the_sdk_order_and_recover_from_a_fault(tmp_path, monkeypatch):
    import threading

    from empireo_api.brains.reader import sdk

    actor = Actor(id="author@example.org", kind=ActorKind.HUMAN)
    brain = Brain.open(tmp_path, actor=actor)
    for i in range(12):
        brain.register(f"source {i}".encode(), RegistrationRequest(media_type="text/plain", actor=actor))
    expected = [row.digest for row in brain.audit_history(limit=200)]
    assert len(expected) >= 12
    real = type(brain.store).get_bytes
    unreadable = expected[4]

    def faulty(store, digest):
        if digest == unreadable:
            raise OSError("too many open files")
        return real(store, digest)

    audits = sdk.Audits(brain)
    monkeypatch.setattr(type(brain.store), "get_bytes", faulty)
    during = [row.digest for row in audits.page(offset=0, limit=6)]
    assert unreadable not in during
    monkeypatch.setattr(type(brain.store), "get_bytes", real)
    # what a fault left behind stands for a minute, then is asked again
    clock = sdk.time.monotonic
    monkeypatch.setattr(sdk.time, "monotonic", lambda: clock() + sdk.RETRY_SECONDS + 1)
    pages = [row for start in range(0, len(expected), 5) for row in audits.page(offset=start, limit=5)]
    assert [row.digest for row in pages] == expected
    assert all(row.integrity and not row.gaps for row in pages)
    # a page already verified does not wait for one that is being verified
    done = threading.Event()
    with audits._lock:
        threading.Thread(target=lambda: (audits.page(offset=0, limit=3), done.set())).start()
        assert done.wait(5)
