"""Per-snapshot projection: contains and catalog_tree page without rescanning the brain."""

from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import threading
from pathlib import Path

from boltzmann import ClassDeclaration, MemoryType, PlacementDeclaration, SchemeDeclaration
from boltzmann.blocks.provenance import Actor, ActorKind, Producer, ProducerKind
from boltzmann.brain import Brain
from boltzmann.catalog import Catalog
from boltzmann.distribution.local import LocalLayoutRegistry
from boltzmann.ingest.proposer import Candidate, CandidateSet
from boltzmann.ingest.register import RegistrationRequest
from empireo_api.brains.clients import RegistryAccess
from empireo_api.brains.reader import cache
from empireo_api.brains.reader import projection as projection_mod
from empireo_api.brains.reader.cache import discard
from empireo_api.brains.reader.sdk import Reader
from empireo_api.brains.reader.service import install, install_root, open_service
from empireo_api.proposals.workspace import clone_install
from empireo_api.settings import settings
from spikes.structural_reader import REFERENCE

from tests.test_sdk_reader import signed_brain

PAGE = 2
FORMAT_VERSION = 5
REDIS_URL = os.environ.get("EMPIREO_TEST_REDIS_URL", "redis://localhost:6379/15")


def projection_path(root: Path) -> Path:
    return Path(root) / "projection.sqlite"


def _actor():
    return Actor(id="author@example.org", kind=ActorKind.HUMAN)


def _publish(tmp_path, monkeypatch, source, tag="latest"):
    monkeypatch.setattr(settings, "cache_dir", tmp_path / "cache")
    registry = LocalLayoutRegistry(tmp_path / "registry")
    asyncio.run(source.push(registry, REFERENCE, tag))
    digest = str(asyncio.run(registry.resolve(REFERENCE, tag)).digest)
    access = RegistryAccess(registry, REFERENCE, REFERENCE, "registry.example", False, True)
    outcome = install(access, tag, digest)
    root = install_root(REFERENCE, digest)
    return digest, outcome, root, open_service(root)


def _semantic(label: str, statement: str):
    def produce(task, _data):
        return CandidateSet(
            producer=Producer(kind=ProducerKind.PIPELINE, id="fixture", version="1"),
            candidates=[
                Candidate(
                    memory_type=MemoryType.SEMANTIC,
                    evidence=[task.source],
                    payload={"kind": "concept", "label": label, "statement": statement},
                )
            ],
        )

    return produce


def _classified_brain(path: Path, *, extra: int = 0) -> Brain:
    actor = _actor()
    brain = Brain.open(path, actor=actor)
    scheme = SchemeDeclaration(scheme="topic", exclusive=True)
    parent = ClassDeclaration(scheme="topic", label="science")
    child = ClassDeclaration(scheme="topic", label="math")
    brain.classify([scheme, parent, child])
    samples = [
        ("plain", "plain-token", "plain source"),
        ("unicode", "unicode-token", "Straße café"),
        ("quoted", "quoted-token", 'say "hello"'),
        ("slash", "slash-token", "path\\to\\file"),
        ("break", "break-token", "line\nbreak"),
    ]
    placed = []
    for origin, label, statement in samples:
        brain.ingest(
            statement.encode(),
            RegistrationRequest(media_type="text/plain", actor=actor, origin=origin),
            _semantic(label, statement),
        )
        placed.append(brain.module(MemoryType.CANONICAL).block_ids[-1])
    for index in range(extra):
        brain.ingest(
            f"filler {index}".encode(),
            RegistrationRequest(media_type="text/plain", actor=actor, origin=f"filler-{index}"),
            _semantic(f"filler-{index}", f"filler statement {index}"),
        )
    brain.classify([PlacementDeclaration(source=placed[0], class_id=parent.block_id)])
    brain.classify([PlacementDeclaration(source=placed[1], class_id=child.block_id)])
    return brain


