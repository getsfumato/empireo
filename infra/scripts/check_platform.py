"""Start the API and install a brain from the disposable CI registry."""

import asyncio
import os
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

# before the settings are read: this check starts the API with its built-in hook secret
os.environ.setdefault("EMPIREO_ENV", "development")

from boltzmann.authenticity import Scope, SshPublicKey, TrustedKey, TrustRoot, rfc4253_signature
from boltzmann.blocks.provenance import Actor, ActorKind
from boltzmann.brain import Brain
from boltzmann.distribution.oras_client import OrasRegistryClient
from boltzmann.ingest.pipelines import register_pipeline
from boltzmann.ingest.register import RegistrationRequest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from empireo_api.brains.clients import RegistryAccess
from empireo_api.brains.indexer import fetch_index
from empireo_api.brains.reader.service import install, install_root, open_service
from empireo_api.jobs import WorkerSettings
from empireo_api.main import create_app
from empireo_api.settings import settings
from fastapi.testclient import TestClient


class PlainText:
    name = "contract-text"
    version = "1"
    output_media_type = "text/plain"

    def accepts(self, media_type):
        return media_type == "text/markdown"

    def normalize(self, data):
        return data.removeprefix(b"# ")


PLAIN_TEXT = PlainText()


def signed_brain(root):
    actor = Actor(id="example/ci", kind=ActorKind.AGENT)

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
        keys=(TrustedKey(key=signer.public_key, scopes=(Scope.INGEST, Scope.COMMIT, Scope.GOVERN), since=1),),
    )
    brain = Brain.init(root / "source", actor=actor, trust_root=trust, signers=[signer])

    register_pipeline(PLAIN_TEXT)
    brain.register(
        b"# Platform\nContract example.\n",
        RegistrationRequest(
            actor=actor, media_type="text/markdown", origin="test:platform", normalize_with=PLAIN_TEXT.name
        ),
    )
    brain.sign(signer)
    return brain, actor, signer


def check(root: Path):
    assert find_spec("vitruvio") is None
    assert WorkerSettings.functions
    settings.cache_dir = root / "cache"
    with TestClient(create_app()) as api:
        assert api.get("/health/live").is_success
    brain, _, _ = signed_brain(root)
    registry = OrasRegistryClient(insecure=True)
    ref = f"localhost:15987/ci/platform-{uuid4().hex}"
    asyncio.run(brain.push(registry, ref, "stable"))
    manifest = asyncio.run(registry.resolve(ref, "stable"))
    access = RegistryAccess(registry, ref, ref, "localhost:15987", True, True)
    digest = str(manifest.digest)
    indexed = fetch_index(access, ["stable"])
    assert indexed.heads["stable"].manifest_digest == digest, indexed.errors
    result = install(access, "stable", digest)
    assert result.integrity and result.snapshot_digest == str(brain.snapshot().digest)
    assert result.authenticity["state"] == "authorized"
    reader = open_service(install_root(ref, digest))
    assert reader.has_content(reader.blocks("canonical")["rows"][0]["blob"])
    return ref, digest


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        check(Path(directory))
