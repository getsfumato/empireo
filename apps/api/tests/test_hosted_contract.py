"""Opt-in acceptance against an authenticated registry and an isolated query process."""

import asyncio
import hashlib
import io
import json
import os
import shlex
import subprocess
import threading
import time
import zipfile
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
import oras.provider
import pytest
from boltzmann.distribution.oras_client import OrasRegistryClient
from boltzmann.ingest.register import RegistrationRequest
from empireo_api.brains.clients import hosted_access
from empireo_api.brains.footprint import ACCEPT
from empireo_api.brains.indexer import apply_index, fetch_index
from empireo_api.brains.reader.runtime import PDF, WORD
from empireo_api.brains.reader.service import install, install_root
from empireo_api.db import Brain, BrainInstall
from empireo_api.db.models import RuntimeJob, UsageEvent
from empireo_api.proposals import planner, router
from empireo_api.registry_token.keys import mint
from empireo_api.settings import settings
from sqlalchemy import select

from tests.test_projects import onboard

pytestmark = pytest.mark.skipif(not os.getenv("CONTRACT_REGISTRY"), reason="requires isolated runtime-contract job")
BASE = "/api/b/alice/project/book"
HOST = "localhost:15988"


@pytest.fixture
def registry(app, tmp_path, monkeypatch):
    for name, value in {
        "registry_host": HOST,
        "registry_insecure": True,
        "cache_dir": tmp_path / "cache",
        "media_dir": tmp_path / "media",
        "runtime_token": os.environ["VITRUVIO_SERVER_AUTH_TOKEN"],
        "runtime_ca_file": Path(os.environ["CONTRACT_CA"]),
        "pinned_search_url": "",
        "pinned_explain_url": "",
    }.items():
        monkeypatch.setattr(settings, name, value)
    jwks = tmp_path / "jwks.json"
    jwks.write_text(json.dumps(app.state.token_signing_key.jwks()))
    config = tmp_path / "registry.json"
    config.write_text(
        json.dumps(
            {
                "version": "0.1",
                "storage": {"delete": {"enabled": True}, "filesystem": {"rootdirectory": str(tmp_path / "store")}},
                "http": {"addr": "127.0.0.1:15988"},
                "auth": {
                    "token": {
                        "issuer": settings.token_issuer,
                        "service": settings.token_service,
                        "realm": "http://localhost:15988/token",
                        "jwks": str(jwks),
                        "signingalgorithms": ["EdDSA"],
                    }
                },
            }
        )
    )
    process = subprocess.Popen([os.environ["CONTRACT_REGISTRY"], "serve", str(config)], stdout=subprocess.DEVNULL)
    try:
        for _ in range(50):
            assert process.poll() is None
            try:
                assert httpx.get(f"http://{HOST}/v2/", trust_env=False).status_code == 401
                break
            except httpx.ConnectError:
                time.sleep(0.1)
        else:
            pytest.fail("registry startup timeout")
        yield app.state.token_signing_key
    finally:
        process.terminate()
        process.wait(timeout=10)


async def publish(repository, key, root, *, marker=None, signers=None):
    from check_platform import PLAIN_TEXT, signed_brain

    token = mint(
        key,
        issuer=settings.token_issuer,
        audience=settings.token_service,
        subject="fixture",
        access=[{"type": "repository", "name": repository.split("/", 1)[1], "actions": ["pull", "push"]}],
        ttl_seconds=120,
    )
    remote = oras.provider.Registry(hostname=HOST, insecure=True, auth_backend="token")
    remote.auth.set_token_auth(token.token)
    client = OrasRegistryClient(insecure=True, registry=remote)
    brain, actor, signer = signed_brain(root)
    if signers is not None:
        signers.append(signer)
    request = RegistrationRequest(actor=actor, media_type="text/markdown", normalize_with=PLAIN_TEXT.name)
    brain.register(b"# Platform notes\nMore platform content.\n", request)
    if marker is not None:
        name, sentinels = marker
        registration = brain.register(f"# platform sentinel {name}\n".encode(), request)
        sentinels[name] = str(registration.block_id)
    brain.sign(signer)
    await brain.push(client, repository, "latest")
    brain.register(b"# Proposed addition\n", request)
    brain.sign(signer)
    await brain.push(client, repository, "offer")
    return brain, client