def _main_contains(reader: Reader, memory_type: str, contains: str) -> list[str]:
    kind = MemoryType(memory_type)
    needle = contains.casefold()
    return [
        str(identity)
        for identity in reader.live_ids(kind)
        if needle in json.dumps(reader.resolve(str(identity)), ensure_ascii=False).casefold()
    ]


def _embedded_catalog(reader: Reader) -> dict:
    """The catalog tree main used to return, with full source rows on every class."""
    catalog = Catalog(reader.brain.modules())
    page = reader.blocks("canonical", limit=reader.brain.snapshot().block_count)
    rows = {row["block_id"]: row for row in page["rows"]}
    placed = set()
    schemes = []
    exclusive = {}
    if catalog.schemes:
        for identity in reader.live_ids(MemoryType.SEMANTIC):
            payload = reader.brain.resolve(identity).payload()
            if payload.get("kind") == "scheme":
                exclusive[payload["scheme"]] = bool(payload.get("exclusive"))
    for scheme in catalog.schemes:
        nodes = {}
        for label, identity in catalog.classes_in(scheme):
            node = catalog.browse(identity).nodes[0]
            placed.update(map(str, node.direct_sources))
            nodes[str(identity)] = dict(
                class_id=str(identity),
                scheme=scheme,
                label=label,
                reference=f"{scheme}/{label}",
                broader=list(map(str, node.broader)),
                narrower=list(map(str, node.narrower)),
                direct_sources=[rows[str(i)] for i in node.direct_sources],
                effective_sources=[rows[str(i)] for i in node.sources],
                effective_source_count=len(node.sources),
            )
        schemes.append(
            dict(
                name=scheme,
                exclusive=exclusive.get(scheme, False),
                classes=list(nodes.values()),
                roots=[_branch(nodes, i, set()) for i, n in nodes.items() if not n["broader"]],
            )
        )
    return dict(
        snapshot=str(reader.brain.snapshot().digest),
        schemes=schemes,
        source_count=len(rows),
        unclassified=[row for i, row in rows.items() if i not in placed],
    )


def _main_catalog(reader: Reader) -> dict:
    embedded = _embedded_catalog(reader)
    schemes = []
    for scheme in embedded["schemes"]:
        nodes = {}
        for item in scheme["classes"]:
            nodes[item["class_id"]] = dict(
                class_id=item["class_id"],
                scheme=item["scheme"],
                label=item["label"],
                reference=item["reference"],
                broader=item["broader"],
                narrower=item["narrower"],
                direct_source_count=len(item["direct_sources"]),
                effective_source_count=item["effective_source_count"],
            )
        schemes.append(
            dict(
                name=scheme["name"],
                exclusive=scheme["exclusive"],
                classes=list(nodes.values()),
                roots=[_branch(nodes, i, set()) for i, n in nodes.items() if not n["broader"]],
            )
        )
    unclassified = [row["block_id"] for row in embedded["unclassified"]]
    return dict(
        snapshot=embedded["snapshot"],
        schemes=schemes,
        source_count=embedded["source_count"],
        unclassified=unclassified,
        unclassified_count=len(unclassified),
    )


def _branch(nodes, identity, seen):
    node = nodes[identity]
    if identity in seen:
        return dict(node, cycle=True, children=[])
    return dict(node, children=[_branch(nodes, i, seen | {identity}) for i in node["narrower"] if i in nodes])


def _count_resolve(reader: Reader):
    counts = {"n": 0}
    real = reader.brain.resolve

    def wrapped(*args, **kwargs):
        counts["n"] += 1
        return real(*args, **kwargs)

    reader.brain.resolve = wrapped
    return counts


def test_install_writes_a_versioned_projection(tmp_path, monkeypatch):
    source = _classified_brain(tmp_path / "source")
    _digest, outcome, root, reader = _publish(tmp_path, monkeypatch, source)
    path = projection_path(root)
    assert path.is_file()
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as connection:
        meta = dict(connection.execute("SELECT key, value FROM meta"))
    assert meta["format_version"] == str(FORMAT_VERSION)
    assert meta["snapshot"] == outcome.snapshot_digest
    assert outcome.disk_bytes >= path.stat().st_size


