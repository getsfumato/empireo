"""Local OCI registries for BYO draft, CLI review, and verified promotion."""

from __future__ import annotations

import asyncio
import base64
import importlib.util
import json
import os
import shutil
import socket
import ssl
import subprocess
import threading
import time
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import httpx
import oras.provider
import pytest
from boltzmann.authenticity import sshsig
from boltzmann.distribution.oras_client import OrasRegistryClient
from boltzmann.ingest.pipelines import register_pipeline
from boltzmann.ingest.register import RegistrationRequest
from cryptography.fernet import Fernet
from empireo_api.brains import retention
from empireo_api.brains.clients import access_for, hosted_access
from empireo_api.brains.reader.service import install, install_root
from empireo_api.db import Brain as BrainRow
from empireo_api.db import BrainHead, BrainInstall, PersonalAccessToken, Project, RegistryCredential, SshKey, User
from empireo_api.db.base import utcnow
from empireo_api.db.models import (
    DraftRetention,
    DraftSource,
    Entitlement,
    MirrorRetention,
    PublicationFence,
    RuntimeJob,
    SigningRequest,
)
from empireo_api.registries.crypto import encrypt
from empireo_api.settings import settings
from empireo_api.tokens.service import mint
from sqlalchemy import select

from tests.test_projects import onboard

HOST = "byo.registry.test"
REPO = "acme/brain"
USER = "robot"
SECRET = "push-secret"
READ_USER = "robot-ro"
READ_SECRET = "pull-secret"
READ_TOKEN = "read-token"
REGISTRY_BIN = os.environ.get("BYO_REGISTRY_BIN") or shutil.which("registry") or "/tmp/byo-registry/registry"
ROOT = Path(__file__).resolve().parents[3]

pytestmark = pytest.mark.skipif(not Path(REGISTRY_BIN).is_file(), reason="requires a local registry binary")


_PLATFORM = None


def _platform():
    global _PLATFORM
    if _PLATFORM is None:
        spec = importlib.util.spec_from_file_location("check_platform", ROOT / "infra/scripts/check_platform.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        register_pipeline(module.PLAIN_TEXT)
        _PLATFORM = module
    return _PLATFORM


def _port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _certs(root: Path) -> tuple[Path, Path, Path]:
    ca_key, ca = root / "ca.key", root / "ca.crt"
    key, cert = root / "server.key", root / "server.crt"
    quiet = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    subprocess.check_call(
        ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1", "-subj", "/CN=byo-ca",
         "-keyout", str(ca_key), "-out", str(ca)],
        **quiet,
    )
    subprocess.check_call(
        ["openssl", "req", "-newkey", "rsa:2048", "-nodes", "-subj", f"/CN={HOST}",
         "-keyout", str(key), "-out", str(root / "server.csr")],
        **quiet,
    )
    ext = root / "ext.cnf"
    ext.write_text(f"subjectAltName=DNS:{HOST},IP:127.0.0.1\n")
    subprocess.check_call(
        ["openssl", "x509", "-req", "-in", str(root / "server.csr"), "-CA", str(ca), "-CAkey", str(ca_key),
         "-CAcreateserial", "-days", "1", "-extfile", str(ext), "-out", str(cert)],
        **quiet,
    )
    return ca, cert, key


class _Proxy(BaseHTTPRequestHandler):
    backend = ""
    mode = "basic"
    token = "repo-token"

    def log_message(self, *_args):
        return

    def _send(self, status, body=b"", headers=None):
        self.send_response(status)
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _challenge(self):
        # ORAS TokenAuth treats every 401 as a token challenge, including Basic registries.
        self._send(
            401,
            headers={"WWW-Authenticate": f'Bearer realm="https://{self.headers["Host"]}/auth",service="{HOST}"'},
        )

    def _basic_header(self, username: str, secret: str) -> str:
        return "Basic " + base64.b64encode(f"{username}:{secret}".encode()).decode()

    def _basic_ok(self) -> bool:
        header = self.headers.get("Authorization", "")
        return header in {self._basic_header(USER, SECRET), self._basic_header(READ_USER, READ_SECRET)}

    def _access(self) -> str | None:
        header = self.headers.get("Authorization", "")
        if header in {self._basic_header(USER, SECRET), f"Bearer {self.token}"}:
            return "write"
        if header in {self._basic_header(READ_USER, READ_SECRET), f"Bearer {READ_TOKEN}"}:
            return "read"
        return None

    def _authorized(self) -> bool:
        access = self._access()
        if access is None:
            return False
        return self.mode == "basic" or self.headers.get("Authorization", "").startswith("Bearer ")

    def _allowed(self) -> bool:
        path = urlsplit(self.path).path
        return path in {"/v2", "/v2/", "/auth"} or path == f"/v2/{REPO}" or path.startswith(f"/v2/{REPO}/")

    def _issue(self):
        header = self.headers.get("Authorization", "")
        if header == self._basic_header(USER, SECRET):
            token = self.token
        elif header == self._basic_header(READ_USER, READ_SECRET):
            token = READ_TOKEN
        else:
            self._challenge()
            return
        scope = (parse_qs(urlsplit(self.path).query).get("scope") or [""])[0]
        if scope and not scope.startswith(f"repository:{REPO}:"):
            self._send(403)
            return
        body = json.dumps({"token": token, "access_token": token}).encode()
        self._send(200, body, {"Content-Type": "application/json"})

    def _forward(self):
        if not self._allowed():
            self._send(403)
            return
        path = urlsplit(self.path).path
        if path == "/auth":
            self._issue()
            return
        if not self._authorized():
            self._challenge()
            return
        if self.command in {"POST", "PUT", "PATCH", "DELETE"} and self._access() != "write":
            self._send(403)
            return
        length = int(self.headers.get("Content-Length") or 0)
        payload = self.rfile.read(length) if length else None
        headers = {key: value for key, value in self.headers.items() if key.lower() != "host"}
        with httpx.Client(timeout=30, trust_env=False) as client:
            response = client.request(self.command, self.backend + self.path, headers=headers, content=payload)
        out = {}
        for key, value in response.headers.items():
            if key.lower() in {"transfer-encoding", "connection", "content-encoding", "content-length"}:
                continue
            if key.lower() == "location":
                value = value.replace(self.backend, f"https://{self.headers['Host']}")
            out[key] = value
        self._send(response.status_code, response.content, out)

    do_GET = do_HEAD = do_PUT = do_POST = do_PATCH = do_DELETE = _forward


