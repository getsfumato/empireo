from __future__ import annotations

import base64
import hashlib
import shutil
import struct
import subprocess
from pathlib import Path

import pytest
from empireo_api.db import Signature, SshKey, User
from empireo_api.ssh_keys.fingerprint import parse_public_key
from sqlalchemy import select, update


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
    # listing a public key claims nothing, so another account may list it too
    other = auth(unique_sub + "x")
    assert (
        await client.post("/api/me/ssh-keys", json={"public_key": ed25519_line()}, headers=other)
    ).status_code == 201
    assert [k["id"] for k in (await client.get("/api/me/ssh-keys", headers=h)).json()] == [key["id"]]
    assert (await client.delete(f"/api/me/ssh-keys/{key['id']}", headers=h)).status_code == 204
    assert (await client.get("/api/me/ssh-keys", headers=h)).json() == []


async def signed_in_with_github(client, session_factory, headers, login: str) -> None:
    me = (await client.get("/api/me", headers=headers)).json()
    async with session_factory() as session:
        await session.execute(update(User).where(User.id == me["id"]).values(github_login=login))
        await session.commit()


async def test_import_from_github(client, app, auth, unique_sub, session_factory):
    app.state.github_keys["someone"] = ed25519_line(b"\x02" * 32, "") + "\n" + ed25519_line(b"\x03" * 32, "") + "\n"
    app.state.github_keys["torvalds"] = ed25519_line(b"\x04" * 32, "") + "\n"
    h = auth(unique_sub)
    await signed_in_with_github(client, session_factory, h, "someone")
    # whatever login the request names, only the caller's own is read
    r = await client.post("/api/me/ssh-keys/import-github", json={"login": "torvalds"}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["login"] == "someone" and len(r.json()["added"]) == 2 and r.json()["skipped"] == 0
    assert all(k["source"] == "github" and k["title"] == "github:someone" for k in r.json()["added"])
    assert all(k["verified_at"] is None for k in r.json()["added"])
    r = await client.post("/api/me/ssh-keys/import-github", headers=h)
    assert r.json()["added"] == [] and r.json()["skipped"] == 2


async def test_import_needs_a_login(client, auth, unique_sub):
    r = await client.post("/api/me/ssh-keys/import-github", json={"login": "someone"}, headers=auth(unique_sub))
    assert r.status_code == 422


# ------------------------------------------------------------------------------------------- proving a key is yours

needs_ssh_keygen = pytest.mark.skipif(shutil.which("ssh-keygen") is None, reason="needs ssh-keygen")


@pytest.fixture
def make_key(tmp_path):
    def make(name: str = "id", kind: str = "ed25519") -> tuple[Path, str]:
        path = tmp_path / name
        subprocess.run(["ssh-keygen", "-q", "-t", kind, "-N", "", "-C", "", "-f", str(path)], check=True)
        return path, path.with_suffix(".pub").read_text().strip()

    return make


def run_proof(command: str, path: Path) -> str:
    """What the person does: the printed command, with the path to their own key."""
    assert command.endswith("-f ~/.ssh/id_ed25519")
    shell = command.replace("~/.ssh/id_ed25519", str(path))
    return subprocess.run(["sh", "-c", shell], check=True, capture_output=True, text=True).stdout


async def someone(client, auth, handle: str) -> dict[str, str]:
    headers = auth(f"user_{handle}")
    assert (await client.post("/api/me/onboarding", json={"handle": handle}, headers=headers)).status_code == 200
    return headers


async def listed(client, headers, line: str) -> dict:
    r = await client.post("/api/me/ssh-keys", json={"public_key": line}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


async def prove(client, headers, key: dict, signature: str):
    return await client.post(f"/api/me/ssh-keys/{key['id']}/verify", json={"signature": signature}, headers=headers)


@needs_ssh_keygen
async def test_the_printed_command_proves_the_key(client, auth, make_key):
    alice = await someone(client, auth, "alice")
    path, line = make_key()
    key = await listed(client, alice, line)
    assert key["verified_at"] is None and "@alice" in key["proof_command"]
    r = await prove(client, alice, key, run_proof(key["proof_command"], path))
    assert r.status_code == 200, r.text
    assert r.json()["verified_at"] is not None and r.json()["proof_command"] is None
    # proving again changes nothing
    assert (await prove(client, alice, key, "anything at all")).json()["verified_at"] == r.json()["verified_at"]


@needs_ssh_keygen
async def test_listing_somebody_elses_key_does_not_stop_them(client, auth, make_key):
    mallory, alice = await someone(client, auth, "mallory"), await someone(client, auth, "alice")
    path, line = make_key()
    hers = await listed(client, mallory, line)
    own = await listed(client, alice, line)
    signature = run_proof(own["proof_command"], path)
    # alice's signature names alice: it is worth nothing to mallory
    assert (await prove(client, mallory, hers, signature)).json()["detail"]["code"] == "proof_invalid"
    assert (await prove(client, alice, own, signature)).status_code == 200
    # the key speaks for one account, even if its holder signs for another
    again = await prove(client, mallory, hers, run_proof(hers["proof_command"], path))
    assert again.status_code == 409 and again.json()["detail"]["code"] == "key_claimed"
    # nobody proves a key on somebody else's behalf
    assert (await prove(client, mallory, own, signature)).status_code == 404


@needs_ssh_keygen
async def test_what_does_not_prove_a_key(client, auth, make_key):
    alice = await someone(client, auth, "alice")
    path, line = make_key("one")
    other, _ = make_key("two")
    key = await listed(client, alice, line)
    command = key["proof_command"]
    refused = {
        "proof_other_key": run_proof(command, other),
        "proof_invalid": run_proof(command.replace("key@empireo.studio", "git"), path),
    }
    for code, signature in refused.items():
        r = await prove(client, alice, key, signature)
        assert r.status_code == 422 and r.json()["detail"]["code"] == code
    changed = run_proof(command.replace("@alice", "@alicia"), path)
    for signature in (changed, "not a signature", "-----BEGIN SSH SIGNATURE-----\nAAAA\n-----END SSH SIGNATURE-----"):
        assert (await prove(client, alice, key, signature)).json()["detail"]["code"] == "proof_invalid"
    # a signature stops counting with the row it was made for
    signature = run_proof(command, path)
    assert (await client.delete(f"/api/me/ssh-keys/{key['id']}", headers=alice)).status_code == 204
    key = await listed(client, alice, line)
    assert (await prove(client, alice, key, signature)).json()["detail"]["code"] == "proof_invalid"


@needs_ssh_keygen
async def test_a_type_empireo_cannot_check_is_never_proved(client, auth, make_key):
    alice = await someone(client, auth, "alice")
    _, line = make_key(kind="ecdsa")
    key = await listed(client, alice, line)
    assert key["proof_command"] is None
    r = await prove(client, alice, key, "whatever it says")
    assert r.status_code == 422 and r.json()["detail"]["code"] == "proof_unsupported"


@needs_ssh_keygen
async def test_proving_and_removing_change_who_signed(client, auth, make_key, session_factory):
    alice = await someone(client, auth, "alice")
    path, line = make_key()
    key = await listed(client, alice, line)
    await client.post("/api/projects", json={"slug": "p"}, headers=alice)
    brain = (await client.post("/api/projects/alice/p/brains", json={"slug": "b"}, headers=alice)).json()
    async with session_factory() as session:
        session.add(
            Signature(
                brain_id=brain["id"],
                referrer_digest="sha256:r",
                snapshot_digest="sha256:s",
                key_fingerprint=key["fingerprint"],
                record_digest="sha256:d",
                outcome="valid",
            )
        )
        await session.commit()

    async def signer():
        async with session_factory() as session:
            return await session.scalar(select(Signature.user_id))

    assert await signer() is None
    assert (await prove(client, alice, key, run_proof(key["proof_command"], path))).status_code == 200
    async with session_factory() as session:
        assert await signer() == await session.scalar(select(SshKey.user_id))
    assert (await client.delete(f"/api/me/ssh-keys/{key['id']}", headers=alice)).status_code == 204
    assert await signer() is None


async def test_closing_an_account_during_an_index_does_not_deadlock(client, auth, session_factory):
    """The index holds the key and then needs its owner's row; the closing has to wait at the key, not past it."""
    import asyncio

    from empireo_api.users.service import close_account

    alice = await someone(client, auth, "alice")
    key = await listed(client, alice, ed25519_line())
    async with session_factory() as index, session_factory() as closing:
        user_id = await index.scalar(select(SshKey.user_id).where(SshKey.id == key["id"]).with_for_update(read=True))
        task = asyncio.create_task(close_account(closing, await closing.get(User, user_id)))
        await asyncio.sleep(0.3)
        assert not task.done()
        # what writing the owner on a signature takes
        await index.execute(select(User.id).where(User.id == user_id).with_for_update(read=True, key_share=True))
        await index.commit()
        await asyncio.wait_for(task, 10)
        assert await index.scalar(select(User.id).where(User.id == user_id)) is None


@needs_ssh_keygen
async def test_a_removal_during_an_index_leaves_no_name(client, auth, make_key, session_factory):
    """The index holds the keys it read until it commits, so a removal waits for it and then clears what it wrote."""
    import asyncio

    from empireo_api.db import Brain

    alice = await someone(client, auth, "alice")
    path, line = make_key()
    key = await listed(client, alice, line)
    assert (await prove(client, alice, key, run_proof(key["proof_command"], path))).status_code == 200
    await client.post("/api/projects", json={"slug": "p"}, headers=alice)
    brain_id = (await client.post("/api/projects/alice/p/brains", json={"slug": "b"}, headers=alice)).json()["id"]
    from empireo_api.brains.indexer import apply_index

    from tests.test_index import result

    res = result()
    for s in res.heads["latest"].signatures:
        s.fingerprint = key["fingerprint"]
    async with session_factory() as session:
        brain = await session.get(Brain, brain_id)
        reached, go = asyncio.Event(), asyncio.Event()
        commit = session.commit

        async def late_commit():
            reached.set()
            await go.wait()
            await commit()

        session.commit = late_commit
        indexing = asyncio.create_task(apply_index(session, brain, res))
        await asyncio.wait_for(reached.wait(), 10)
        removing = asyncio.create_task(client.delete(f"/api/me/ssh-keys/{key['id']}", headers=alice))
        await asyncio.sleep(0.3)
        assert not removing.done()
        go.set()
        await indexing
        assert (await removing).status_code == 204
    async with session_factory() as session:
        rows = (await session.execute(select(Signature.outcome, Signature.user_id))).all()
        assert rows and all(user_id is None for _, user_id in rows)


async def test_the_same_key_added_twice_at_once(client, auth, unique_sub):
    import asyncio

    h = auth(unique_sub)
    assert (await client.get("/api/me", headers=h)).status_code == 200
    sent = [client.post("/api/me/ssh-keys", json={"public_key": ed25519_line()}, headers=h) for _ in range(4)]
    assert sorted(r.status_code for r in await asyncio.gather(*sent)) == [201, 409, 409, 409]