def test_contains_matches_main_including_unicode_case_and_json_escaping(tmp_path, monkeypatch):
    source = _classified_brain(tmp_path / "source")
    _digest, _outcome, _root, reader = _publish(tmp_path, monkeypatch, source)
    queries = [
        ("STRASSE", True),
        ("straße", True),
        ("CAFÉ", True),
        ('say "hello"', False),
        (r"say \"hello\"", True),
        (r"path\\to\\file", True),
        (r"line\nbreak", True),
        ("LINE\nBREAK", False),
        ("plain-token", True),
        ("text/plain", True),
        ("missing-token", False),
    ]
    for query, expect_hit in queries:
        expected = _main_contains(reader, "semantic", query)
        if query == "text/plain":
            expected = _main_contains(reader, "canonical", query)
            page = reader.blocks("canonical", contains=query, limit=50, offset=0)
            paged = reader.blocks("canonical", contains=query, limit=PAGE, offset=1)
        else:
            page = reader.blocks("semantic", contains=query, limit=50, offset=0)
            paged = reader.blocks("semantic", contains=query, limit=PAGE, offset=1)
        assert bool(expected) is expect_hit
        assert [row["block_id"] for row in page["rows"]] == expected
        assert page["matched"] == len(expected)
        assert [row["block_id"] for row in paged["rows"]] == expected[1 : 1 + PAGE]
        assert paged["truncated"] is (len(expected) > 1 + PAGE)


def test_catalog_tree_matches_main_response_shape(tmp_path, monkeypatch):
    source = _classified_brain(tmp_path / "source")
    _digest, _outcome, _root, reader = _publish(tmp_path, monkeypatch, source)
    expected = _main_catalog(reader)
    observed = reader.catalog_tree()
    assert observed == expected
    for scheme in observed["schemes"]:
        for item in scheme["classes"]:
            assert "direct_sources" not in item
            assert "effective_sources" not in item
    untrusted = reader.untrusted()
    assert untrusted.catalog_tree() == _main_catalog(Reader(reader.brain, trusted=False))


def test_catalog_sources_match_the_rows_main_embedded(tmp_path, monkeypatch):
    from boltzmann import HierarchyDeclaration

    source = _classified_brain(tmp_path / "source", extra=6)
    classes = {}
    for identity in source.module(MemoryType.SEMANTIC).block_ids:
        payload = source.resolve(identity).payload()
        if payload.get("kind") == "class":
            classes[payload["label"]] = identity
    source.classify([HierarchyDeclaration(broader=classes["science"], narrower=classes["math"])])
    for identity in source.module(MemoryType.CANONICAL).block_ids[5:]:
        source.classify([PlacementDeclaration(source=identity, class_id=classes["science"])])
    _digest, _outcome, _root, reader = _publish(tmp_path, monkeypatch, source)
    assert hasattr(reader, "catalog_sources")
    embedded = _embedded_catalog(reader)
    for scheme in embedded["schemes"]:
        for item in scheme["classes"]:
            for membership, key in (("direct", "direct_sources"), ("effective", "effective_sources")):
                expected = [row["block_id"] for row in item[key]]
                page = reader.catalog_sources(item["reference"], membership=membership, limit=50, offset=0)
                assert [row["block_id"] for row in page["rows"]] == expected
                assert page["matched"] == len(expected)
                paged = reader.catalog_sources(item["reference"], membership=membership, limit=PAGE, offset=1)
                assert [row["block_id"] for row in paged["rows"]] == expected[1 : 1 + PAGE]
                assert paged["truncated"] is (len(expected) > 1 + PAGE)
                trusted_rows = reader.catalog_sources(item["reference"], membership=membership, limit=50)["rows"]
                assert trusted_rows == item[key]
    unclassified = reader.catalog_sources(membership="unclassified", limit=50)
    assert [row["block_id"] for row in unclassified["rows"]] == [
        row["block_id"] for row in embedded["unclassified"]
    ]


