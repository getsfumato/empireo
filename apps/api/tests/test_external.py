from __future__ import annotations

import pytest
from cryptography.fernet import Fernet
from empireo_api.brains import clients, indexer
from empireo_api.db import Brain, RegistryCredential
from empireo_api.registries.crypto import decrypt
from empireo_api.settings import settings
from sqlalchemy import select

from tests.test_index import result
from tests.test_projects import onboard


@pytest.fixture
def credential_key(monkeypatch):
    monkeypatch.setattr(settings, "credential_key", Fernet.generate_key().decode())


async def test_credentials_need_a_key(client, auth, monkeypatch):
    monkeypatch.setattr(settings, "credential_key", None)
    alice = await onboard(client, auth, "alice")
    r = await client.post(
        "/api/me/registry-credentials",
        json={"host": "docker.io", "username": "alex", "token": "dckr_pat_x"},
        headers=alice,
    )
    assert r.status_code == 503 and r.json()["detail"]["code"] == "credentials_unavailable"


async def test_credentials_lifecycle(client, auth, session_factory, credential_key):
    alice = await onboard(client, auth, "alice")
    bob = await onboard(client, auth, "bob")
    r = await client.post(
        "/api/me/registry-credentials",
        json={"host": "registry-1.docker.io", "username": "alex", "token": "dckr_pat_secret", "label": "hub"},
        headers=alice,
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["host"] == "docker.io" and "token" not in body and body["brains"] == 0
    assert (
        await client.post(
            "/api/me/registry-credentials", json={"host": "evil.example", "username": "a", "token": "t"}, headers=alice
        )
    ).status_code == 422
    async with session_factory() as session:
        row = (await session.execute(select(RegistryCredential))).scalar_one()
        assert row.token_ciphertext != b"dckr_pat_secret" and decrypt(row.token_ciphertext) == "dckr_pat_secret"
    assert [c["id"] for c in (await client.get("/api/me/registry-credentials", headers=alice)).json()] == [body["id"]]
    assert (await client.get("/api/me/registry-credentials", headers=bob)).json() == []
    assert (await client.delete(f"/api/me/registry-credentials/{body['id']}", headers=bob)).status_code == 404
    assert (await client.delete(f"/api/me/registry-credentials/{body['id']}", headers=alice)).status_code == 204


async def test_link_external_brain(client, auth, session_factory, credential_key, monkeypatch):
    alice = await onboard(client, auth, "alice")
    bob = await onboard(client, auth, "bob")
    await client.post("/api/projects", json={"slug": "facultad"}, headers=alice)
    cred = (
        await client.post(
            "/api/me/registry-credentials",
            json={"host": "docker.io", "username": "alex", "token": "dckr_pat_secret"},
            headers=alice,
        )
    ).json()
    bobs = (
        await client.post(
            "/api/me/registry-credentials", json={"host": "ghcr.io", "username": "bob", "token": "ghp_x"}, headers=bob
        )
    ).json()
    seen: list[tuple] = []

    def fake_external_access(repository, username=None, token=None, config=None):
        seen.append((repository, username, token))
        return clients.RegistryAccess(
            client=object(),
            repository=repository,
            display=repository,
            host=clients.host_of(repository),
            insecure=False,
            anonymous=not token,
        )

    def fake_fetch(access, tags):
        return result()

    monkeypatch.setattr(clients, "external_access", fake_external_access)
    monkeypatch.setattr(indexer, "fetch_index", fake_fetch)
    link = "/api/projects/alice/facultad/brains/link"
    assert (
        await client.post(link, json={"repository": "docker.io/alexfiorenza/facultad-simulacion"}, headers=bob)
    ).status_code == 403
    assert (await client.post(link, json={"repository": "evil.example/x/y"}, headers=alice)).status_code == 422
    assert (
        await client.post(link, json={"repository": f"{settings.registry_host}/alice/facultad-x"}, headers=alice)
    ).status_code == 422
    assert (await client.post(link, json={"repository": "docker.io/onlytwo"}, headers=alice)).status_code == 422
    # the reference and the tag end up in a pull command the web offers to copy: nothing a shell would act on
    assert (await client.post(link, json={"repository": "docker.io/a/b&calc"}, headers=alice)).status_code == 422
    assert (await client.post(link, json={"repository": "docker.io/a/b\nc"}, headers=alice)).status_code == 422
    assert (
        await client.post(link, json={"repository": "docker.io/a/b", "default_tag": "x;rm -rf ~"}, headers=alice)
    ).status_code == 422
    assert (
        await client.post(link, json={"repository": "docker.io/a/b", "credential_id": bobs["id"]}, headers=alice)
    ).status_code == 404
    assert (
        await client.post(
            link, json={"repository": "docker.io/a/b", "credential_id": cred["id"], "slug": "x"}, headers=alice
        )
    ).status_code == 201
    r = await client.post(
        link,
        json={
            "repository": "https://Docker.io/alexfiorenza/facultad-simulacion/",
            "visibility": "public",
            "credential_id": cred["id"],
        },
        headers=alice,
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert (
        body["slug"] == "facultad-simulacion"
        and body["provider"] == "external"
        and body["repository"] == "docker.io/alexfiorenza/facultad-simulacion"
    )
    assert body["head"]["authenticity"] == "authorized" and body["index_errors"] == {}
    assert seen[-1] == ("docker.io/alexfiorenza/facultad-simulacion", "alex", "dckr_pat_secret")
    assert (
        await client.post(link, json={"repository": "docker.io/alexfiorenza/facultad-simulacion"}, headers=alice)
    ).status_code == 409
    # the credential now reports its use; deleting it is refused until force=true, then the brain reads anonymously
    assert (await client.get("/api/me/registry-credentials", headers=alice)).json()[0]["brains"] == 2
    assert (await client.delete(f"/api/me/registry-credentials/{cred['id']}", headers=alice)).status_code == 409
    assert (
        await client.delete(f"/api/me/registry-credentials/{cred['id']}?force=true", headers=alice)
    ).status_code == 204
    r = await client.post("/api/b/alice/facultad/facultad-simulacion/sync", headers=alice)
    assert r.status_code == 200 and seen[-1] == ("docker.io/alexfiorenza/facultad-simulacion", None, None)
    assert (await client.get("/api/b/alice/facultad/facultad-simulacion")).json()["brain"]["credential_id"] is None


async def test_access_policy(session_factory, credential_key, monkeypatch):
    """A credential is offered only to its own host, and never to a host off the allow-list."""
    from empireo_api.db import Project, User

    calls = []
    monkeypatch.setattr(
        clients,
        "external_access",
        lambda repo, username=None, token=None, config=None: calls.append((repo, username, token)) or None,
    )
    async with session_factory() as session:
        user = User(clerk_user_id="user_policy", handle="policy")
        session.add(user)
        await session.flush()
        project = Project(owner_user_id=user.id, slug="p", name="p")
        session.add(project)
        await session.flush()
        from empireo_api.registries.crypto import encrypt

        cred = RegistryCredential(user_id=user.id, host="ghcr.io", username="u", token_ciphertext=encrypt("t"))
        session.add(cred)
        await session.flush()
        mismatched = Brain(
            project_id=project.id,
            slug="a",
            provider="external",
            repository="docker.io/x/a",
            external_credential_id=cred.id,
        )
        matched = Brain(
            project_id=project.id,
            slug="b",
            provider="external",
            repository="ghcr.io/x/b",
            external_credential_id=cred.id,
        )
        forbidden = Brain(project_id=project.id, slug="c", provider="external", repository="evil.example/x/c")
        session.add_all([mismatched, matched, forbidden])
        await session.commit()
        await clients.access_for(session, mismatched, None)
        await clients.access_for(session, matched, None)
        assert calls == [("docker.io/x/a", None, None), ("ghcr.io/x/b", "u", "t")]
        with pytest.raises(clients.RegistryRefused):
            await clients.access_for(session, forbidden, None)