def _serve_proxy(port: int, cert: Path, key: Path, backend: str, mode: str):
    handler = type("Handler", (_Proxy,), {"backend": backend, "mode": mode})
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def _start_registry(port: int, root: Path) -> subprocess.Popen:
    config = root / f"registry-{port}.yml"
    store = root / f"store-{port}"
    config.write_text(
        "version: 0.1\n"
        "storage:\n"
        "  delete:\n"
        "    enabled: true\n"
        "  filesystem:\n"
        f"    rootdirectory: {store}\n"
        "http:\n"
        f"  addr: 127.0.0.1:{port}\n"
    )
    process = subprocess.Popen(
        [REGISTRY_BIN, "serve", str(config)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    for _ in range(50):
        if process.poll() is not None:
            raise RuntimeError("registry exited")
        try:
            httpx.get(f"http://127.0.0.1:{port}/v2/", timeout=0.2, trust_env=False)
            return process
        except httpx.HTTPError:
            time.sleep(0.1)
    raise RuntimeError("registry startup timeout")


@pytest.fixture
def live_registry(tmp_path, monkeypatch):
    ca, cert, key = _certs(tmp_path)
    hosted_port = _port()
    hosted = _start_registry(hosted_port, tmp_path)
    backends = {}
    proxies = {}
    ports = {}
    processes = [hosted]
    for mode in ("basic", "bearer"):
        backend_port, proxy_port = _port(), _port()
        processes.append(_start_registry(backend_port, tmp_path))
        backends[mode] = backend_port
        ports[mode] = proxy_port
        proxies[mode] = _serve_proxy(proxy_port, cert, key, f"http://127.0.0.1:{backend_port}", mode)

    monkeypatch.setattr(settings, "registry_host", f"localhost:{hosted_port}")
    monkeypatch.setattr(settings, "registry_insecure", True)
    monkeypatch.setattr(settings, "cache_dir", tmp_path / "cache")
    monkeypatch.setattr(settings, "external_runtime_enabled", True)
    monkeypatch.setattr(settings, "allow_ssh_approval", True)
    monkeypatch.setattr(settings, "allow_custom_external_registries", True)
    monkeypatch.setattr(
        settings,
        "external_registry_hosts",
        [HOST, f"{HOST}:{ports['basic']}", f"{HOST}:{ports['bearer']}"],
    )
    monkeypatch.setattr(settings, "credential_key", Fernet.generate_key().decode())
    monkeypatch.setattr(settings, "pinned_draft_url", "https://runtime.example/v1/ingestions")
    monkeypatch.setattr(settings, "pinned_search_url", "https://runtime.example/v1/search")
    monkeypatch.setattr(settings, "pinned_explain_url", "https://runtime.example/v1/explain")
    monkeypatch.setattr(settings, "runtime_token", "service")
    monkeypatch.setattr(settings, "draft_source_bucket", "staged")
    monkeypatch.setattr(settings, "draft_idempotency_enabled", True)

    import certifi
    import empireo_api.registries.http as registry_http
    import empireo_api.registries.ssrf as ssrf

    monkeypatch.setattr(certifi, "where", lambda: str(ca))
    monkeypatch.setenv("SSL_CERT_FILE", str(ca))
    monkeypatch.setenv("REQUESTS_CA_BUNDLE", str(ca))
    from empireo_api.registries.guarded_requests import _PinnedHTTPSConnectionPool

    original_conn = _PinnedHTTPSConnectionPool._new_conn

    def trusted_conn(self):
        conn = original_conn(self)
        conn.ca_certs = str(ca)
        return conn

    monkeypatch.setattr(_PinnedHTTPSConnectionPool, "_new_conn", trusted_conn)
    if hasattr(registry_http, "_unpatched_request"):
        monkeypatch.setattr(registry_http, "request", registry_http._unpatched_request)

    original_resolve = ssrf.resolve_host_sync
    blocked = ssrf._blocked_ip

    def resolve_sync(name: str, port: int) -> list[str]:
        if name == HOST:
            return ["127.0.0.1"]
        if name in {"localhost", "localhost.localdomain"}:
            return ["127.0.0.1"]
        return original_resolve(name, port)

    async def resolve(name: str, port: int) -> list[str]:
        return resolve_sync(name, port)

    monkeypatch.setattr(ssrf, "resolve_host_sync", resolve_sync)
    monkeypatch.setattr(ssrf, "resolve_host", resolve)
    monkeypatch.setattr(ssrf, "_blocked_ip", lambda value: False if value == "127.0.0.1" else blocked(value))

    yield {"ca": ca, "ports": ports, "backend": backends, "hosted": hosted_port}
    for process in processes:
        process.terminate()
        process.wait(timeout=10)
    for server in proxies.values():
        server.shutdown()


def _client(host: str, ca: Path) -> OrasRegistryClient:
    registry = oras.provider.Registry(hostname=host, insecure=False, auth_backend="token")
    registry.auth.set_basic_auth(USER, SECRET)
    registry.session.verify = str(ca)
    token = httpx.get(
        f"https://{host}/auth",
        params={"service": HOST, "scope": f"repository:{REPO}:pull,push"},
        auth=(USER, SECRET),
        verify=str(ca),
        trust_env=False,
        timeout=10,
    )
    token.raise_for_status()
    registry.auth.set_token_auth(token.json()["token"])
    return OrasRegistryClient(insecure=False, registry=registry)


async def _publish_base(host: str, root: Path, ca: Path, *, force=False):
    platform = _platform()
    brain, actor, signer = platform.signed_brain(root)
    digest = await brain.push(_client(host, ca), f"{host}/{REPO}", "latest", force=force)
    return brain, actor, signer, str(digest)


async def _seed(client, auth, session_factory, host, digest, snapshot, signer):
    headers = await onboard(client, auth, "alice")
    assert (await client.post("/api/projects", json={"slug": "facultad"}, headers=headers)).status_code == 201
    device = mint()
    async with session_factory() as session:
        user = (await session.execute(select(User).where(User.handle == "alice"))).scalar_one()
        await session.merge(Entitlement(user_id=user.id, plan="runtime", source="manual", capabilities={}))
        project = (
            await session.execute(select(Project).where(Project.owner_user_id == user.id, Project.slug == "facultad"))
        ).scalar_one()
        credential = RegistryCredential(
            user_id=user.id,
            host=host,
            username=USER,
            token_ciphertext=encrypt(SECRET),
            provider="oci",
            status="active",
            can_pull=True,
            can_push=True,
        )
        session.add(credential)
        await session.flush()
        brain = BrainRow(
            project_id=project.id,
            slug="book",
            provider="external",
            repository=f"{host}/{REPO}",
            visibility="private",
            external_credential_id=credential.id,
            external_can_push=True,
        )
        session.add(brain)
        await session.flush()
        session.add(
            BrainHead(
                brain_id=brain.id, tag="latest", manifest_digest=digest, snapshot_digest=snapshot, module_summary={}
            )
        )
        session.add(
            SshKey(
                user_id=user.id,
                fingerprint=signer.public_key.fingerprint,
                public_key=signer.public_key.authorized_key,
                key_type="ssh-ed25519",
                verified_at=utcnow(),
            )
        )
        session.add(
            PersonalAccessToken(
                user_id=user.id,
                name="cli",
                client="cli",
                prefix=device.prefix,
                token_hash=device.token_hash,
                scopes=["api:write", "registry:write"],
            )
        )
        await session.commit()
        return headers, user, brain, device.plain


async def _install_ready(session_factory, brain, digest, key):
    async with session_factory() as session:
        row = await session.get(BrainRow, brain.id)
        access = await access_for(session, row, key)
        outcome = await asyncio.to_thread(install, access, "latest", digest)
        session.add(
            BrainInstall(
                manifest_digest=digest,
                repository=row.repository,
                tag="latest",
                path=str(install_root(row.repository, digest)),
                state="ready",
                snapshot_digest=outcome.snapshot_digest,
                integrity=True,
            )
        )
        await session.commit()


async def _ingest_and_draft(
    client, headers, session_factory, user, brain, digest, monkeypatch, key, local, actor, ca, host
):
    seen = {}

    async def submit(url, resource, head, key, parameters, *, output=None, submission_id=None, registry_auth=None):
        seen["auth"] = registry_auth
        seen["output"] = output
        return {"job_id": uuid4().hex}

    monkeypatch.setattr("empireo_api.brains.reader.gateway.submit", submit)
    source_id = uuid4()
    async with session_factory() as session:
        session.add(
            DraftSource(
                id=source_id,
                user_id=user.id,
                brain_id=brain.id,
                media_type="text/plain",
                digest=digest,
                bucket="staged",
                expires_at=datetime.now(UTC) + timedelta(hours=1),
            )
        )
        await session.commit()
    ingested = await client.post(
        "/api/runtime/v1/ingestions",
        headers=headers,
        json={
            "owner": "alice",
            "project": "facultad",
            "brain": "book",
            "source_id": str(source_id),
            "media_type": "text/plain",
        },
    )
    assert ingested.status_code == 202, ingested.text
    assert seen["auth"] is None
    staging = f"{settings.registry_host}/alice/facultad-book"
    draft_repo = staging + "-draft"
    assert seen["output"] == draft_repo
    async with session_factory() as session:
        job = await session.scalar(select(RuntimeJob).where(RuntimeJob.brain_id == brain.id))
        upstream, job_id = job.upstream_id, job.id
    platform = _platform()
    local.register(
        b"# Draft addition\nMore notes.\n",
        RegistrationRequest(
            actor=actor, media_type="text/markdown", origin="test:draft", normalize_with=platform.PLAIN_TEXT.name
        ),
    )
    draft_access = hosted_access(draft_repo, key, ("pull", "push"), timeout=20)
    await local.push(draft_access.client, draft_repo, f"ingest-{upstream.hex}")
    draft_digest = str((await draft_access.client.resolve(draft_repo, f"ingest-{upstream.hex}")).digest)

    async def draft_status(job, output):
        return {"job_id": job.id, "status": "completed", "draft_digest": draft_digest}

    monkeypatch.setattr("empireo_api.brains.reader.gateway.draft_status", draft_status)
    return job_id, draft_digest, staging, draft_repo


async def _approve(client, headers, device, signer, job_id, snapshot_holder):
    created = await client.post(
        "/api/signing-requests", headers=headers, json={"job_id": str(job_id), "confirmation": "ssh"}
    )
    assert created.status_code == 200, created.text
    code = created.json()["code"]
    cli = {"Authorization": "Bearer " + device}
    access = await client.post(f"/api/signing-requests/{code}/review-access", headers=cli)
    assert access.status_code == 200, access.text
    review = access.json()
    binding = {
        k: review[k]
        for k in ("id", "code", "repository", "tag", "base_digest", "draft_digest", "snapshot", "confirmation")
    }
    binding["fingerprint"] = signer.public_key.fingerprint
    challenge = await client.post(f"/api/signing-requests/{code}/challenge", headers=cli, json=binding)
    assert challenge.status_code == 200, challenge.text
    nonce = challenge.json()["nonce"]
    record = snapshot_holder.sign(signer)
    assert str(record.snapshot) == review["snapshot"]
    message = json.dumps(
        {"binding": binding, "nonce": nonce, "record_digest": str(record.digest)},
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    proof = sshsig.sign(message, signer, namespace="empireo-approval-v1").armored()
    submitted = await client.post(
        f"/api/signing-requests/{code}/signatures",
        headers=cli,
        json={"nonce": nonce, "signature": record.model_dump(mode="json"), "proof": proof},
    )
    return code, review, submitted, binding, nonce, record, proof


@pytest.mark.parametrize("mode", ["basic", "bearer"])
async def test_byo_cli_review_and_promotion(
    client, auth, app, session_factory, live_registry, tmp_path, monkeypatch, mode
):
    host = f"{HOST}:{live_registry['ports'][mode]}"
    local, actor, signer, digest = await _publish_base(host, tmp_path / mode, live_registry["ca"])
    snapshot = str(local.snapshot().digest)
    headers, user, brain, device = await _seed(client, auth, session_factory, host, digest, snapshot, signer)
    await _install_ready(session_factory, brain, digest, app.state.token_signing_key)
    job_id, draft_digest, staging, _draft = await _ingest_and_draft(
        client, headers, session_factory, user, brain, digest, monkeypatch,
        app.state.token_signing_key, local, actor, live_registry["ca"], host,
    )
    code, review, submitted, binding, nonce, record, proof = await _approve(
        client, headers, device, signer, job_id, local
    )
    assert review["repository"] == staging
    inbox = (await client.get("/api/signing-requests", headers=headers)).json()
    assert inbox[0]["repository"] == f"{host}/{REPO}"
    assert submitted.status_code == 200, submitted.text
    detail = (await client.get(f"/api/signing-requests/{code}", headers={"Authorization": "Bearer " + device})).json()
    assert detail["repository"] == staging
    assert detail["published_repository"] == f"{host}/{REPO}"
    assert detail["status"] == "approved", detail
    from empireo_api import metrics

    assert metrics.snapshot().get("promotion.success.oci", 0) >= 1

    target = _client(host, live_registry["ca"])
    live = await target.resolve(f"{host}/{REPO}", "latest")
    assert str(live.digest) == draft_digest
    remote = target.registry
    by_digest = remote.do_request(
        f"https://{host}/v2/{REPO}/manifests/{draft_digest}",
        "GET",
        headers={"Accept": "application/vnd.oci.image.manifest.v1+json"},
    )
    assert by_digest.status_code == 200
    catalog = httpx.get(
        f"http://127.0.0.1:{live_registry['backend'][mode]}/v2/_catalog", timeout=5, trust_env=False
    )
    assert "sha256" not in catalog.json().get("repositories", [])

    again = await client.post(
        f"/api/signing-requests/{code}/signatures",
        headers={"Authorization": "Bearer " + device},
        json={"nonce": nonce, "signature": record.model_dump(mode="json"), "proof": proof},
    )
    assert again.status_code in {200, 409}
    async with session_factory() as session:
        assert await session.get(PublicationFence, f"{host}/{REPO}") is None
        item = await session.scalar(select(SigningRequest).where(SigningRequest.code == code))
        assert item.status == "approved"


async def _move_tag(host, ca, digest):
    client = _client(host, ca)
    remote = client.registry
    body = remote.do_request(
        f"https://{host}/v2/{REPO}/manifests/{digest}",
        "GET",
        headers={"Accept": "application/vnd.oci.image.manifest.v1+json"},
    )
    assert body.status_code == 200
    put = remote.do_request(
        f"https://{host}/v2/{REPO}/manifests/latest",
        "PUT",
        headers={"Content-Type": "application/vnd.oci.image.manifest.v1+json"},
        data=body.content,
    )
    assert put.status_code in {200, 201}


async def _prepared(client, auth, app, session_factory, live_registry, tmp_path, monkeypatch, name, mode="basic"):
    host = f"{HOST}:{live_registry['ports'][mode]}"
    local, actor, signer, digest = await _publish_base(host, tmp_path / name, live_registry["ca"])
    headers, user, brain, device = await _seed(
        client, auth, session_factory, host, digest, str(local.snapshot().digest), signer
    )
    await _install_ready(session_factory, brain, digest, app.state.token_signing_key)
    job_id, draft_digest, _staging, _draft = await _ingest_and_draft(
        client,
        headers,
        session_factory,
        user,
        brain,
        digest,
        monkeypatch,
        app.state.token_signing_key,
        local,
        actor,
        live_registry["ca"],
        host,
    )
    return host, local, signer, digest, headers, device, job_id, draft_digest


async def test_stale_base_marks_the_request_stale(
    client, auth, app, session_factory, live_registry, tmp_path, monkeypatch
):
    host, local, signer, digest, headers, device, job_id, _draft = await _prepared(
        client, auth, app, session_factory, live_registry, tmp_path, monkeypatch, "stale"
    )
    created = await client.post(
        "/api/signing-requests", headers=headers, json={"job_id": str(job_id), "confirmation": "ssh"}
    )
    assert created.status_code == 200, created.text
    other, _actor, _signer, other_digest = await _publish_base(
        host, tmp_path / "stale-other", live_registry["ca"], force=True
    )
    del other
    await _move_tag(host, live_registry["ca"], other_digest)
    code, _review, submitted, *_rest = await _approve(client, headers, device, signer, job_id, local)
    assert submitted.status_code in {200, 409}
    async with session_factory() as session:
        item = await session.scalar(select(SigningRequest).where(SigningRequest.code == code))
        assert item.status == "stale"
    from empireo_api import metrics

    assert metrics.snapshot().get("promotion.stale.oci", 0) >= 1
    live = await _client(host, live_registry["ca"]).resolve(f"{host}/{REPO}", "latest")
    assert str(live.digest) == other_digest
    del digest


async def test_partial_upload_can_be_retried(client, auth, app, session_factory, live_registry, tmp_path, monkeypatch):
    host, local, signer, _digest, headers, device, job_id, draft_digest = await _prepared(
        client, auth, app, session_factory, live_registry, tmp_path, monkeypatch, "retry"
    )
    from empireo_api import promotion

    original = promotion._push_manifest_by_digest
    calls = {"n": 0}

    def flaky(remote, repository, manifest, store):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("upload interrupted")
        return original(remote, repository, manifest, store)

    monkeypatch.setattr(promotion, "_push_manifest_by_digest", flaky)
    code, _review, submitted, binding, nonce, record, proof = await _approve(
        client, headers, device, signer, job_id, local
    )
    assert submitted.status_code == 200, submitted.text
    async with session_factory() as session:
        item = await session.scalar(select(SigningRequest).where(SigningRequest.code == code))
        assert item.status == "publishing"
        item.status = "publishing"
        await session.commit()
    from empireo_api.signing import finish

    async with session_factory() as session:
        user = (await session.execute(select(User).where(User.handle == "alice"))).scalar_one()
        await finish(session, user, app.state.token_signing_key, code)
    async with session_factory() as session:
        item = await session.scalar(select(SigningRequest).where(SigningRequest.code == code))
        assert item.status == "approved"
    live = await _client(host, live_registry["ca"]).resolve(f"{host}/{REPO}", "latest")
    assert str(live.digest) == draft_digest
    del binding, nonce, record, proof


@pytest.mark.parametrize("mode", ["basic", "bearer"])
async def test_post_check_race_and_concurrent_tag_write(
    client, auth, app, session_factory, live_registry, tmp_path, monkeypatch, mode
):
    host, local, signer, digest, headers, device, job_id, draft_digest = await _prepared(
        client, auth, app, session_factory, live_registry, tmp_path, monkeypatch, f"race-{mode}", mode
    )
    other, _actor, _signer, other_digest = await _publish_base(
        host, tmp_path / "race-other", live_registry["ca"], force=True
    )
    del other
    await _move_tag(host, live_registry["ca"], digest)

    from empireo_api import promotion

    original = promotion.publish_external

    def raced(job, item, record, draft, manifest, target, authorize, *, if_match=False):
        original(job, item, record, draft, manifest, target, authorize, if_match=if_match)
        _move_tag_sync(host, live_registry["ca"], other_digest)

    def _move_tag_sync(host, ca, digest):
        client_ = _client(host, ca)
        remote = client_.registry
        body = remote.do_request(
            f"https://{host}/v2/{REPO}/manifests/{digest}",
            "GET",
            headers={"Accept": "application/vnd.oci.image.manifest.v1+json"},
        )
        remote.do_request(
            f"https://{host}/v2/{REPO}/manifests/latest",
            "PUT",
            headers={"Content-Type": "application/vnd.oci.image.manifest.v1+json"},
            data=body.content,
        )

    monkeypatch.setattr(promotion, "publish_external", raced)
    code, _review, submitted, *_rest = await _approve(client, headers, device, signer, job_id, local)
    assert submitted.status_code == 200, submitted.text
    async with session_factory() as session:
        item = await session.scalar(select(SigningRequest).where(SigningRequest.code == code))
        assert item.status == "failed"
        assert item.failure_code == "EXTERNAL_PROMOTION_RACED"
        assert await session.get(PublicationFence, f"{host}/{REPO}") is None
    from empireo_api import metrics

    assert metrics.snapshot().get("promotion.raced.oci", 0) >= 1
    live = await _client(host, live_registry["ca"]).resolve(f"{host}/{REPO}", "latest")
    assert str(live.digest) == other_digest
    del draft_digest


async def _mirror_tags(key, repository):
    access = hosted_access(repository, key, ("pull",), timeout=10)
    try:
        return list(await access.client.list_tags(repository))
    except Exception:
        return []


async def test_passkey_approval_promotes_a_byo_draft(
    client, auth, app, session_factory, live_registry, tmp_path, monkeypatch
):
    import secrets

    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from empireo_api.db.models import SigningCredential
    from fido2.cose import EdDSA
    from fido2.utils import websafe_encode
    from fido2.webauthn import AttestedCredentialData

    from tests.test_passkeys import BASE, ORIGIN, reply

    monkeypatch.setattr(settings, "passkey_origin", ORIGIN)
    host = f"{HOST}:{live_registry['ports']['basic']}"
    local, actor, signer, digest = await _publish_base(host, tmp_path / "passkey", live_registry["ca"])
    headers, user, brain, device = await _seed(
        client, auth, session_factory, host, digest, str(local.snapshot().digest), signer
    )
    await _install_ready(session_factory, brain, digest, app.state.token_signing_key)
    job_id, draft_digest, staging, _draft = await _ingest_and_draft(
        client, headers, session_factory, user, brain, digest, monkeypatch,
        app.state.token_signing_key, local, actor, live_registry["ca"], host,
    )
    created = await client.post(
        "/api/signing-requests", headers=headers, json={"job_id": str(job_id), "confirmation": "passkey"}
    )
    assert created.status_code == 200, created.text
    code = created.json()["code"]
    cli = {"Authorization": "Bearer " + device}
    review = (await client.post(f"/api/signing-requests/{code}/review-access", headers=cli)).json()
    assert review["repository"] == staging
    binding = {
        k: review[k]
        for k in ("id", "code", "repository", "tag", "base_digest", "draft_digest", "snapshot", "confirmation")
    }
    binding["fingerprint"] = signer.public_key.fingerprint
    challenge = await client.post(f"/api/signing-requests/{code}/challenge", headers=cli, json=binding)
    assert challenge.status_code == 200, challenge.text
    nonce = challenge.json()["nonce"]
    record = local.sign(signer)
    message = json.dumps(
        {"binding": binding, "nonce": nonce, "record_digest": str(record.digest)},
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    proof = sshsig.sign(message, signer, namespace="empireo-approval-v1").armored()
    private = Ed25519PrivateKey.generate()
    cred = secrets.token_bytes(32)
    salt = secrets.token_urlsafe(32)
    material = AttestedCredentialData.create(bytes(16), cred, EdDSA.from_cryptography_key(private.public_key()))
    async with session_factory() as session:
        key_id = await session.scalar(select(SshKey.id).where(SshKey.fingerprint == signer.public_key.fingerprint))
        session.add(
            SigningCredential(
                key_id=key_id,
                credential=websafe_encode(cred),
                origin=ORIGIN,
                salt=salt,
                material=bytes(material),
                counter=0,
            )
        )
        await session.commit()
    started = await client.post(
        BASE + "/start",
        headers=cli,
        json={
            "purpose": "approve",
            "binding": binding,
            "nonce": nonce,
            "fingerprint": signer.public_key.fingerprint,
            "credentials": {websafe_encode(cred): salt},
            "scopes": record.model_dump(mode="json")["scopes"],
            "required_scopes": record.model_dump(mode="json")["scopes"],
        },
    )
    assert started.status_code == 200, started.text
    ticket = started.json()["ticket"]
    browser = {**headers, "origin": ORIGIN}
    path = BASE + "/" + ticket
    options = (await client.post(path + "/options", headers=browser)).json()
    verified = await client.post(path + "/verify", headers=browser, json=reply(private, cred, options))
    assert verified.is_success, verified.text
    submitted = await client.post(
        f"/api/signing-requests/{code}/signatures",
        headers=cli,
        json={"nonce": nonce, "signature": record.model_dump(mode="json"), "proof": proof, "ticket": ticket},
    )
    assert submitted.status_code == 200, submitted.text
    detail = (await client.get(f"/api/signing-requests/{code}", headers=cli)).json()
    assert detail["status"] == "approved", detail
    live = await _client(host, live_registry["ca"]).resolve(f"{host}/{REPO}", "latest")
    assert str(live.digest) == draft_digest


async def test_failed_ingest_still_schedules_mirror_cleanup(
    client, auth, app, session_factory, live_registry, tmp_path, monkeypatch
):
    from fastapi import HTTPException

    monkeypatch.setattr(settings, "draft_retention_enabled", True)
    host = f"{HOST}:{live_registry['ports']['basic']}"
    local, _actor, signer, digest = await _publish_base(host, tmp_path / "failed", live_registry["ca"])
    headers, user, brain, _device = await _seed(
        client, auth, session_factory, host, digest, str(local.snapshot().digest), signer
    )

    async def submit(*_args, **_kwargs):
        raise HTTPException(503, {"code": "runtime_unavailable"})

    monkeypatch.setattr("empireo_api.brains.reader.gateway.submit", submit)
    source_id = uuid4()
    async with session_factory() as session:
        session.add(
            DraftSource(
                id=source_id,
                user_id=user.id,
                brain_id=brain.id,
                media_type="text/plain",
                digest=digest,
                bucket="staged",
                expires_at=datetime.now(UTC) + timedelta(hours=1),
            )
        )
        await session.commit()
    ingested = await client.post(
        "/api/runtime/v1/ingestions",
        headers=headers,
        json={
            "owner": "alice",
            "project": "facultad",
            "brain": "book",
            "source_id": str(source_id),
            "media_type": "text/plain",
        },
    )
    assert ingested.status_code == 503, ingested.text
    staging = f"{settings.registry_host}/alice/facultad-book"
    tags = await _mirror_tags(app.state.token_signing_key, staging)
    assert "latest" in tags
    async with session_factory() as session:
        assert await session.scalar(select(DraftRetention.job_id)) is None
        row = await session.get(MirrorRetention, brain.id)
        assert row is not None
        row.expires_at = row.next_attempt = utcnow() - timedelta(minutes=1)
        await session.commit()
        await retention.collect(session, app.state.token_signing_key)
    assert await _mirror_tags(app.state.token_signing_key, staging) == []


async def test_skipped_mirror_cleanup_retries_and_removes_fallback_tags(
    client, auth, app, session_factory, live_registry, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "draft_retention_enabled", True)
    host = f"{HOST}:{live_registry['ports']['basic']}"
    local, actor, signer, digest = await _publish_base(host, tmp_path / "retry", live_registry["ca"])
    headers, user, brain, _device = await _seed(
        client, auth, session_factory, host, digest, str(local.snapshot().digest), signer
    )
    await _install_ready(session_factory, brain, digest, app.state.token_signing_key)
    job_id, _draft_digest, staging, draft_repo = await _ingest_and_draft(
        client, headers, session_factory, user, brain, digest, monkeypatch,
        app.state.token_signing_key, local, actor, live_registry["ca"], host,
    )
    key = app.state.token_signing_key
    access = hosted_access(staging, key, ("pull", "push"), timeout=10)
    manifest = await access.client.resolve(staging, "latest")
    remote = access.client.registry
    host_name, _, name = staging.partition("/")
    body = remote.do_request(
        f"http://{host_name}/v2/{name}/manifests/latest",
        "GET",
        headers={"Accept": "application/vnd.oci.image.manifest.v1+json"},
    )
    assert body.status_code == 200
    for tag in ("v2", "sha256-" + str(manifest.digest).removeprefix("sha256:")):
        put = remote.do_request(
            f"http://{host_name}/v2/{name}/manifests/{tag}",
            "PUT",
            headers={"Content-Type": "application/vnd.oci.image.manifest.v1+json"},
            data=body.content,
        )
        assert put.status_code in {200, 201}, put.text
    async with session_factory() as session:
        job = await session.get(RuntimeJob, job_id)
        first = await session.get(DraftRetention, job_id)
        if first is None:
            first = DraftRetention(
                job_id=job.id,
                brain_id=brain.id,
                upstream_id=job.upstream_id,
                repository=draft_repo,
                expires_at=utcnow() - timedelta(minutes=1),
                next_attempt=utcnow() - timedelta(minutes=1),
            )
            session.add(first)
        else:
            first.expires_at = first.next_attempt = utcnow() - timedelta(minutes=1)
        other = RuntimeJob(
            user_id=user.id, brain_id=brain.id, tag="v2", manifest_digest=digest, upstream_id=uuid4()
        )
        session.add(other)
        await session.flush()
        session.add(
            DraftRetention(
                job_id=other.id,
                brain_id=brain.id,
                upstream_id=other.upstream_id,
                repository=draft_repo,
                expires_at=utcnow() + timedelta(days=1),
                next_attempt=utcnow() + timedelta(days=1),
            )
        )
        mirror = await session.get(MirrorRetention, brain.id)
        mirror.expires_at = mirror.next_attempt = utcnow() - timedelta(minutes=1)
        await session.commit()
        await retention.collect(session, key)
        kept = await session.get(MirrorRetention, brain.id)
        assert kept.next_attempt is not None
    tags = await _mirror_tags(key, staging)
    assert "latest" in tags and "v2" in tags
    async with session_factory() as session:
        second = await session.scalar(select(DraftRetention).where(DraftRetention.job_id != job_id))
        second.expires_at = second.next_attempt = utcnow() - timedelta(minutes=1)
        mirror = await session.get(MirrorRetention, brain.id)
        mirror.next_attempt = utcnow() - timedelta(minutes=1)
        await session.commit()
        await retention.collect(session, key)
    assert await _mirror_tags(key, staging) == []


def _ok_runtime(monkeypatch, captured):
    from empireo_api.brains.reader import gateway

    async def exchange(url, payload=None, token=None, *, output_token=None, submission_id=None):
        captured.append({"url": url, "json": payload, "token": token})
        data = {"manifest_digest": payload["brain"]["expected_manifest_digest"]}
        if str(url).endswith("/explain"):
            data["explanation"] = {"chosen": {"operators": [{"op": "Resolve"}]}, "degradations": []}
        else:
            data["evidence"] = {"matches": []}
            data["embedding"] = {"declared": [], "effective": [], "semantic": True}
        return data

    monkeypatch.setattr(gateway, "_exchange", exchange)


async def _connect(client, auth, session_factory, host, *, username, secret, can_push):
    headers = await onboard(client, auth, "alice")
    assert (await client.post("/api/projects", json={"slug": "facultad"}, headers=headers)).status_code == 201
    async with session_factory() as session:
        user = (await session.execute(select(User).where(User.handle == "alice"))).scalar_one()
        await session.merge(Entitlement(user_id=user.id, plan="runtime", source="manual", capabilities={}))
        await session.commit()
    created = await client.post(
        "/api/me/registry-credentials",
        headers=headers,
        json={
            "host": host,
            "username": username,
            "token": secret,
            "provider": "oci",
            "repository": REPO,
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert secret not in created.text
    assert body["can_pull"] is True
    assert body["can_push"] is can_push
    linked = await client.post(
        "/api/projects/alice/facultad/brains/link",
        headers=headers,
        json={"repository": f"{host}/{REPO}", "slug": "book", "credential_id": body["id"], "visibility": "private"},
    )
    assert linked.status_code == 201, linked.text
    assert secret not in linked.text
    return headers, body, linked.json()


@pytest.mark.parametrize("mode", ["basic", "bearer"])
async def test_read_only_live_registry(client, auth, session_factory, live_registry, tmp_path, monkeypatch, mode):
    from empireo_api import metrics

    metrics.reset()
    host = f"{HOST}:{live_registry['ports'][mode]}"
    _local, _actor, _signer, digest = await _publish_base(host, tmp_path / f"ro-{mode}", live_registry["ca"])
    headers, credential, linked = await _connect(
        client, auth, session_factory, host, username=READ_USER, secret=READ_SECRET, can_push=False
    )
    assert linked["external_can_push"] is False
    page = await client.get("/api/b/alice/facultad/book", headers=headers)
    assert page.status_code == 200, page.text
    assert page.json()["head"]["manifest_digest"] == digest
    captured = []
    _ok_runtime(monkeypatch, captured)
    search = await client.post("/api/b/alice/facultad/book/search", headers=headers, json={"text": "notes", "limit": 5})
    assert search.status_code == 200, search.text
    assert search.json()["manifest_digest"] == digest
    assert READ_SECRET not in search.text
    refused = await client.post(
        "/api/runtime/v1/ingestions",
        headers=headers,
        json={
            "owner": "alice",
            "project": "facultad",
            "brain": "book",
            "source_id": str(uuid4()),
            "media_type": "text/plain",
        },
    )
    assert refused.status_code == 403, refused.text
    assert refused.json()["detail"]["code"] == "EXTERNAL_WRITE_NOT_GRANTED"
    counts = metrics.snapshot()
    assert counts.get("check.success.oci", 0) >= 1
    assert counts.get("query.success.oci", 0) >= 1
    dumped = json.dumps(counts)
    assert READ_SECRET not in dumped and SECRET not in dumped
    del credential


@pytest.mark.parametrize("mode", ["basic", "bearer"])
async def test_read_write_live_registry(
    client, auth, app, session_factory, live_registry, tmp_path, monkeypatch, mode
):
    from empireo_api import metrics

    metrics.reset()
    host = f"{HOST}:{live_registry['ports'][mode]}"
    local, actor, _signer, digest = await _publish_base(host, tmp_path / f"rw-{mode}", live_registry["ca"])
    headers, credential, linked = await _connect(
        client, auth, session_factory, host, username=USER, secret=SECRET, can_push=True
    )
    assert linked["external_can_push"] is True
    captured = []
    _ok_runtime(monkeypatch, captured)
    search = await client.post("/api/b/alice/facultad/book/search", headers=headers, json={"text": "notes", "limit": 5})
    assert search.status_code == 200, search.text
    assert SECRET not in search.text
    async with session_factory() as session:
        user = (await session.execute(select(User).where(User.handle == "alice"))).scalar_one()
        brain = (await session.execute(select(BrainRow).where(BrainRow.slug == "book"))).scalar_one()
    await _install_ready(session_factory, brain, digest, app.state.token_signing_key)
    job_id, _draft, staging, _draft_repo = await _ingest_and_draft(
        client,
        headers,
        session_factory,
        user,
        brain,
        digest,
        monkeypatch,
        app.state.token_signing_key,
        local,
        actor,
        live_registry["ca"],
        host,
    )
    assert job_id
    assert staging.startswith(settings.registry_host)
    counts = metrics.snapshot()
    assert counts.get("check.success.oci", 0) >= 1
    assert counts.get("query.success.oci", 0) >= 1
    del credential