def test_catalog_tree_size_does_not_scale_with_sources(tmp_path, monkeypatch):
    small = _classified_brain(tmp_path / "small", extra=2)
    large = _classified_brain(tmp_path / "large", extra=24)
    for brain in (small, large):
        parent = next(
            identity
            for identity in brain.module(MemoryType.SEMANTIC).block_ids
            if brain.resolve(identity).payload().get("label") == "science"
        )
        for identity in brain.module(MemoryType.CANONICAL).block_ids:
            brain.classify([PlacementDeclaration(source=identity, class_id=parent)])
    *_rest, small_reader = _publish(tmp_path / "a", monkeypatch, small)
    *_rest, large_reader = _publish(tmp_path / "b", monkeypatch, large)
    small_tree = json.dumps(small_reader.catalog_tree(), sort_keys=True)
    large_tree = json.dumps(large_reader.catalog_tree(), sort_keys=True)
    assert large_reader.catalog_tree()["source_count"] > small_reader.catalog_tree()["source_count"] + 10
    assert abs(len(large_tree) - len(small_tree)) < 80
    assert "direct_sources" not in large_tree
    assert "effective_sources" not in large_tree


def test_contains_and_catalog_do_not_resolve_every_block_once_projected(tmp_path, monkeypatch):
    source = _classified_brain(tmp_path / "source", extra=12)
    _digest, _outcome, _root, reader = _publish(tmp_path, monkeypatch, source)
    live = list(reader.live_ids(MemoryType.CANONICAL))
    assert len(live) > 10
    counts = _count_resolve(reader)
    reader.blocks("semantic", contains="filler", limit=PAGE)
    after_contains = counts["n"]
    reader.catalog_tree()
    after_catalog = counts["n"]
    assert after_contains < len(live)
    assert after_catalog - after_contains < len(live)


def test_per_request_resolve_work_does_not_scale_with_brain_size(tmp_path, monkeypatch):
    small = _classified_brain(tmp_path / "small", extra=2)
    large = _classified_brain(tmp_path / "large", extra=24)
    *_rest, small_reader = _publish(tmp_path / "a", monkeypatch, small)
    *_rest, large_reader = _publish(tmp_path / "b", monkeypatch, large)
    small_live = len(list(small_reader.live_ids(MemoryType.CANONICAL)))
    large_live = len(list(large_reader.live_ids(MemoryType.CANONICAL)))
    assert large_live > small_live + 10

    def work(reader):
        counts = _count_resolve(reader)
        reader.blocks("semantic", contains="filler", limit=PAGE)
        reader.catalog_tree()
        return counts["n"]

    small_work = work(small_reader)
    large_work = work(large_reader)
    assert small_work == large_work
    assert large_work < large_live


def test_projection_rebuilds_when_the_format_version_changes(tmp_path, monkeypatch):
    source = _classified_brain(tmp_path / "source")
    _digest, outcome, root, reader = _publish(tmp_path, monkeypatch, source)
    path = projection_path(root)
    assert path.is_file()
    with sqlite3.connect(path) as connection:
        connection.execute("UPDATE meta SET value = '0' WHERE key = 'format_version'")
        connection.commit()
    open_service(root)
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as connection:
        meta = dict(connection.execute("SELECT key, value FROM meta"))
    assert meta["format_version"] == str(FORMAT_VERSION)
    assert meta["snapshot"] == outcome.snapshot_digest


def test_projection_is_removed_with_the_install(tmp_path, monkeypatch):
    source = _classified_brain(tmp_path / "source")
    _digest, _outcome, root, reader = _publish(tmp_path, monkeypatch, source)
    path = projection_path(root)
    assert path.is_file()
    assert discard(str(root))
    assert not root.exists()
    assert not path.exists()


