"""One-use, account-bound WebAuthn ceremonies for CLI signing. PRF results stay on the device."""

import hashlib
import secrets
from datetime import timedelta
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import UUID

from boltzmann.authenticity import Scope, SshPublicKey, sshsig
from boltzmann.authenticity.record import SignatureRecord
from boltzmann.constants import SNAPSHOT_NAMESPACE
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fido2.server import Fido2Server, reject_cross_origin
from fido2.utils import websafe_decode, websafe_encode
from fido2.webauthn import (
    AttestedCredentialData,
    AuthenticationResponse,
    PublicKeyCredentialRpEntity,
    PublicKeyCredentialUserEntity,
    UserVerificationRequirement,
)
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from empireo_api import signing
from empireo_api.auth.deps import CurrentUser, DbSession
from empireo_api.db import SshKey, User
from empireo_api.db.base import utcnow
from empireo_api.db.models import PasskeyConfirmation, PasskeyTicket, SigningCredential
from empireo_api.settings import settings
from empireo_api.ssh_keys.proof import attribute

Device = Annotated[User, Depends(signing.device)]
UV = UserVerificationRequirement.REQUIRED
MAX_CREDENTIALS = 32


def refused():
    return HTTPException(422, {"code": "passkey_refused"})


def origin():
    value = settings.passkey_origin
    parts = urlsplit(value)
    if (
        not parts.hostname
        or parts.path
        or parts.username is not None
        or parts.query
        or parts.fragment
        or (parts.scheme != "https" and not (parts.scheme == "http" and parts.hostname in ("localhost", "127.0.0.1")))
    ):
        raise HTTPException(503, {"code": "passkeys_disabled"})
    return value


def server():
    expected = origin()
    rp = PublicKeyCredentialRpEntity(id=urlsplit(expected).hostname, name="Empireo signing")
    return Fido2Server(
        rp, verify_origin=lambda value: value == expected, verify_top_origin=reject_cross_origin, timeout=90000
    )


def private(response: Response):
    response.headers["Cache-Control"] = "private, no-store"


router = APIRouter(prefix="/cli/passkeys", tags=["passkeys"], dependencies=[Depends(private)])


class Intent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    purpose: Literal["enroll", "sign", "approve", "recover"]
    public_key: str | None = Field(default=None, max_length=512)
    salt: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{43}$")
    fingerprint: str | None = Field(default=None, max_length=64)
    credentials: dict[str, str] | None = Field(default=None, max_length=MAX_CREDENTIALS)
    snapshot: str | None = Field(default=None, pattern=r"^sha256:[0-9a-f]{64}$")
    scopes: list[Scope] | None = Field(default=None, max_length=32)
    required_scopes: list[Scope] | None = Field(default=None, max_length=32)
    binding: signing.Binding | None = None
    nonce: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{43}$")


async def registered(session, user, fingerprint):
    return await session.scalar(
        select(SshKey).where(
            SshKey.user_id == user.id, SshKey.fingerprint == fingerprint, SshKey.verified_at.is_not(None)
        )
    )


async def allowed(session, user, intent):
    key = await registered(session, user, intent["fingerprint"])
    if not key:
        raise refused()
    rows = await session.scalars(
        select(SigningCredential).where(SigningCredential.key_id == key.id, SigningCredential.origin == origin())
    )
    return {row.credential: row for row in rows if intent["credentials"].get(row.credential) == row.salt}


async def check_capacity(session, key):
    if (
        key
        and await session.scalar(
            select(func.count())
            .select_from(SigningCredential)
            .where(SigningCredential.key_id == key.id, SigningCredential.origin == origin())
        )
        >= MAX_CREDENTIALS
    ):
        raise HTTPException(409, {"code": "passkey_limit"})


@router.post("/start")
async def start(body: Intent, user: Device, session: DbSession):
    intent = body.model_dump(mode="json", exclude_none=True)
    purpose = body.purpose
    expected = {"purpose", "fingerprint", "credentials"}
    if purpose == "enroll":
        if set(intent) != {"purpose", "public_key", "salt"}:
            raise refused()
        try:
            key = SshPublicKey.parse(body.public_key)
        except Exception:  # noqa: BLE001 - malformed public key
            raise refused() from None
        if not key.is_ed25519 or key.authorized_key != body.public_key:
            raise refused()
        intent["fingerprint"] = key.fingerprint
        existing = await registered(session, user, key.fingerprint)
        await check_capacity(session, existing)
        if existing:
            intent["existing_key"] = str(existing.id)
    else:
        if purpose in ("sign", "approve"):
            expected.update({"scopes", "required_scopes"})
        if purpose == "approve":
            expected.update({"binding", "nonce"})
        if purpose == "sign":
            expected.add("snapshot")
        if set(intent) != expected or not await allowed(session, user, intent):
            raise refused()
        if purpose == "approve":
            row = await signing.pending(session, user, body.binding.code)
            item = row[3]
            review = signing.cli_describe(row)
            if (
                item.fingerprint != body.fingerprint
                or body.binding.fingerprint != body.fingerprint
                or item.challenge_expires is None
                or item.challenge_expires <= utcnow()
                or item.nonce_hash != hashlib.sha256(body.nonce.encode()).hexdigest()
                or any(review[k] != v for k, v in body.binding.model_dump(exclude={"fingerprint"}).items())
            ):
                raise refused()
            intent["snapshot"] = body.binding.snapshot
    ticket = PasskeyTicket(
        user_id=user.id,
        intent=intent,
        origin=origin(),
        challenge=secrets.token_urlsafe(32),
        expires_at=utcnow() + timedelta(minutes=3),
    )
    session.add(ticket)
    await session.commit()
    return {"ticket": ticket.id}