def ranked(root, text):
    """What the released client finds in an installed brain, by block."""
    local = """
import json,sys
from pathlib import Path
from vitruvio.kernel import resolve
from vitruvio.runtime import BrainService
service = BrainService(resolve(brain=Path(sys.argv[1]),actor_id="test@example.org"))
print(json.dumps([m["block_id"] for m in service.search(text=sys.argv[2])["matches"]]))
"""
    if os.getenv("CONTRACT_PYTHON"):
        command = [os.environ["CONTRACT_PYTHON"], "-c", local, str(root / "brain"), text]
    else:
        command = [
            "docker",
            "run",
            "--rm",
            "-v",
            f"{root}:/fixture:ro",
            "--entrypoint",
            "sh",
            "vitruvio-server-contract",
            "-ec",
            'cp -R /fixture/brain /tmp/local && python -c "$1" /tmp/local "$2"',
            "sh",
            local,
            text,
        ]
    return json.loads(subprocess.check_output(command))


async def snapshot(client, owner, repository):
    async def get(path):
        result = await client.get(BASE + path, headers=owner)
        assert result.status_code == 200, (path, result.status_code)
        return result

    rows = (await get("/modules/canonical/blocks")).json()["rows"]
    item = rows[0]
    output = [rows]
    for path in ("", "/history", "/catalog", "/blocks/" + item["block_id"]):
        output.append((await get(path)).json())
    output.append((await get("/content/" + item["blob"])).content)
    response = await client.post(
        BASE + "/proposals",
        headers=owner,
        json={
            "title": "Contract preview",
            "source_repository": repository,
            "source_tag": "offer",
            "target_branch": "latest",
        },
    )
    assert response.is_success, response.text
    preview = (await get("/proposals/" + str(response.json()["number"]))).json()
    assert preview["state"] == "planned", preview["error"]
    assert preview["plan_summary"]
    output.append(preview["plan_summary"])
    return output


async def test_private_contract(app, signer, client, auth, registry, session_factory, monkeypatch, tmp_path):
    owner = await onboard(client, auth, "alice")
    reader = await onboard(client, auth, "reader1")
    project = "/api/projects/alice/project"
    assert (await client.post("/api/projects", headers=owner, json={"slug": "project"})).is_success
    assert (
        await client.post(project + "/brains", headers=owner, json={"slug": "book", "visibility": "private"})
    ).is_success
    async with session_factory() as session:
        brain = (await session.execute(select(Brain))).scalar_one()
        ref = brain.repository
        offered, publisher = await publish(ref, registry, tmp_path)
        access = hosted_access(ref, registry)
        index = await asyncio.to_thread(fetch_index, access, ["latest"])
        await apply_index(session, brain, index)
        digest = index.heads["latest"].manifest_digest
        result = await asyncio.to_thread(install, access, "latest", digest)
        root = install_root(ref, digest)
        fields = asdict(result)
        fields.pop("warnings", None)
        session.add(BrainInstall(repository=ref, tag="latest", path=str(root), state="ready", **fields))
        await session.commit()

    async def schedule(proposal):
        async with session_factory() as db:
            await planner.plan_proposal(db, await db.merge(proposal), registry)

    monkeypatch.setattr(router, "schedule_plan", schedule)
    before = await snapshot(client, owner, ref)

    async def query(user, operation="search"):
        return await client.post(BASE + "/" + operation, headers=user, json={"text": "platform"})

    for op in ("search", "explain"):
        assert (await query(owner, op)).status_code == 503
        monkeypatch.setattr(settings, "pinned_" + op + "_url", "https://localhost:18443/v1/" + op)
        assert (await query(reader, op)).status_code == 404

    assert (
        await client.post(project + "/members", headers=owner, json={"handle": "reader1", "role": "reader"})
    ).is_success
    one, two, plan = await asyncio.gather(query(owner), query(reader), query(reader, "explain"))
    for response in (one, two, plan):
        assert response.is_success, response.text
        assert response.headers["cache-control"] == "private, no-store"
    assert plan.json()["manifest_digest"] == digest
    assert plan.json()["explanation"]["chosen"]["operators"]
    assert one.json()["matches"] == two.json()["matches"]
    assert "SEMANTIC_RANKING_UNAVAILABLE" in one.json()["warnings"]
    assert len(one.json()["matches"]) >= 2
    assert ranked(root, "platform") == [m["block_id"] for m in one.json()["matches"]]
    with monkeypatch.context() as rotated:
        rotated.setattr(settings, "runtime_token", "obsolete")
        assert (await query(owner)).status_code == 502
    for operation in ("search", "explain"):
        response = await client.post(
            "/api/runtime/v1/" + operation,
            headers=owner,
            json={"owner": "alice", "project": "project", "brain": "book", "text": "platform"},
        )
        assert response.is_success and response.json()["manifest_digest"] == digest
    after = await snapshot(client, owner, ref)
    # Reading an install updates its last-use timestamp.
    for value in (before, after):
        value[1]["install"].pop("updated_at", None)
    assert before == after
    hosted = bool(os.getenv("MCP_TEST_PYTHON"))
    if hosted:
        from tests.test_mcp import exercise_mcp

        row = before[0][0]
        await exercise_mcp(
            app, client, signer, tmp_path, monkeypatch, owner, project + "/members", row["block_id"], row["blob"], True
        )
    else:
        assert (await client.delete(project + "/members/reader1", headers=owner)).is_success
    assert (await query(reader)).status_code == 404
    await offered.push(publisher, ref, "latest")
    for operation in ("search", "explain"):
        moved = await query(owner, operation)
        assert moved.status_code == 409 and moved.json()["detail"]["code"] == "MANIFEST_CHANGED"
    async with session_factory() as db:
        events = (await db.scalars(select(UsageEvent))).all()
        assert sorted(event.name for event in events) == ["query.explain"] * (2 + hosted) + ["query.search"] * (
            3 + hosted
        )
        assert all(event.details["billable"] is False for event in events)


