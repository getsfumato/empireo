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
    assert reader.catalog_tree()["source_count"] == 1
    assert reader.history(offset=0, limit=1)["commits"][0]["digest"] == outcome.snapshot_digest
    from empireo_api.proposals.planner import _plan_blocking

    source.ingest(b"another", RegistrationRequest(media_type="text/plain", actor=actor), fixture)
    asyncio.run(source.push(registry, REFERENCE, "v2"))
    result = _plan_blocking(tmp_path / "proposal", install_root(REFERENCE, digest), access, "v2", True)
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
    assert tree["schemes"][0]["roots"][0]["direct_sources"][0]["block_id"] == str(canonical)
    assert reader.catalog_browse(["topic/example"])["source_rows"][0]["block_id"] == str(canonical)
    assert tree["unclassified"] == []