async def owned(session, user, ticket, *, retry=False):
    row = await session.scalar(
        select(PasskeyTicket)
        .where(PasskeyTicket.user_id == user.id, PasskeyTicket.id == ticket, PasskeyTicket.origin == origin())
        .with_for_update()
    )
    if not row:
        raise signing.missing()
    if (
        retry
        and row.intent["purpose"] == "enroll"
        and row.verified_at
        and row.verified_at + timedelta(days=1) > utcnow()
    ):
        return row
    if not (retry and row.consumed) and (row.expires_at <= utcnow() or row.consumed):
        raise refused()
    return row


async def browser(session, user, ticket, request):
    if request.headers.get("origin") != origin():
        raise refused()
    row = await owned(session, user, ticket)
    if row.verified_at:
        raise refused()
    return row


async def options_for(session, user, row):
    intent = row.intent
    challenge = websafe_decode(row.challenge)
    if intent["purpose"] == "enroll" and row.registration is None:
        options, _ = server().register_begin(
            PublicKeyCredentialUserEntity(
                id=row.id.bytes,
                display_name=f"@{user.handle} · {row.id.hex[:8]}",
                name=f"Empireo signing @{user.handle} {row.id.hex[:8]}",
            ),
            challenge=challenge,
            user_verification=UV,
            extensions={"prf": {}},
        )
        return {"mode": "create", "options": dict(options)["publicKey"]}
    if row.registration:
        credentials = [AttestedCredentialData(row.registration)]
        salts = {row.credential: intent["salt"]}
    else:
        entries = await allowed(session, user, intent)
        if not entries:
            raise refused()
        credentials = [AttestedCredentialData(entry.material) for entry in entries.values()]
        salts = {entry.credential: entry.salt for entry in entries.values()}
    options, _ = server().authenticate_begin(credentials, challenge=challenge, user_verification=UV)
    return {"mode": "get", "options": dict(options)["publicKey"], "salts": salts}


@router.post("/{ticket}/options")
async def options(ticket: UUID, user: CurrentUser, session: DbSession, request: Request):
    row = await browser(session, user, ticket, request)
    display = {
        k: v
        for k, v in row.intent.items()
        if k in {"purpose", "fingerprint", "snapshot", "scopes", "required_scopes", "binding"}
    }
    return {"intent": display, "account": user.handle, **await options_for(session, user, row)}


