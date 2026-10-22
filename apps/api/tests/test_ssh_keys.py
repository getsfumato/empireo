from __future__ import annotations

import base64
import hashlib
import struct

import pytest
from empireo_api.ssh_keys.fingerprint import parse_public_key


def ed25519_line(seed: bytes = b"\x01" * 32, comment: str = "alex@laptop") -> str:
    blob = struct.pack(">I", 11) + b"ssh-ed25519" + struct.pack(">I", 32) + seed
    return f"ssh-ed25519 {base64.b64encode(blob).decode()} {comment}".strip()


def test_fingerprint_matches_ssh_keygen_format():
    line = ed25519_line()
    key = parse_public_key(line)
    blob = base64.b64decode(line.split()[1])
    expected = "SHA256:" + base64.b64encode(hashlib.sha256(blob).digest()).decode().rstrip("=")
    assert key.fingerprint == expected
    assert key.comment == "alex@laptop"
    assert key.line == line.rsplit(" ", 1)[0]


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "ssh-ed25519",
        "ssh-dss AAAA",
        "ssh-ed25519 not-base64!",
        "ssh-rsa " + base64.b64encode(b"\x00\x00\x00\x0bssh-ed25519").decode(),
    ],
)
def test_rejects_malformed(bad):
    with pytest.raises(ValueError):
        parse_public_key(bad)


async def test_add_list_delete(client, auth, unique_sub):
    h = auth(unique_sub)
    r = await client.post("/api/me/ssh-keys", json={"public_key": ed25519_line(), "title": "laptop"}, headers=h)
    assert r.status_code == 201, r.text
    key = r.json()
    assert key["fingerprint"].startswith("SHA256:") and key["title"] == "laptop" and key["source"] == "manual"
    assert (await client.post("/api/me/ssh-keys", json={"public_key": ed25519_line()}, headers=h)).status_code == 409
    other = auth(unique_sub + "x")
    assert (
        await client.post("/api/me/ssh-keys", json={"public_key": ed25519_line()}, headers=other)
    ).status_code == 409
    assert [k["id"] for k in (await client.get("/api/me/ssh-keys", headers=h)).json()] == [key["id"]]
    assert (await client.delete(f"/api/me/ssh-keys/{key['id']}", headers=h)).status_code == 204
    assert (await client.get("/api/me/ssh-keys", headers=h)).json() == []


async def test_import_from_github(client, app, auth, unique_sub):
    app.state.github_keys["someone"] = ed25519_line(b"\x02" * 32, "") + "\n" + ed25519_line(b"\x03" * 32, "") + "\n"
    h = auth(unique_sub)
    r = await client.post("/api/me/ssh-keys/import-github", json={"login": "someone"}, headers=h)
    assert r.status_code == 200, r.text
    assert len(r.json()["added"]) == 2 and r.json()["skipped"] == 0
    assert all(k["source"] == "github" and k["title"] == "github:someone" for k in r.json()["added"])
    r = await client.post("/api/me/ssh-keys/import-github", json={"login": "someone"}, headers=h)
    assert r.json()["added"] == [] and r.json()["skipped"] == 2


async def test_import_needs_a_login(client, auth, unique_sub):
    r = await client.post("/api/me/ssh-keys/import-github", json={}, headers=auth(unique_sub))
    assert r.status_code == 422