async def test_two_private_owners(client, auth, registry, session_factory, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "pinned_search_url", "https://localhost:18443/v1/search")
    owners = {}
    digests = {}
    sentinels = {}
    for name in ("alpha", "beta"):
        headers = owners[name] = await onboard(client, auth, name)
        assert (await client.post("/api/projects", headers=headers, json={"slug": "private"})).is_success
        assert (
            await client.post(
                f"/api/projects/{name}/private/brains", headers=headers, json={"slug": "book", "visibility": "private"}
            )
        ).is_success
        async with session_factory() as session:
            book = await session.scalar(select(Brain).where(Brain.repository.like(f"%/{name}/%")))
            folder = tmp_path / name
            folder.mkdir()
            await publish(book.repository, registry, folder, marker=(name, sentinels))
            access = hosted_access(book.repository, registry)
            index = await asyncio.to_thread(fetch_index, access, ["latest"])
            await apply_index(session, book, index)
            digests[name] = index.heads["latest"].manifest_digest
            await session.commit()
    assert digests["alpha"] != digests["beta"]

    async def read(user, name):
        response = await client.post(
            f"/api/b/{name}/private/book/search", headers=owners[user], json={"text": "platform"}
        )
        if user == name:
            assert response.status_code == 200, response.text
            assert response.json()["manifest_digest"] == digests[name]
            matches = {m["block_id"] for m in response.json()["matches"]}
            assert matches.intersection(sentinels.values()) == {sentinels[name]}
        else:
            assert response.status_code == 404
            assert digests[name] not in response.text

    for _ in range(2):
        await asyncio.gather(*(read(user, name) for user in owners for name in owners))


@pytest.fixture
def staged():
    objects = {}

    class Bucket(BaseHTTPRequestHandler):
        def do_PUT(self):
            if self.headers.get("If-None-Match") != "*" or self.path in objects:
                self.send_error(412)
                return
            objects[self.path] = self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200)
            self.end_headers()

        def do_GET(self):
            if self.path not in objects:
                self.send_error(404)
                return
            notes = objects[self.path]
            self.send_response(200)
            self.send_header("Content-Length", str(len(notes)))
            self.send_header("Content-Type", "text/plain")
            self.send_header("ETag", '"notes"')
            self.end_headers()
            if self.command == "GET":
                self.wfile.write(notes)

        do_HEAD = do_GET

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 15989), Bucket)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield
    server.shutdown()
    server.server_close()


async def work():
    done = await asyncio.to_thread(subprocess.run, shlex.split(os.environ["CONTRACT_WORKER"]), timeout=120)
    assert done.returncode == 0