def test_rebuild_does_not_mutate_hardlinked_install_files(tmp_path, monkeypatch):
    source = _classified_brain(tmp_path / "source")
    _digest, _outcome, root, reader = _publish(tmp_path, monkeypatch, source)
    blob = next(p for p in (root / "brain").rglob("*") if p.is_file() and not p.is_symlink())
    before = blob.stat()
    workspace = tmp_path / "workspace"
    clone_install(root, workspace)
    cloned = workspace / blob.relative_to(root)
    assert cloned.stat().st_ino == before.st_ino
    path = projection_path(root)
    assert path.is_file()
    projection_before = path.stat()
    workspace_projection = workspace / path.name
    workspace_bytes = workspace_projection.read_bytes()
    assert workspace_projection.stat().st_ino == projection_before.st_ino
    replacement = root / "projection.sqlite.invalid"
    replacement.write_bytes(b"not a sqlite database")
    os.replace(replacement, path)
    assert workspace_projection.stat().st_ino == projection_before.st_ino
    assert workspace_projection.read_bytes() == workspace_bytes
    open_service(root)
    after = blob.stat()
    assert after.st_ino == before.st_ino
    assert after.st_mtime_ns == before.st_mtime_ns
    assert cloned.stat().st_ino == before.st_ino
    assert path.stat().st_ino != projection_before.st_ino
    assert workspace_projection.stat().st_ino == projection_before.st_ino
    assert workspace_projection.read_bytes() == workspace_bytes


def test_startup_sweep_removes_projection_temps(tmp_path, monkeypatch):
    source = _classified_brain(tmp_path / "source")
    digest, _outcome, root, reader = _publish(tmp_path, monkeypatch, source)
    leftover = root / ".projection-deadbeef"
    leftover.write_text("partial", encoding="utf-8")
    monkeypatch.setattr(settings, "redis_url", REDIS_URL)
    from empireo_api.locks import reset_client

    reset_client()
    removed = asyncio.run(cache.sweep_staging())
    assert str(leftover) in removed
    assert not leftover.exists()
    assert projection_path(root).is_file()
    assert digest


def test_trusted_catalog_keeps_verified_actors_off_the_projection_file(tmp_path, monkeypatch):
    source = signed_brain(tmp_path)
    _digest, _outcome, root, reader = _publish(tmp_path, monkeypatch, source)
    page = reader.catalog_sources(membership="unclassified", limit=50)
    assert any(
        claim["actor_verified"]
        for row in page["rows"]
        for claim in row.get("authorship", {}).get("claims", [])
    )
    assert projection_path(root).is_file()
    stored = sqlite3.connect(f"file:{projection_path(root)}?mode=ro", uri=True)
    try:
        payloads = [json.loads(row[0]) for row in stored.execute("SELECT row_json FROM rows")]
    finally:
        stored.close()
    assert payloads
    for row in payloads:
        for claim in row.get("authorship", {}).get("claims", []):
            assert "actor_verified" not in claim
            assert "record_id" in claim
    untrusted = reader.untrusted().catalog_sources(membership="unclassified", limit=50)
    assert all(
        claim["actor_verified"] is False
        for row in untrusted["rows"]
        for claim in row.get("authorship", {}).get("claims", [])
    )


def test_lazy_open_builds_a_missing_projection(tmp_path, monkeypatch):
    source = _classified_brain(tmp_path / "source")
    _digest, _outcome, root, reader = _publish(tmp_path, monkeypatch, source)
    assert projection_path(root).is_file()
    projection_path(root).unlink()
    assert not projection_path(root).exists()
    reopened = open_service(root)
    assert projection_path(root).is_file()
    assert reopened.blocks("semantic", contains="plain-token")["matched"] == 1


def _replace_projection(path: Path, data: bytes) -> None:
    replacement = path.with_name(path.name + ".invalid")
    replacement.write_bytes(data)
    os.replace(replacement, path)