class WebReply(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rawId: str = Field(max_length=2048)
    type: Literal["public-key"]
    response: dict[str, str | None] = Field(max_length=5)


@router.post("/{ticket}/verify")
async def verify(ticket: UUID, body: WebReply, user: CurrentUser, session: DbSession, request: Request):
    row = await browser(session, user, ticket, request)
    state = {"challenge": row.challenge, "user_verification": UV}
    registration = row.intent["purpose"] == "enroll" and row.registration is None
    if any(len(v or "") > 32768 for v in body.response.values()):
        raise refused()
    incoming = body.model_dump()
    try:
        if registration:
            auth = server().register_complete(state, incoming)
            material = auth.credential_data
            if not material or websafe_encode(material.credential_id) != body.rawId:
                raise ValueError
            row.registration = bytes(material)
            row.credential = body.rawId
            row.counter = auth.counter
            row.challenge = secrets.token_urlsafe(32)
        else:
            credential = None
            if row.registration:
                material = AttestedCredentialData(row.registration)
            else:
                credential = await session.get(SigningCredential, body.rawId, with_for_update=True)
                if credential is None or body.rawId not in await allowed(session, user, row.intent):
                    raise ValueError
                material = AttestedCredentialData(credential.material)
            assertion = AuthenticationResponse.from_dict(incoming)
            server().authenticate_complete(state, [material], assertion)
            handle = credential.user_handle if credential else row.id
            if assertion.response.user_handle not in (None, handle.bytes):
                raise ValueError
            count = assertion.response.authenticator_data.counter
            holder = credential or row
            if (count or holder.counter) and count <= holder.counter:
                raise ValueError
            holder.counter = count
            row.credential = body.rawId
            row.verified_at = utcnow()
    except Exception:  # noqa: BLE001 - never disclose authenticator diagnostics
        raise refused() from None
    await session.commit()
    return await options_for(session, user, row) if registration else {"verified": True}


@router.post("/{ticket}/result")
async def result(ticket: UUID, user: Device, session: DbSession):
    row = await owned(session, user, ticket)
    return {"verified": row.verified_at is not None, "credential": row.credential}


class Receipt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    proof: str = Field(max_length=8192)
    record_digest: str = Field(max_length=71)
    signature: SignatureRecord | None = None


def receipt_key(ticket, body):
    try:
        proof = sshsig.SshSignature.parse(body.proof)
        key = sshsig.verify(proof, f"{ticket}/{body.record_digest}".encode(), namespace="empireo-passkey-v1")
    except Exception:  # noqa: BLE001 - malformed SSHSIG
        raise refused() from None
    return key.fingerprint


async def receipt(session, user, ticket, body, purpose):
    row = await owned(session, user, ticket, retry=True)
    if row.intent["purpose"] != purpose or not row.verified_at:
        raise refused()
    if receipt_key(ticket, body) != row.intent["fingerprint"] or row.consumed not in (None, body.record_digest):
        raise refused()
    return row


@router.post("/{ticket}/bind")
async def bind(ticket: UUID, body: Receipt, user: Device, session: DbSession):
    if body.record_digest != "enroll" or body.signature is not None:
        raise refused()
    # The credential outlives the short-lived ceremony. A lost bind response
    # can be acknowledged after cleanup without replaying registration.
    bound = await session.scalar(
        select(SshKey.fingerprint)
        .join(SigningCredential)
        .where(
            SigningCredential.user_handle == ticket,
            SigningCredential.origin == origin(),
            SshKey.user_id == user.id,
            SshKey.verified_at.is_not(None),
        )
    )
    if bound:
        if receipt_key(ticket, body) != bound:
            raise refused()
        return {"bound": True}
    row = await receipt(session, user, ticket, body, "enroll")
    if row.consumed:
        raise refused()
    intent = row.intent
    key = await session.scalar(
        select(SshKey).where(SshKey.user_id == user.id, SshKey.fingerprint == intent["fingerprint"]).with_for_update()
    )
    if "existing_key" in intent and (key is None or str(key.id) != intent["existing_key"]):
        raise refused()
    await check_capacity(session, key)
    if key is None:
        key = SshKey(
            user_id=user.id,
            public_key=intent["public_key"],
            fingerprint=intent["fingerprint"],
            key_type="ssh-ed25519",
            title="Empireo signing",
        )
        session.add(key)
    key.verified_at = utcnow()
    try:
        await session.flush()
        await attribute(session, key.fingerprint, user.id)
        session.add(
            SigningCredential(
                key_id=key.id,
                credential=row.credential,
                material=row.registration,
                user_handle=row.id,
                origin=row.origin,
                salt=intent["salt"],
                counter=row.counter,
            )
        )
        row.consumed = "enroll"
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise refused() from None
    return {"bound": True}


async def confirm_record(session, user, row, record):
    intent = row.intent
    if (
        not row.verified_at
        or not record
        or record.key != intent["fingerprint"]
        or record.embedded_key is None
        or record.embedded_key.fingerprint != record.key
        or str(record.snapshot) != intent["snapshot"]
        or record.namespace != SNAPSHOT_NAMESPACE
        or sorted(record.scopes) != sorted(intent["scopes"])
        or row.credential not in await allowed(session, user, intent)
    ):
        raise refused()
    digest = str(record.digest)
    row.consumed = digest
    session.add(
        PasskeyConfirmation(
            ticket=row.id,
            origin=row.origin,
            purpose=intent["purpose"],
            record_digest=digest,
            user_id=user.id,
            credential=row.credential,
            snapshot=intent["snapshot"],
            fingerprint=record.key,
            confirmed_at=row.verified_at,
        )
    )


@router.post("/{ticket}/confirm")
async def confirm(ticket: UUID, body: Receipt, user: Device, session: DbSession):
    if not body.signature or body.record_digest != str(body.signature.digest):
        raise refused()
    saved = await session.scalar(
        select(PasskeyConfirmation).where(
            PasskeyConfirmation.ticket == ticket,
            PasskeyConfirmation.user_id == user.id,
            PasskeyConfirmation.purpose == "sign",
            PasskeyConfirmation.origin == origin(),
        )
    )
    if saved:
        if saved.record_digest != body.record_digest or receipt_key(ticket, body) != saved.fingerprint:
            raise refused()
        return {"confirmed": saved.record_digest}
    row = await receipt(session, user, ticket, body, "sign")
    if not row.consumed:
        await confirm_record(session, user, row, body.signature)
        await session.commit()
    return {"confirmed": body.record_digest}


async def confirm_approval(session, user, body, item):
    if body.ticket is None:
        if item.confirmation == "passkey":
            raise refused()
        return
    row = await owned(session, user, body.ticket)
    if (
        row.intent["purpose"] != "approve"
        or row.intent["binding"]["id"] != str(item.id)
        or row.intent["nonce"] != body.nonce
    ):
        raise refused()
    await confirm_record(session, user, row, body.signature)
