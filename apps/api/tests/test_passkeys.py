"""Simulated WebAuthn authenticator, real verification and two independent Ed25519 keys."""

import hashlib
import secrets
from uuid import UUID

from boltzmann.authenticity import SshPublicKey, rfc4253_signature, sshsig
from boltzmann.authenticity.record import SignatureRecord
from boltzmann.identity.digest import OciDigest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from empireo_api.db import PersonalAccessToken, User
from empireo_api.db.models import PasskeyConfirmation
from empireo_api.settings import settings
from empireo_api.tokens.service import mint
from fido2.cose import EdDSA
from fido2.utils import websafe_encode
from fido2.webauthn import AttestationObject, AttestedCredentialData, AuthenticatorData, CollectedClientData
from sqlalchemy import select

from tests.test_projects import onboard

ORIGIN = "https://example.test"
BASE = "/api/cli/passkeys"
FLAGS = AuthenticatorData.FLAG


class Key:
    def __init__(self):
        self.private = Ed25519PrivateKey.generate()
        self.public_key = SshPublicKey.parse(
            self.private.public_key().public_bytes(Encoding.OpenSSH, PublicFormat.OpenSSH).decode()
        )

    def sign_blob(self, data):
        return rfc4253_signature("ssh-ed25519", self.private.sign(data))


def reply(private, credential, options, *, origin=ORIGIN, uv=True, rp="example.test", count=1):
    registering = options["mode"] == "create"
    typ = "webauthn.create" if registering else "webauthn.get"
    data = CollectedClientData.create(typ, options["options"]["challenge"], origin)
    rp_hash = hashlib.sha256(rp.encode()).digest()
    flags = FLAGS.UP | (FLAGS.UV if uv else 0)
    response = {"clientDataJSON": websafe_encode(data)}
    if registering:
        material = AttestedCredentialData.create(
            bytes(16), credential, EdDSA.from_cryptography_key(private.public_key())
        )
        auth = AuthenticatorData.create(rp_hash, flags | FLAGS.AT, 0, material)
        response["attestationObject"] = websafe_encode(AttestationObject.create("none", auth, {}))
    else:
        auth = AuthenticatorData.create(rp_hash, flags, count)
        response["authenticatorData"] = websafe_encode(auth)
        response["signature"] = websafe_encode(private.sign(auth + data.hash))
    return {"rawId": websafe_encode(credential), "type": "public-key", "response": response}


