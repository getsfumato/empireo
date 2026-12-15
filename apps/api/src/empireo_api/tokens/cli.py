"""Exchange a verified public device client's access token for a revocable PAT."""

from datetime import timedelta

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from empireo_api.auth.clerk import AuthError
from empireo_api.auth.deps import DbSession, current_user
from empireo_api.db import PersonalAccessToken
from empireo_api.db.base import utcnow
from empireo_api.settings import settings
from empireo_api.tokens.service import mint, verify_api

router = APIRouter(prefix="/cli/tokens", tags=["cli"])


class Device(BaseModel):
    hostname: str = Field(pattern=r"^[a-zA-Z0-9_.-]{1,80}$")


def discovery(response: Response) -> dict[str, str]:
    issuer = settings.clerk_issuer_resolved
    if not issuer or not settings.cli_client_id:
        raise HTTPException(503, "CLI OAuth is not configured")
    response.headers["Cache-Control"] = "public, max-age=300"
    return {
        "api_url": settings.public_api_url.rstrip("/"),
        "registry_host": settings.registry_host,
        "client_id": settings.cli_client_id,
        "device_authorization_endpoint": issuer.rstrip("/") + "/oauth/device_authorization",
        "token_endpoint": issuer.rstrip("/") + "/oauth/token",
    }


def bearer(request: Request) -> str:
    header = request.headers.get("authorization", "")
    if header[:7].lower() != "bearer " or not header[7:]:
        raise HTTPException(401, "bearer required")
    return header[7:]


@router.post("/exchange")
async def exchange(body: Device, request: Request, response: Response, session: DbSession) -> dict[str, str]:
    verifier = getattr(request.app.state, "clerk_verifier", None)
    if not verifier or not settings.cli_client_id:
        raise HTTPException(503, "CLI OAuth is not configured")
    try:
        claims = await verifier.verify(
            bearer(request),
            cli_client=settings.cli_client_id,
            audience=settings.public_api_url.rstrip("/"),
            allow_missing_audience=settings.cli_allow_missing_audience,
        )
    except AuthError as exc:
        raise HTTPException(401, "invalid CLI access token") from exc
    user = await current_user(request, claims, session)
    if not user.handle:
        raise HTTPException(409, "choose a handle in Empireo first")
    minted = mint()
    session.add(
        PersonalAccessToken(
            user_id=user.id,
            client="cli",
            name="vitruvio on " + body.hostname,
            token_hash=minted.token_hash,
            prefix=minted.prefix,
            scopes=["registry:write", "api:write"],
            expires_at=utcnow() + timedelta(days=90),
        )
    )
    await session.commit()
    response.headers["Cache-Control"] = "no-store"
    return {"handle": user.handle, "token": minted.plain, "registry_host": settings.registry_host}


@router.delete("/current", status_code=204)
async def revoke_current(request: Request, session: DbSession) -> None:
    pair = await verify_api(session, bearer(request))
    if not pair or pair[1].client != "cli":
        raise HTTPException(401, "invalid CLI token")
    pair[1].revoked_at = utcnow()
    await session.commit()