async def drafting(client, auth, registry, session_factory, monkeypatch, tmp_path):
    """A private brain that accepts drafts: its owner, its repository, its index and who signs it."""
    from empireo_api import locks

    monkeypatch.setattr(locks, "_client", None)
    for name, value in {
        "pinned_draft_url": "https://localhost:18444/v1/ingestions",
        "draft_source_bucket": "staged",
        "draft_upload_endpoint": "http://127.0.0.1:15989",
        "draft_upload_access_key": "test",
        "draft_upload_secret_key": "test",
        "draft_idempotency_enabled": True,
        "draft_retention_enabled": True,
    }.items():
        monkeypatch.setattr(settings, name, value)
    owner = await onboard(client, auth, "alice")
    assert (await client.post("/api/projects", headers=owner, json={"slug": "project"})).is_success
    created = await client.post(
        "/api/projects/alice/project/brains", headers=owner, json={"slug": "book", "visibility": "private"}
    )
    assert created.is_success
    async with session_factory() as session:
        brain = (await session.execute(select(Brain))).scalar_one()
        source = brain.repository
        signers = []
        await publish(source, registry, tmp_path, signers=signers)
        index = await asyncio.to_thread(fetch_index, hosted_access(source, registry), ["latest"])
        await apply_index(session, brain, index)
        await session.commit()
    return owner, source, index, signers


def pdf_file():
    """A typed page about cranes, and another that is only a picture."""
    text = b"BT /F1 12 Tf 72 700 Td (Harbour cranes are inspected every spring by the port.) Tj ET"
    kids = b"/Type /Page /Parent 2 0 R /MediaBox [0 0 612 792]"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R 4 0 R] /Count 2 >>",
        b"<< %s /Contents 5 0 R /Resources << /Font << /F1 7 0 R >> >> >>" % kids,
        b"<< %s /Contents 6 0 R /Resources << /XObject << /I 8 0 R >> >> >>" % kids,
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(text), text),
        b"<< /Length 28 >>\nstream\nq 612 0 0 792 0 0 cm /I Do Q\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Type /XObject /Subtype /Image /Width 2 /Height 2 /ColorSpace /DeviceGray /BitsPerComponent 8 /Length 4 >>"
        b"\nstream\n\x00\xff\xff\x00\nendstream",
    ]
    out, offsets = b"%PDF-1.7\n", []
    for number, item in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, item)
    rows = b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    size = len(objects) + 1
    table = b"xref\n0 %d\n0000000000 65535 f \n%strailer\n<< /Size %d /Root 1 0 R >>\n" % (size, rows, size)
    return out + table + b"startxref\n%d\n%%%%EOF\n" % len(out)


def word_file():
    office = "http://schemas.openxmlformats.org"
    parts = {
        "[Content_Types].xml": f'<Types xmlns="{office}/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument'
        '.wordprocessingml.document.main+xml"/></Types>',
        "_rels/.rels": f'<Relationships xmlns="{office}/package/2006/relationships"><Relationship Id="r1" '
        f'Type="{office}/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        "</Relationships>",
        "word/document.xml": f'<w:document xmlns:w="{office}/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>'
        "Harbour cranes are inspected every spring.</w:t></w:r></w:p></w:body></w:document>",
    }
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name, text in parts.items():
            archive.writestr(name, text)
    return out.getvalue()


async def drafted(client, registry, owner, source, media_type, data):
    """Upload a document, let the released worker take it, and install the draft."""
    body = {"owner": "alice", "project": "project", "brain": "book", "tag": "latest"}
    uploaded = await client.post(
        "/api/runtime/v1/sources",
        params=body,
        content=data,
        headers={
            **owner,
            "Content-Type": media_type,
            "X-Content-SHA256": "sha256:" + hashlib.sha256(data).hexdigest(),
        },
    )
    assert uploaded.status_code == 201, uploaded.text
    body |= {"source_id": uploaded.json()["source_id"], "media_type": media_type}
    accepted = await client.post("/api/runtime/v1/ingestions", headers=owner, json=body)
    assert accepted.status_code == 202, accepted.text
    await work()
    done = (await client.get(f"/api/runtime/v1/ingestions/{accepted.json()['job_id']}", headers=owner)).json()
    assert done["status"] == "completed", done
    digest = done["draft_digest"]
    access = hosted_access(source + "-draft", registry)
    tags = await asyncio.to_thread(asyncio.run, access.client.list_tags(source + "-draft"))
    [tag] = [tag for tag in tags if tag.startswith("ingest-")]
    await asyncio.to_thread(install, access, tag, digest)
    return done, install_root(source + "-draft", digest)