async def test_device_signing_is_bound_to_owner_credential_and_portable_record(
    client, auth, session_factory, monkeypatch
):
    monkeypatch.setattr(settings, "passkey_origin", ORIGIN)
    owner = {**await onboard(client, auth, "alice"), "origin": ORIGIN}
    other = {**await onboard(client, auth, "bob"), "origin": ORIGIN}
    device = mint()
    cli = {"Authorization": "Bearer " + device.plain}
    async with session_factory() as session:
        uid = await session.scalar(select(User.id).where(User.handle == "alice"))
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
    key = Key()
    authenticator = Ed25519PrivateKey.generate()
    credential = secrets.token_bytes(32)
    salt = secrets.token_urlsafe(32)
    enroll = {"purpose": "enroll", "public_key": key.public_key.authorized_key, "salt": salt}

    async def begin(payload):
        response = await client.post(BASE + "/start", json=payload, headers=cli)
        assert response.is_success, response.text
        return response.json()["ticket"]

    def receipt(ticket, digest):
        return {
            "proof": sshsig.sign(f"{ticket}/{digest}".encode(), key, namespace="empireo-passkey-v1").armored(),
            "record_digest": digest,
        }

    ticket = await begin(enroll)
    path = f"{BASE}/{ticket}"
    assert (await client.post(path + "/options", headers=other)).status_code == 404
    assert (
        await client.post(path + "/options", headers={**owner, "origin": "https://other.example.test"})
    ).status_code == 422
    options = (await client.post(path + "/options", headers=owner)).json()
    assert options["mode"] == "create"
    handle = options["options"]["user"]["id"]
    registration = reply(authenticator, credential, options)
    next_step = await client.post(path + "/verify", json=registration, headers=owner)
    assert next_step.is_success, next_step.text
    options = next_step.json()
    assert options["salts"] == {websafe_encode(credential): salt}
    from empireo_api.brains.indexer import apply_index
    from empireo_api.db import Brain

    from tests.test_index import result

    await client.post("/api/projects", json={"slug": "sample"}, headers=owner)
    await client.post("/api/projects/alice/sample/brains", json={"slug": "demo", "visibility": "public"}, headers=owner)
    indexed = result()
    head = indexed.heads["latest"]
    head.signatures[0].fingerprint = head.trust_root_keys[0].fingerprint = key.public_key.fingerprint
    async with session_factory() as session:
        await apply_index(session, await session.scalar(select(Brain).where(Brain.slug == "demo")), indexed)
    binding = receipt(ticket, "enroll")
    assert (await client.post(path + "/bind", headers=cli, json=binding)).status_code == 422
    for changes in ({"uv": False}, {"origin": "https://wrong.example.test"}, {"rp": "wrong.example.test"}):
        invalid = reply(authenticator, credential, options, **changes)
        assert (await client.post(path + "/verify", json=invalid, headers=owner)).status_code == 422
    assertion = reply(authenticator, credential, options)
    assert (await client.post(path + "/verify", json=assertion, headers=owner)).is_success
    assert (await client.post(path + "/verify", json=assertion, headers=owner)).status_code == 422
    assert (await client.post(path + "/result", headers=cli)).json()["verified"]
    for _ in range(2):
        assert (await client.post(path + "/bind", headers=cli, json=binding)).is_success
    brain = (await client.get("/api/b/alice/sample/demo", headers=owner)).json()
    assert brain["trust_root"][0]["handle"] == brain["signatures"][0]["handle"] == "alice"
    assert not brain["signatures"][0]["passkey_confirmed"]
    snapshot = head.snapshot_digest
    record = SignatureRecord(
        snapshot=snapshot, key=key.public_key.fingerprint, scopes=(), signature=sshsig.sign(b"snapshot", key).armored()
    )
    ticket = await begin(
        {
            "purpose": "sign",
            "snapshot": str(snapshot),
            "fingerprint": record.key,
            "credentials": options["salts"],
            "scopes": [],
            "required_scopes": [],
        }
    )
    path = f"{BASE}/{ticket}"
    options = (await client.post(path + "/options", headers=owner)).json()
    assert (await client.post(path + "/verify", headers=owner, json=assertion)).status_code == 422
    fresh = reply(authenticator, credential, options, count=2)
    assert (await client.post(path + "/verify", headers=owner, json=fresh)).is_success
    signed = {**receipt(ticket, str(record.digest)), "signature": record.model_dump(mode="json")}
    altered = {**signed, "signature": {**signed["signature"], "snapshot": str(OciDigest.of(b"other"))}}
    assert (await client.post(path + "/confirm", headers=cli, json=altered)).status_code == 422
    for _ in range(2):
        assert (await client.post(path + "/confirm", headers=cli, json=signed)).is_success
    async with session_factory() as session:
        row = await session.get(PasskeyConfirmation, UUID(ticket))
        assert row.record_digest == str(record.digest)
        assert row.user_id == uid and row.snapshot == str(snapshot)

    # Two valid records for the same key and snapshot. Only the exact record
    # covered by the ceremony carries the separate account-side indicator.
    head.signatures[0].record_digest = str(record.digest)
    head.signatures[0].scopes = []
    head.signatures[1].snapshot_digest = str(snapshot)
    head.signatures[1].fingerprint = record.key
    head.signatures[1].outcome = "valid"
    async with session_factory() as session:
        await apply_index(session, await session.scalar(select(Brain).where(Brain.slug == "demo")), indexed)
    brain = (await client.get("/api/b/alice/sample/demo", headers=owner)).json()
    assert [sig["passkey_confirmed"] for sig in brain["signatures"]] == [True, False]

    second = await begin(enroll)
    path = f"{BASE}/{second}"
    another = Ed25519PrivateKey.generate()
    backup = secrets.token_bytes(32)
    creation = (await client.post(path + "/options", headers=owner)).json()
    second_handle = creation["options"]["user"]["id"]
    assert second_handle != handle
    registered = await client.post(path + "/verify", headers=owner, json=reply(another, backup, creation))
    response = reply(another, backup, registered.json())
    response["response"]["userHandle"] = handle
    assert (await client.post(path + "/verify", headers=owner, json=response)).status_code == 422
    response["response"]["userHandle"] = second_handle
    assert (await client.post(path + "/verify", headers=owner, json=response)).is_success
    from datetime import timedelta

    from empireo_api import jobs
    from empireo_api.db.base import utcnow
    from empireo_api.db.models import PasskeyTicket, SigningCredential

    async with session_factory() as session:
        pending = await session.get(PasskeyTicket, UUID(second))
        pending.expires_at = utcnow() - timedelta(minutes=5)
        pending.verified_at = utcnow() - timedelta(minutes=6)
        await session.commit()
    assert (await client.post(path + "/bind", headers=cli, json=receipt(second, "enroll"))).is_success
    with monkeypatch.context() as patch:
        patch.setattr(jobs, "SessionLocal", session_factory)
        patch.setattr(jobs, "utcnow", lambda: utcnow() + timedelta(days=2))
        await jobs.job_expire_sources({})
    async with session_factory() as session:
        assert await session.get(PasskeyTicket, UUID(second)) is None
        assert await session.get(PasskeyTicket, UUID(ticket)) is None
    confirm_path = f"{BASE}/{ticket}/confirm"
    assert (await client.post(confirm_path, headers=cli, json=signed)).is_success
    assert (await client.post(confirm_path, headers=cli, json={**signed, "proof": binding["proof"]})).status_code == 422
    wrong_digest = str(SignatureRecord.model_validate(altered["signature"]).digest)
    assert (
        await client.post(confirm_path, headers=cli, json={**altered, **receipt(ticket, wrong_digest)})
    ).status_code == 422
    assert (await client.post(path + "/bind", headers=cli, json=receipt(second, "enroll"))).is_success
    assert (await client.post(path + "/bind", headers=cli, json=binding)).status_code == 422
    keys = (await client.get("/api/me/ssh-keys", headers=owner)).json()
    assert keys[0]["passkey_bound"]
    delete_path = "/api/me/ssh-keys/" + keys[0]["id"]
    assert (await client.delete(delete_path, headers=owner)).status_code == 409
    async with session_factory() as session:
        original = await session.get(SigningCredential, websafe_encode(credential))
        for _ in range(30):
            session.add(
                SigningCredential(
                    credential=secrets.token_urlsafe(32),
                    origin=ORIGIN,
                    key_id=original.key_id,
                    salt=salt,
                    material=original.material,
                    counter=0,
                )
            )
        await session.commit()
    assert (await client.post(BASE + "/start", headers=cli, json=enroll)).status_code == 409
    for private, cred, identity in [(authenticator, credential, handle), (another, backup, second_handle)]:
        recovery = await begin(
            {"purpose": "recover", "fingerprint": record.key, "credentials": {websafe_encode(cred): salt}}
        )
        path = f"{BASE}/{recovery}"
        choices = (await client.post(path + "/options", headers=owner)).json()
        response = reply(private, cred, choices, count=3)
        response["response"]["userHandle"] = identity
        assert (await client.post(path + "/verify", headers=owner, json=response)).is_success
    assert (await client.delete(delete_path, headers=owner, params={"destroy_passkeys": record.key})).status_code == 204
