"""GET /v2/token: the realm the registry sends clients to.

The client (vitruvio's registry client, oras underneath) arrives with Basic auth (handle + personal access token)
or anonymously, naming the service and one or more scopes. The answer is a short-lived JWT whose `access` claim
lists exactly what was granted; the registry verifies its signature against the JWKS and enforces the claim.
"""

from __future__ import annotations

import base64
import binascii
from typing import Annotated

import jwt
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from empireo_api.db import get_session
from empireo_api.registry_events.pause import refuses
from empireo_api.registry_token.access import Account, grant
from empireo_api.registry_token.keys import SigningKey, mint, verify
from empireo_api.registry_token.scopes import parse_scopes
from empireo_api.settings import DRAFT_SUBJECT, MAX_DRAFT_TOKEN_TTL_SECONDS, MAX_TOKEN_TTL_SECONDS, settings
from empireo_api.tokens.service import verify_basic

router = APIRouter(tags=["registry"])


def signing_key(request: Request) -> SigningKey:
    key: SigningKey | None = getattr(request.app.state, "token_signing_key", None)
    if key is None:
        raise HTTPException(503, {"code": "token_key_missing", "message": "the registry token key is not configured"})
    return key


def basic_credentials(request: Request) -> tuple[str, str] | None:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("basic "):
        return None
    try:
        decoded = base64.b64decode(header[6:].strip(), validate=True).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError) as exc:
        raise HTTPException(400, {"code": "bad_authorization", "message": "malformed Basic credentials"}) from exc
    username, sep, password = decoded.partition(":")
    if not sep:
        raise HTTPException(400, {"code": "bad_authorization", "message": "malformed Basic credentials"})
    return username, password


@router.get("/v2/token")
async def registry_token(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
    key: Annotated[SigningKey, Depends(signing_key)],
    service: str | None = Query(default=None),
    scope: Annotated[list[str], Query()] = [],  # noqa: B006 - FastAPI reads the default as "no scopes"
) -> JSONResponse:
    if service and service != settings.token_service:
        raise HTTPException(400, {"code": "unknown_service", "message": f"unknown service {service}"})
    account: Account | None = None
    credentials = basic_credentials(request)
    if credentials is not None:
        verified = await verify_basic(session, *credentials)
        if verified is None:
            return JSONResponse(
                {"errors": [{"code": "UNAUTHORIZED", "message": "invalid handle or token"}]},
                status_code=401,
                headers={"WWW-Authenticate": f'Basic realm="{settings.token_service}"'},
            )
        account = Account(user=verified[0], token=verified[1])
    access = []
    for requested in parse_scopes(scope):
        actions = await grant(session, account, requested)
        if actions:
            access.append({"type": requested.type, "name": requested.name, "actions": actions})
    subject = account.user.handle if account and account.user.handle else ""
    minted = mint(
        key,
        issuer=settings.token_issuer,
        audience=settings.token_service,
        subject=subject,
        access=access,
        ttl_seconds=settings.token_ttl_seconds,
    )
    return JSONResponse(
        {
            "token": minted.token,
            "access_token": minted.token,
            "expires_in": minted.expires_in,
            "issued_at": minted.issued_at.isoformat().replace("+00:00", "Z"),
        }
    )


@router.get("/v2/jwks")
async def registry_jwks(key: Annotated[SigningKey, Depends(signing_key)]) -> dict:
    """The same document infra/certs/jwks.json holds, for operators who would rather fetch it."""
    return key.jwks()


@router.get("/internal/oci/authorize", include_in_schema=False)
async def authorize(
    request: Request,
    key: Annotated[SigningKey, Depends(signing_key)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Response:
    """Only a verified bearer may reach Distribution. Missing marker triggers a native challenge. A 403 is a pause in
    what writes, which the proxy answers with 503."""
    headers = {"Cache-Control": "no-store"}
    # a proxy that does not say the method is one that cannot be paused: nothing is known to be a read
    if await refuses(session, request.headers.get("x-original-method", "")):
        return Response(status_code=403, headers=headers)
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() == "bearer":
        try:
            claims = verify(token, key, issuer=settings.token_issuer, audience=settings.token_service)
            draft = claims.get("sub") == DRAFT_SUBJECT
            longest = MAX_DRAFT_TOKEN_TTL_SECONDS if draft else MAX_TOKEN_TTL_SECONDS
            if 0 < claims["exp"] - claims["iat"] <= longest:
                headers["X-OCI-Valid"] = "yes"
        except (jwt.InvalidTokenError, KeyError, TypeError, ValueError):
            pass
    return Response(status_code=204, headers=headers)