def test_corrupt_data_page_is_rebuilt(tmp_path, monkeypatch):
    source = _classified_brain(tmp_path / "source", extra=8)
    _digest, _outcome, root, reader = _publish(tmp_path, monkeypatch, source)
    expected = reader.catalog_tree()
    expected_contains = reader.blocks("semantic", contains="filler")
    path = projection_path(root)
    data = bytearray(path.read_bytes())
    assert len(data) > 8192
    page = 4096
    data[page : page + 64] = b"\x00" * 64
    _replace_projection(path, bytes(data))
    rebuilt = open_service(root)
    assert rebuilt.catalog_tree() == expected
    assert rebuilt.blocks("semantic", contains="filler")["matched"] == expected_contains["matched"]
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as connection:
        meta = dict(connection.execute("SELECT key, value FROM meta"))
    assert meta["format_version"] == str(FORMAT_VERSION)
    sidecar = root / "projection.sqlite.sha256"
    assert sidecar.is_file()
    assert sidecar.read_text(encoding="utf-8").strip() == projection_mod._file_digest(path)


def test_altered_row_with_valid_meta_is_rebuilt(tmp_path, monkeypatch):
    source = _classified_brain(tmp_path / "source")
    _digest, _outcome, root, reader = _publish(tmp_path, monkeypatch, source)
    expected = reader.blocks("semantic", contains="plain-token")
    assert expected["matched"] == 1
    path = projection_path(root)
    copy = tmp_path / "altered.sqlite"
    copy.write_bytes(path.read_bytes())
    with sqlite3.connect(copy) as connection:
        connection.execute("UPDATE blocks SET search_text = NULL")
        connection.commit()
    os.replace(copy, path)
    rebuilt = open_service(root)
    observed = rebuilt.blocks("semantic", contains="plain-token")
    assert observed["matched"] == 1
    assert [row["block_id"] for row in observed["rows"]] == [row["block_id"] for row in expected["rows"]]


def test_sweep_does_not_unlink_an_in_progress_lazy_rebuild(tmp_path, monkeypatch):
    source = _classified_brain(tmp_path / "source")
    digest, _outcome, root, reader = _publish(tmp_path, monkeypatch, source)
    projection_path(root).unlink()
    started = threading.Event()
    release = threading.Event()
    real = projection_mod._build_into

    def slow(connection, service, snapshot):
        started.set()
        assert release.wait(10)
        return real(connection, service, snapshot)

    monkeypatch.setattr(projection_mod, "_build_into", slow)
    monkeypatch.setattr(settings, "redis_url", REDIS_URL)
    from empireo_api.locks import reset_client

    reset_client()
    errors: list[BaseException] = []
    opened: list[Reader] = []

    def rebuild():
        try:
            opened.append(open_service(root))
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    thread = threading.Thread(target=rebuild)
    thread.start()
    assert started.wait(10)
    removed = asyncio.run(cache.sweep_staging())
    release.set()
    thread.join(15)
    assert errors == []
    assert opened and projection_path(root).is_file()
    assert opened[0].blocks("semantic", contains="plain-token")["matched"] == 1
    assert not any(Path(item).name.startswith(".projection-") and Path(item).parent == root for item in removed)
    assert digest


def test_concurrent_first_builds_run_once(tmp_path, monkeypatch):
    source = _classified_brain(tmp_path / "source")
    _digest, _outcome, root, reader = _publish(tmp_path, monkeypatch, source)
    projection_path(root).unlink()
    builds = []
    real = projection_mod._rebuild

    def counted(*args, **kwargs):
        builds.append(1)
        return real(*args, **kwargs)

    monkeypatch.setattr(projection_mod, "_rebuild", counted)
    barrier = threading.Barrier(6)
    errors: list[BaseException] = []
    results: list[int] = []

    def open_once():
        try:
            barrier.wait(5)
            service = open_service(root)
            results.append(service.blocks("semantic", contains="plain-token")["matched"])
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=open_once) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(15)
    assert errors == []
    assert results == [1] * 6
    assert len(builds) == 1