@pytest.mark.skipif(not os.getenv("CONTRACT_WORKER"), reason="requires the ingestion API and its worker")
@pytest.mark.parametrize(("media_type", "document"), [(PDF, pdf_file), (WORD, word_file)])
async def test_a_document_becomes_a_searchable_draft(
    client, auth, registry, session_factory, monkeypatch, tmp_path, staged, media_type, document
):
    owner, source, _, _ = await drafting(client, auth, registry, session_factory, monkeypatch, tmp_path)
    done, root = await drafted(client, registry, owner, source, media_type, document())
    assert ranked(root, "harbour cranes inspected")
    assert done.get("pages") == ({"total": 2, "unread": 1, "read": 0} if media_type == PDF else None)


@pytest.fixture
def pages_model():
    """Whoever reads scanned pages for the worker. It keeps what it was asked."""
    asked = []

    class Model(BaseHTTPRequestHandler):
        def do_POST(self):
            asked.append(
                (self.path, self.headers["Authorization"], self.rfile.read(int(self.headers["Content-Length"])))
            )
            answer = {"choices": [{"finish_reason": "stop", "message": {"content": "The lighthouse lantern is lit."}}]}
            data = json.dumps(answer).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 15990), Model)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield asked
    server.shutdown()
    server.server_close()


@pytest.mark.skipif(not os.getenv("CONTRACT_WORKER"), reason="requires the ingestion API and its worker")
@pytest.mark.parametrize("agreed", [True, False])
async def test_a_scanned_page_is_read_only_when_the_owner_agreed(
    client, auth, registry, session_factory, monkeypatch, tmp_path, staged, pages_model, agreed
):
    for name, value in {
        "ocr_provider": "openai-compatible",
        "ocr_model": "pages",
        "ocr_base_url": "http://127.0.0.1:15990/v1",
    }.items():
        monkeypatch.setattr(settings, name, value)
    owner, source, _, _ = await drafting(client, auth, registry, session_factory, monkeypatch, tmp_path)
    if agreed:
        changed = await client.patch(
            "/api/projects/alice/project/brains/book", headers=owner, json={"ocr_recipient": "127.0.0.1"}
        )
        assert changed.is_success, changed.text
    done, root = await drafted(client, registry, owner, source, PDF, pdf_file())
    assert done["pages"] == {"total": 2, "unread": 0 if agreed else 1, "read": 1 if agreed else 0}
    assert [(path, key) for path, key, _ in pages_model] == [("/v1/chat/completions", "Bearer pages")] * agreed
    assert bool(ranked(root, "lighthouse lantern")) is agreed


