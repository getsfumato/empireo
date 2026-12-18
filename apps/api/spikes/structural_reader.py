"""Offline SDK boundary probe. The synthetic producer only builds the input fixture."""

import asyncio
import tempfile
from importlib.metadata import distributions, version
from importlib.util import find_spec
from pathlib import Path

from boltzmann.blocks.memory_type import MemoryType
from boltzmann.blocks.provenance import Actor, ActorKind, Producer, ProducerKind
from boltzmann.brain import Brain
from boltzmann.distribution.local import LocalLayoutRegistry
from boltzmann.identity.digest import OciDigest
from boltzmann.ingest.proposer import Candidate, CandidateSet
from boltzmann.ingest.register import RegistrationRequest

REFERENCE = "registry.example/org/fixture"
CONTENT = b"sample-001"


def fixture(task, _data: bytes) -> CandidateSet:
    return CandidateSet(
        producer=Producer(kind=ProducerKind.PIPELINE, id="fixture", version="1"),
        candidates=[
            Candidate(
                memory_type=MemoryType.SEMANTIC,
                evidence=[task.source],
                payload={"kind": "formula", "label": "x", "statement": "x = 1"},
            )
        ],
    )


async def probe(root: Path) -> None:
    if not __debug__:
        raise RuntimeError("Enable assertions for this probe")
    assert find_spec("vitruvio") is None
    assert not any(d.metadata["Name"].lower().startswith("vitruvio") for d in distributions())
    registry = LocalLayoutRegistry(root / "registry")
    actor = Actor(id="author@example.org", kind=ActorKind.HUMAN)
    source = Brain.open(root / "source", actor=actor)
    source.ingest(CONTENT, RegistrationRequest(media_type="text/plain", actor=actor), fixture)
    await source.push(registry, REFERENCE, "v1")

    reader = Brain.open(root / "reader", actor=Actor(id="reader@example.org", kind=ActorKind.HUMAN))
    await reader.pull(registry, REFERENCE, "v1")
    assert reader.verify()
    assert reader.snapshot().digest == source.snapshot().digest
    (canonical,) = reader.module(MemoryType.CANONICAL).block_ids
    (semantic,) = reader.module(MemoryType.SEMANTIC).block_ids
    assert str(canonical) in reader.resolve(semantic).payload()["evidence"]
    assert reader.resolve(semantic).payload()["statement"] == "x = 1"

    blob = OciDigest.parse(reader.resolve(canonical).payload()["blob"])
    assert reader.store.get_bytes(blob) == CONTENT
    records = (block.payload()["record"] for block in reader.module(MemoryType.PROVENANCE).blocks())
    assert any(
        row["record_type"] == "derivation" and row["block"] == str(semantic) and str(canonical) in row["derived_from"]
        for row in records
    )
    assert reader.history()
    assert reader.snapshot().digest in reader.reachable_history()
    print(f"pyboltzmann {version('pyboltzmann')} verified the unsigned fixture without Vitruvio")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        asyncio.run(probe(Path(directory)))