def test_directory_at_projection_path_is_replaced(tmp_path, monkeypatch):
    source = _classified_brain(tmp_path / "source")
    _digest, _outcome, root, reader = _publish(tmp_path, monkeypatch, source)
    path = projection_path(root)
    path.unlink()
    path.mkdir()
    reopened = open_service(root)
    assert path.is_file()
    assert reopened.blocks("semantic", contains="plain-token")["matched"] == 1


def test_planning_open_skips_projection_build(tmp_path, monkeypatch):
    source = _classified_brain(tmp_path / "source")
    _digest, _outcome, root, reader = _publish(tmp_path, monkeypatch, source)
    projection_path(root).unlink()
    planned = open_service(root, projection=False)
    assert not projection_path(root).exists()
    assert planned.brain.snapshot().digest
    open_service(root)
    assert projection_path(root).is_file()


def test_canonical_blobs_table_page_damage_rebuilds(tmp_path, monkeypatch):
    source = _classified_brain(tmp_path / "source", extra=8)
    _digest, _outcome, root, reader = _publish(tmp_path, monkeypatch, source)
    expected = reader.blocks("canonical", limit=50)
    assert all(row.get("blob") for row in expected["rows"])
    path = projection_path(root)
    before = path.stat().st_ino
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as connection:
        page_size = connection.execute("PRAGMA page_size").fetchone()[0]
        table_page = connection.execute(
            "SELECT rootpage FROM sqlite_master WHERE type = 'table' AND name = 'canonical_blobs'"
        ).fetchone()[0]
        index_page = connection.execute(
            "SELECT rootpage FROM sqlite_master WHERE type = 'index' AND tbl_name = 'canonical_blobs'"
        ).fetchone()[0]
    assert table_page != index_page
    data = bytearray(path.read_bytes())
    offset = (table_page - 1) * page_size
    data[offset + 32] ^= 0x5A
    _replace_projection(path, bytes(data))
    rebuilt = open_service(root)
    assert path.stat().st_ino != before
    observed = rebuilt.blocks("canonical", limit=50)
    assert [row.get("blob") for row in observed["rows"]] == [row.get("blob") for row in expected["rows"]]
    blob = expected["rows"][0]["blob"]
    assert rebuilt.has_content(blob)


def test_persistent_catalog_error_rebuilds_once(tmp_path, monkeypatch):
    source = _classified_brain(tmp_path / "source")
    _digest, _outcome, root, reader = _publish(tmp_path, monkeypatch, source)
    builds = []
    real = projection_mod._rebuild

    def counted(*args, **kwargs):
        builds.append(1)
        return real(*args, **kwargs)

    monkeypatch.setattr(projection_mod, "_rebuild", counted)
    def broken_catalog(self):
        raise KeyError("scheme")

    monkeypatch.setattr(projection_mod.SnapshotProjection, "catalog", broken_catalog)
    for _ in range(3):
        try:
            reader.catalog_tree()
        except KeyError:
            pass
        else:
            raise AssertionError("catalog_tree should surface the persistent KeyError")
    assert len(builds) == 1


def test_stored_row_lookup_uses_the_primary_key_index(tmp_path, monkeypatch):
    source = _classified_brain(tmp_path / "source", extra=8)
    _digest, _outcome, root, reader = _publish(tmp_path, monkeypatch, source)
    path = projection_path(root)
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as connection:
        plan = " ".join(
            str(part)
            for row in connection.execute("EXPLAIN QUERY PLAN SELECT row_json FROM rows WHERE block_id = ?", ("x",))
            for part in row
        )
    assert "USING INDEX" in plan or "USING COVERING INDEX" in plan
    assert "SCAN rows" not in plan
    reader.catalog_tree()