@pytest.mark.skipif(not os.getenv("CONTRACT_WORKER"), reason="requires the ingestion API and its worker")
@pytest.mark.parametrize("approve", [False, "before", "after", "passkey", "expired", "timeout", "commit"])
async def test_a_draft_ends_in_its_own_repository(
    client, auth, registry, session_factory, monkeypatch, tmp_path, staged, approve
):
    """The whole path with the released server. CONTRACT_WORKER handles one job and exits."""
    owner, source, index, signers = await drafting(client, auth, registry, session_factory, monkeypatch, tmp_path)

    async def tags(repository):
        """Every tag, signatures included, and the manifest or index it names."""
        access = hosted_access(repository, registry)
        remote, name = access.client.registry, repository.partition("/")[2]
        found = {}
        for tag in await asyncio.to_thread(asyncio.run, access.client.list_tags(repository)):
            answer = remote.do_request(f"http://{HOST}/v2/{name}/manifests/{tag}", "GET", headers={"Accept": ACCEPT})
            assert answer.status_code == 200
            found[tag] = answer.content
        return found

    before = await tags(source)
    body = {"owner": "alice", "project": "project", "brain": "book", "tag": "latest"}
    notes = b"Harbour cranes are inspected every spring.\n"
    uploaded = await client.post(
        "/api/runtime/v1/sources",
        params=body,
        content=notes,
        headers={
            **owner,
            "Content-Type": "text/plain",
            "X-Content-SHA256": "sha256:" + hashlib.sha256(notes).hexdigest(),
        },
    )
    assert uploaded.status_code == 201, uploaded.text
    body |= {"source_id": uploaded.json()["source_id"], "media_type": "text/plain"}
    path = "/api/runtime/v1/ingestions"

    # its tokens run out while it waits
    monkeypatch.setattr(settings, "draft_token_ttl_seconds", 1)
    lost_id = None
    if not approve:
        from empireo_api.brains.reader import gateway
        from fastapi import HTTPException

        submit_real = gateway.submit

        async def lost_acceptance(*args, **kwargs):
            nonlocal lost_id
            lost_id = (await submit_real(*args, **kwargs))["job_id"]
            raise HTTPException(504, {"code": "RUNTIME_TIMEOUT"})

        with monkeypatch.context() as patch:
            patch.setattr(gateway, "submit", lost_acceptance)
            lost = await client.post(path, headers=owner, json=body)
            assert lost.status_code == 504, lost.text

    first = await client.post(path, headers=owner, json=body)
    assert first.status_code == 202, first.text
    if not approve:
        from uuid import UUID

        assert first.json()["job_id"] == lost.json()["detail"]["job_id"]
        async with session_factory() as session:
            assert await session.scalar(select(RuntimeJob.upstream_id)) == UUID(lost_id)
    await asyncio.sleep(2)
    await work()
    status = f"{path}/{first.json()['job_id']}"
    failed = (await client.get(status, headers=owner)).json()
    assert failed["error"] == {"code": "CREDENTIAL_EXPIRED", "retryable": True}

    monkeypatch.setattr(settings, "draft_token_ttl_seconds", 3600)
    again = await client.post(path, headers=owner, json=body)
    assert again.status_code == 202 and again.json() == first.json()
    await work()
    completed = (await client.get(status, headers=owner)).json()
    assert (await client.post(path, headers=owner, json=body)).json() == completed

    async with session_factory() as session:
        upstream = await session.scalar(select(RuntimeJob.upstream_id))
        events = (await session.scalars(select(UsageEvent).where(UsageEvent.name.like("draft.%")))).all()
        assert sorted(event.name for event in events) == ["draft.bytes", "draft.jobs", "draft.reserved"]
        assert all(event.details["billable"] is False and event.sent_at is None for event in events)
    drafts = source + "-draft"
    # what else is there are signatures, which are tags named after a digest
    assert [t for t in await tags(drafts) if not t.startswith("sha256-")] == [f"ingest-{upstream.hex}"]
    assert await tags(source) == before
    draft = await asyncio.to_thread(fetch_index, hosted_access(drafts, registry), [f"ingest-{upstream.hex}"])
    assert draft.heads[f"ingest-{upstream.hex}"].snapshot_digest != index.heads["latest"].snapshot_digest
    assert completed == {
        **first.json(),
        "status": "completed",
        "draft_digest": draft.heads[f"ingest-{upstream.hex}"].manifest_digest,
    }

    # Review against the installed target, never mutate its layout.
    digest = index.heads["latest"].manifest_digest
    result = await asyncio.to_thread(install, hosted_access(source, registry), "latest", digest)
    fields = asdict(result)
    fields.pop("warnings", None)
    async with session_factory() as session:
        session.add(
            BrainInstall(
                repository=source, tag="latest", path=str(install_root(source, digest)), state="ready", **fields
            )
        )
        await session.commit()
    inbox = "/api/signing-requests"
    payload = {"job_id": completed["job_id"]}
    from empireo_api import signing

    if approve:
        monkeypatch.setattr(settings, "protected_repositories", [source])
        monkeypatch.setattr(settings, "promotion_enabled", True)
        monkeypatch.setattr(settings, "allow_ssh_approval", True)
        payload["confirmation"] = "ssh"
        if approve == "passkey":
            from tests.test_passkeys import ORIGIN

            monkeypatch.setattr(settings, "passkey_origin", ORIGIN)
            payload["confirmation"] = "passkey"

    started, release = threading.Event(), threading.Event()
    calls = []
    original = signing._isolated_plan

    def counted(*args):
        calls.append(1)
        started.set()
        assert release.wait(15)
        return original(*args)

    monkeypatch.setattr(signing, "_isolated_plan", counted)
    opening = asyncio.create_task(client.post(inbox, headers=owner, json=payload))
    try:
        assert await asyncio.to_thread(started.wait, 10)
        concurrent = await asyncio.wait_for(client.post(inbox, headers=owner, json=payload), 5)
        assert concurrent.status_code == 409 and concurrent.json()["detail"]["code"] == "planning"
        assert (await client.get(inbox, headers=owner)).json() == []
    finally:
        release.set()
        opened = await opening
    assert len(calls) == 1
    assert opened.status_code == 200, opened.text
    review = opened.json()
    assert review["draft_digest"] == completed["draft_digest"]
    assert review["snapshot"] == draft.heads[f"ingest-{upstream.hex}"].snapshot_digest
    assert (await client.post(inbox, headers=owner, json=payload)).json() == review
    assert (await client.get(inbox, headers=owner)).json() == [review]
    detail = f"{inbox}/{review['code']}"
    other = await onboard(client, auth, "bob")
    assert (await client.get(detail, headers=other)).status_code == 404
    assert (await client.post(detail + "/reject", headers=other)).status_code == 404
    assert (await client.get(detail + "/plan", headers=owner)).json()["summary"]["theirs"] == review["snapshot"]
    if not approve:
        from datetime import timedelta

        from empireo_api.brains import retention
        from empireo_api.db.base import utcnow
        from empireo_api.db.models import DraftRetention, PublicationFence

        async with session_factory() as session:
            assert await retention.collect(session, registry) == 0
            expiry = await session.scalar(select(DraftRetention))
            assert expiry.expires_at > utcnow() + timedelta(days=6)
            expiry.expires_at = expiry.next_attempt = utcnow() - timedelta(minutes=1)
            await session.commit()
            assert await retention.collect(session, registry) == 0
        assert (await client.get(status, headers=owner)).status_code == 410
        assert f"ingest-{upstream.hex}" in await tags(drafts)
        assert (await client.post(detail + "/reject", headers=owner)).json()["status"] == "rejected"
        assert (await client.post(detail + "/reject", headers=owner)).status_code == 409
        async with session_factory() as session:
            expiry = await session.scalar(select(DraftRetention))
            fence = PublicationFence(
                request_id=UUID(review["id"]), repository=source, tag="latest", draft_digest=review["draft_digest"]
            )
            session.add(fence)
            expiry.next_attempt = utcnow()
            await session.commit()
            assert await retention.collect(session, registry) == 0
            assert f"ingest-{upstream.hex}" in await tags(drafts)
            await session.delete(fence)
            expiry.next_attempt = utcnow()
            await session.commit()
            assert await retention.collect(session, registry) == 1
            assert await retention.collect(session, registry) == 0
        assert f"ingest-{upstream.hex}" not in await tags(drafts)
        assert await tags(source) == before
        return

    from empireo_api import jobs, promotion
    from empireo_api.db import PersonalAccessToken, SshKey
    from empireo_api.db.base import utcnow
    from empireo_api.tokens.service import mint as mint_device

    signer = signers[0]
    public = signer.public_key
    device = mint_device()
    cli = {"Authorization": "Bearer " + device.plain}
    async with session_factory() as session:
        uid = await session.scalar(select(RuntimeJob.user_id))
        session.add(
            SshKey(
                user_id=uid,
                fingerprint=public.fingerprint,
                public_key=public.authorized_key,
                key_type="ssh-ed25519",
                verified_at=utcnow(),
            )
        )
        session.add(
            PersonalAccessToken(
                user_id=uid,
                name="cli",
                client="cli",
                prefix=device.prefix,
                token_hash=device.token_hash,
                scopes=["api:write", "registry:write"],
            )
        )
        await session.commit()
    binding = {k: review[k] for k in signing.Binding.model_fields if k != "fingerprint"}
    binding["fingerprint"] = public.fingerprint
    challenge = detail + "/challenge"
    assert (await client.post(challenge, headers=cli, json={**binding, "tag": "other"})).status_code == 409
    issued = await client.post(challenge, headers=cli, json=binding)
    assert issued.is_success, issued.text
    local, _ = await asyncio.to_thread(
        promotion.load_verified,
        tmp_path / "signer",
        hosted_access(drafts, registry),
        f"ingest-{upstream.hex}",
        review["draft_digest"],
    )
    from boltzmann.authenticity import sshsig

    record = local.sign(signer)
    signature = record.model_dump(mode="json")

    def proof(nonce):
        msg = json.dumps(
            {"binding": binding, "nonce": nonce, "record_digest": str(record.digest)},
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        return sshsig.sign(msg, signer, namespace="empireo-approval-v1").armored()

    submit = detail + "/signatures"
    signed = {"signature": signature, "nonce": issued.json()["nonce"]}
    signed["proof"] = proof(signed["nonce"])
    signed["nonce"] = (await client.post(challenge, headers=cli, json=binding)).json()["nonce"]
    assert (await client.post(submit, headers=cli, json=signed)).status_code == 422
    signed["proof"] = proof(signed["nonce"])
    assert (await client.post(submit, headers=cli, json={**signed, "nonce": "A" * 43})).status_code == 422
    assert await tags(source) == before

    if approve == "passkey":
        import secrets

        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from empireo_api.db.models import SigningCredential
        from fido2.cose import EdDSA
        from fido2.utils import websafe_encode
        from fido2.webauthn import AttestedCredentialData

        from tests.test_passkeys import BASE, reply

        assert (await client.post(submit, headers=cli, json=signed)).status_code == 422
        assert await tags(source) == before
        private = Ed25519PrivateKey.generate()
        cred = secrets.token_bytes(32)
        salt = secrets.token_urlsafe(32)
        material = AttestedCredentialData.create(bytes(16), cred, EdDSA.from_cryptography_key(private.public_key()))
        async with session_factory() as session:
            key_id = await session.scalar(select(SshKey.id).where(SshKey.fingerprint == public.fingerprint))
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
        started_ticket = await client.post(
            BASE + "/start",
            headers=cli,
            json={
                "purpose": "approve",
                "binding": binding,
                "nonce": signed["nonce"],
                "fingerprint": public.fingerprint,
                "credentials": {websafe_encode(cred): salt},
                "scopes": signature["scopes"],
                "required_scopes": signature["scopes"],
            },
        )
        assert started_ticket.is_success, started_ticket.text
        signed["ticket"] = started_ticket.json()["ticket"]
        browser = {**owner, "origin": ORIGIN}
        path = BASE + "/" + signed["ticket"]
        options = (await client.post(path + "/options", headers=browser)).json()
        verified = await client.post(path + "/verify", headers=browser, json=reply(private, cred, options))
        assert verified.is_success, verified.text

    async def interrupted(*args, **kwargs):
        raise TimeoutError

    with monkeypatch.context() as patch:
        patch.setattr(signing, "finish" if approve == "before" else "index_brain", interrupted)
        if approve == "expired":
            from datetime import timedelta

            publish_real = promotion.publish

            def delayed(*args):
                patch.setattr(signing, "utcnow", lambda: utcnow() + timedelta(days=2))
                return publish_real(*args)

            patch.setattr(promotion, "publish", delayed)
        if approve == "commit":
            from datetime import timedelta

            from empireo_api.db.models import PublicationFence
            from sqlalchemy.ext.asyncio import AsyncSession

            commit = AsyncSession.commit

            async def delay_commit(session):
                dispatch = any(isinstance(row, PublicationFence) for row in session.new)
                await commit(session)
                if dispatch:
                    patch.setattr(signing, "utcnow", lambda: utcnow() + timedelta(days=2))

            patch.setattr(AsyncSession, "commit", delay_commit)
        if approve == "timeout":

            def lost_response(*args):
                authorize = args[-1]
                authorize(hosted_access(drafts, registry), hosted_access(source, registry))
                raise TimeoutError

            patch.setattr(promotion, "publish", lost_response)
        accepted = await client.post(submit, headers=cli, json=signed)
        assert accepted.is_success, accepted.text
        if approve == "commit":
            assert accepted.json()["status"] == "failed"
            async with session_factory() as session:
                assert await session.get(PublicationFence, source) is None
            assert (await tags(source))["latest"] == before["latest"]
            return
        assert accepted.json()["status"] == "publishing"
    if approve in ("after", "passkey"):
        assert (await tags(source))["latest"] == (await tags(drafts))[f"ingest-{upstream.hex}"]
    monkeypatch.setattr(jobs, "SessionLocal", session_factory)
    monkeypatch.setattr(jobs, "signing_key", lambda: registry)
    with monkeypatch.context() as patch:
        patch.setattr(signing, "can_write", lambda *_: False)
        await jobs.job_resume_publications({})
        await jobs.job_resume_publications({})
    if approve == "timeout":
        assert (await client.get(detail, headers=owner)).json()["status"] == "publishing"
        assert await tags(source) == before
        from empireo_api.db.models import PublicationFence

        async with session_factory() as session:
            await session.delete(await session.scalar(select(RuntimeJob)))
            await session.commit()
        await jobs.job_resume_publications({})
        async with session_factory() as session:
            assert await session.get(PublicationFence, source) is not None
        return
    expected = "approved" if approve in ("after", "passkey") else "failed"
    assert (await client.get(detail, headers=owner)).json()["status"] == expected
    async with session_factory() as session:
        events = (await session.scalars(select(UsageEvent).where(UsageEvent.name == "draft.promotions"))).all()
        assert len(events) == int(expected == "approved")
        assert all(event.details["billable"] is False and event.sent_at is None for event in events)
    if approve == "before":
        assert await tags(source) == before
    if approve == "expired":
        assert (await tags(source))["latest"] == before["latest"]
    assert (await client.post(submit, headers=cli, json=signed)).status_code == 409
