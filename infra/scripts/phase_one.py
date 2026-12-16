"""Synthetic private publication check, invoked by phase-one.sh only."""

import hashlib
import io
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
import wave
from importlib.metadata import distribution, version
from pathlib import Path

import requests
from vitruvio.ingest.evidence import Evidence
from vitruvio.kernel import resolve
from vitruvio.runtime import BrainService

seed = """
import asyncio, json, uuid
from empireo_api.db import SessionLocal, User, PersonalAccessToken
from empireo_api.tokens.service import mint


async def main():
    async with SessionLocal() as s:
        result = []
        for _ in range(2):
            h = "demo" + uuid.uuid4().hex[:8]
            u = User(clerk_user_id=h, handle=h)
            s.add(u)
            await s.flush()
            t = mint()
            s.add(
                PersonalAccessToken(
                    user_id=u.id,
                    client="cli",
                    name="fixture",
                    token_hash=t.token_hash,
                    prefix=t.prefix,
                    scopes=["registry:read", "registry:write", "api:write"],
                )
            )
            result.append((h, t.plain))
        await s.commit()
        print(json.dumps(result))


asyncio.run(main())
"""
if not __debug__:
    raise SystemExit("Enable assertions for acceptance checks")
print("Client runtime", version("vitruvio-runtime"), version("pyboltzmann"), flush=True)
project_id = sys.argv[1]
if not re.fullmatch(r"empireo-phase-[a-f0-9]{16}", project_id):
    raise SystemExit("disposable stack required")
key = subprocess.check_output(
    [
        "docker",
        "ps",
        "-q",
        "--filter",
        f"label=com.docker.compose.project={project_id}",
        "--filter",
        "label=com.docker.compose.service=api",
    ],
    text=True,
).strip()
if not re.fullmatch(r"[0-9a-f]{12}", key):
    raise SystemExit("missing disposable API")
a, b = json.loads(subprocess.check_output(["docker", "exec", "-i", key, "python", "-"], input=seed, text=True))


def call(user, method, url, data=None, expected=(200, 201, 202, 204), extra=None):
    r = requests.request(
        method,
        "http://127.0.0.1:18002/api/" + url,
        json=data,
        headers={"Authorization": "Bearer " + user[1], **(extra or {})},
        timeout=45,
    )
    print(method, r.status_code, flush=True)
    if r.status_code not in expected:
        raise RuntimeError((method, r.status_code))
    return r


owner = a[0]
project = "projects/" + owner + "/test"
brain = "b/" + owner + "/test/book"
call(a, "POST", "projects", {"slug": "test"})
call(a, "POST", project + "/brains", {"slug": "book", "visibility": "private"})

with tempfile.TemporaryDirectory() as tmp:
    cfg = resolve(
        brain=Path(tmp) / "brain", actor_id="test@example.org", assisted_by=[], require_layout=False, declaring=True
    )
    s = BrainService(cfg)
    (identity,) = s.auth_keys()["keys"]
    if identity["public_key"].split()[:2] != Path(sys.argv[2]).read_text().split()[:2]:
        raise SystemExit("expected the disposable signer")
    fingerprint = identity["fingerprint"]
    s.init(governed=True, sign_with=[fingerprint])
    # An annotated synthetic tone exercises the reader independently of model availability.
    stream = io.BytesIO()
    with wave.open(stream, "wb") as audio:
        audio.setparams((1, 1, 8000, 0, "NONE", ""))
        audio.writeframes(bytes(int(128 + 60 * math.sin(i * math.pi / 10)) for i in range(8000)))
    data = stream.getvalue()
    source = s.register(
        Evidence.from_bytes(data, media_type="audio/wav", origin="synthetic://tone", normalize_with="none")
    )["block_id"]
    if os.environ["PHASE_RELEASED_CLIENT"] == "1":
        for package in ("vitruvio-runtime", "pyboltzmann"):
            origin = json.loads(distribution(package).read_text("direct_url.json") or "{}")
            if origin.get("dir_info", {}).get("editable"):
                raise SystemExit(f"editable {package} is not a released client")
        task = s.define_task(source, allowed=["episodic"])
        candidate = {
            "memory_type": "episodic",
            "evidence": [source],
            "locator": "t=0.000,1.000",
            "payload": {"summary": "diapasón", "occurred_at": "2026-01-01T12:00:00Z"},
        }
        report = s.commit_candidates(
            {
                "task_id": task["task_id"],
                "producer": {"kind": "pipeline", "id": "empireo.fixture", "version": "1"},
                "candidates": [candidate],
            },
            task,
        )
        assert len(report["committed"]) == 1
    else:
        from vitruvio.runtime.media import commit_rendition

        header = {"duration": 1, "source_blob": "sha256:" + hashlib.sha256(data).hexdigest()}
        words = {"words": [{"start": 0, "end": 1, "text": "diapasón"}]}
        records = io.BytesIO((json.dumps(header) + "\n" + json.dumps(words)).encode())
        commit_rendition(s, source, records, occurred_at="2026-01-01T12:00:00Z")
    s.index_build()
    ref = f"127.0.0.1:15552/{owner}/test-book"
    signed = s.auth_sign(fingerprint)
    assert s.auth_status()["state"] == "authorized"
    print("signed", flush=True)
    result = s.push(ref, tag="latest", insecure=True, username=owner, token=a[1])
    print("push ok", flush=True)
    for _ in range(25):
        r = call(a, "GET", brain + "/install", expected=(200, 404, 409))
        if r.status_code == 200:
            break
        time.sleep(1)
    call(a, "POST", brain + "/install")
    for _ in range(30):
        info = call(a, "GET", brain + "/install").json()
        if info["state"] in ("ready", "failed"):
            break
        time.sleep(1)
    print(info["state"], info.get("integrity"), flush=True)
    assert info["state"] == "ready" and info["integrity"]
    assert info["snapshot_digest"] == signed["snapshot"]
    assert info["authenticity"]["state"] == "authorized"
    assert "test@example.org" in info["attribution"]["verified"]
    print("authorized", flush=True)
    search = {"text": "diapasón", "include": ["media"]}
    hits = call(a, "POST", brain + "/search", search).json()["matches"]
    assert hits[0]["media"][0]["fragment"] == "#t=0,1"
    print("fragment", hits[0]["media"][0]["fragment"])
    digest = hits[0]["media"][0]["blob"]
    path = brain + "/content/" + digest
    call(b, "GET", path, expected=(404, 403))
    call(b, "POST", brain + "/search", search, (404, 403))
    call(a, "POST", project + "/members", {"handle": b[0], "role": "reader"})
    call(b, "POST", brain + "/search", search)
    r = call(b, "GET", path, expected=(206,), extra={"Range": "bytes=0-3"})
    assert r.content == data[:4]
    assert r.headers["Cache-Control"] == "private, no-store"
    call(b, "POST", project + "/brains", {"slug": "denied"}, (403,))
    call(a, "POST", project + "/members", {"handle": b[0], "role": "maintainer"})
    call(b, "POST", project + "/brains", {"slug": "allowed", "visibility": "private"})
    call(b, "POST", project + "/members", {"handle": a[0], "role": "reader"}, (403,))
    call(a, "DELETE", project + "/members/" + b[0])
    call(b, "GET", path, expected=(404, 403))
    call(b, "POST", brain + "/search", search, (404, 403))
    call(b, "DELETE", "cli/tokens/current")
    call(b, "GET", "projects", expected=(401,))
    call(a, "POST", brain + "/search", search)
    print("OK")