def test_canonical_blobs_index_page_damage_rebuilds(tmp_path, monkeypatch):
    source = _classified_brain(tmp_path / "source", extra=8)
    _digest, _outcome, root, reader = _publish(tmp_path, monkeypatch, source)
    expected = reader.blocks("canonical", limit=50)
    path = projection_path(root)
    before = path.stat().st_ino
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as connection:
        page_size = connection.execute("PRAGMA page_size").fetchone()[0]
        index_page = connection.execute(
            "SELECT rootpage FROM sqlite_master WHERE type = 'index' AND tbl_name = 'canonical_blobs'"
        ).fetchone()[0]
        table_page = connection.execute(
            "SELECT rootpage FROM sqlite_master WHERE type = 'table' AND name = 'canonical_blobs'"
        ).fetchone()[0]
    assert index_page != table_page
    data = bytearray(path.read_bytes())
    offset = (index_page - 1) * page_size
    data[offset + 32] ^= 0x5A
    _replace_projection(path, bytes(data))
    rebuilt = open_service(root)
    assert path.stat().st_ino != before
    observed = rebuilt.blocks("canonical", limit=50)
    assert [row.get("blob") for row in observed["rows"]] == [row.get("blob") for row in expected["rows"]]


def test_open_rejects_a_connection_whose_file_was_replaced_during_verify(tmp_path, monkeypatch):
    source = _classified_brain(tmp_path / "source")
    _digest, _outcome, root, reader = _publish(tmp_path, monkeypatch, source)
    expected = reader.blocks("semantic", contains="plain-token")
    path = projection_path(root)
    original = path.read_bytes()
    sidecar = root / "projection.sqlite.sha256"
    original_sidecar = sidecar.read_text(encoding="utf-8")
    copy = tmp_path / "altered.sqlite"
    copy.write_bytes(original)
    with sqlite3.connect(copy) as connection:
        connection.execute("UPDATE blocks SET search_text = NULL")
        connection.commit()
    os.replace(copy, path)
    real_digest = projection_mod._file_digest
    swapped = {"done": False}

    def swap_during_hash(target):
        if not swapped["done"] and Path(target) == path:
            swapped["done"] = True
            restored = tmp_path / "restored.sqlite"
            restored.write_bytes(original)
            os.replace(restored, path)
            sidecar.write_text(original_sidecar, encoding="utf-8")
        return real_digest(target)

    monkeypatch.setattr(projection_mod, "_file_digest", swap_during_hash)
    projection_mod._verified.clear()
    opened = projection_mod._open_if_valid(path, str(reader.brain.snapshot().digest))
    assert swapped["done"]
    assert opened is None
    rebuilt = open_service(root)
    observed = rebuilt.blocks("semantic", contains="plain-token")
    assert observed["matched"] == expected["matched"]
    assert [row["block_id"] for row in observed["rows"]] == [row["block_id"] for row in expected["rows"]]


def test_sidecar_contents_are_fsynced_before_rename(tmp_path, monkeypatch):
    source = _classified_brain(tmp_path / "source")
    synced = []
    real_fsync = os.fsync

    def watch(fd):
        try:
            synced.append(os.readlink(f"/proc/self/fd/{fd}"))
        except OSError:
            synced.append("")
        return real_fsync(fd)

    monkeypatch.setattr(projection_mod.os, "fsync", watch)
    _publish(tmp_path, monkeypatch, source)
    assert any(".projection-sha-" in name for name in synced)


def test_class_source_page_uses_the_membership_index(tmp_path, monkeypatch):
    source = _classified_brain(tmp_path / "source", extra=8)
    _digest, _outcome, root, reader = _publish(tmp_path, monkeypatch, source)
    path = projection_path(root)
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as connection:
        plan = " ".join(
            str(part)
            for row in connection.execute(
                "EXPLAIN QUERY PLAN SELECT block_id FROM class_sources "
                "WHERE class_id = ? AND membership = ? ORDER BY position LIMIT ? OFFSET ?",
                ("x", "effective", 10, 0),
            )
            for part in row
        )
    assert "USING INDEX" in plan or "USING COVERING INDEX" in plan or "USING PRIMARY KEY" in plan
    assert "SCAN class_sources" not in plan
    reader.catalog_sources("topic/science", membership="effective", limit=2)
