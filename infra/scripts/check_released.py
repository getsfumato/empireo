"""Round-trip a synthetic brain against the CI-only loopback registry."""

import asyncio
from importlib.metadata import distribution, version
from pathlib import Path
from tempfile import TemporaryDirectory

from boltzmann.blocks.provenance import Actor, ActorKind
from boltzmann.brain import Brain
from boltzmann.distribution.oras_client import OrasRegistryClient
from boltzmann.ingest.register import RegistrationRequest
from vitruvio.runtime.media_results import with_media


async def check() -> None:
    expected = dict(
        line.split("=", 1)
        for line in Path("infra/runtime.env").read_text().splitlines()
        if line.startswith("VITRUVIO_")
    )
    assert version("vitruvio-runtime") == expected["VITRUVIO_VERSION"]
    assert callable(with_media)
    for package in ("vitruvio-runtime", "pyboltzmann"):
        assert "editable" not in (distribution(package).read_text("direct_url.json") or "")
    with TemporaryDirectory() as temp:
        actor = Actor(id="example/ci", kind=ActorKind.AGENT)
        source = Brain.open(Path(temp) / "source", actor=actor)
        source.register(b"release smoke test", RegistrationRequest(actor=actor, media_type="text/plain"))
        registry = OrasRegistryClient(insecure=True)
        ref = "localhost:15987/ci/synthetic"
        await source.push(registry, ref, "latest")
        restored = Brain.open(Path(temp) / "restored", actor=actor)
        await restored.pull(registry, ref, "latest")
        assert restored.verify()
        assert restored.snapshot().digest == source.snapshot().digest


if __name__ == "__main__":
    asyncio.run(check())
