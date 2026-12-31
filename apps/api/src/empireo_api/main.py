"""Application factory and entrypoint."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from boltzmann.exceptions import BlockNotFoundError, BoltzmannError
from fastapi import APIRouter, FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import JSONResponse
from sqlalchemy import text
from starlette.exceptions import HTTPException as StarletteHTTPException

from empireo_api import __version__
from empireo_api.auth.clerk import users_from_settings, verifier_from_settings
from empireo_api.auth.webhook import router as webhook_router
from empireo_api.brains.reader.router import router as reader_router
from empireo_api.brains.reader.runtime import router as runtime_router
from empireo_api.brains.router import router as brains_router
from empireo_api.mcp_drafts import router as mcp_draft_router
from empireo_api.paired_signers import router as paired_router
from empireo_api.passkeys import router as passkey_router
from empireo_api.projects.router import router as projects_router
from empireo_api.proposals.router import router as proposals_router
from empireo_api.registries.router import router as registries_router
from empireo_api.registry_events.external_router import router as external_webhooks_router
from empireo_api.registry_events.pause import router as registry_pause_router
from empireo_api.registry_events.router import router as registry_events_router
from empireo_api.registry_token.keys import SigningKey
from empireo_api.registry_token.router import router as registry_token_router
from empireo_api.settings import enforce_billing, enforce_hook_secret, scrub_environment, settings
from empireo_api.signing import router as signing_router
from empireo_api.ssh_keys.router import router as ssh_keys_router
from empireo_api.tokens.cli import discovery
from empireo_api.tokens.cli import router as cli_router
from empireo_api.tokens.router import router as tokens_router
from empireo_api.users.billing import router as billing_router
from empireo_api.users.router import router as users_router
from empireo_api.users.subscriptions import hook as polar_router
from empireo_api.users.subscriptions import polar_client
from empireo_api.users.subscriptions import router as subscriptions_router

log = logging.getLogger("empireo")

# A probe must fail fast. Connection refused returns immediately; a black-holed host hits this ceiling.
READY_DB_TIMEOUT_SECONDS = 2.0


async def postgres_status() -> str:
    """`ok` when `SELECT 1` returns, `fail` otherwise. The body never includes the error or the URL."""
    from empireo_api.db.session import engine

    try:

        async def ping() -> None:
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))

        await asyncio.wait_for(ping(), READY_DB_TIMEOUT_SECONDS)
    except Exception:
        log.warning("readiness check failed: postgres")
        return "fail"
    return "ok"


def signing_key_status(app: FastAPI) -> str:
    """`ok` when the registry signing key is loaded and can publish its public half."""
    key = getattr(app.state, "token_signing_key", None)
    if not isinstance(key, SigningKey):
        return "fail"
    try:
        key.jwks()
    except Exception:
        log.warning("readiness check failed: signing_key")
        return "fail"
    return "ok"


@asynccontextmanager
async def lifespan(app: FastAPI):
    enforce_hook_secret(settings.env, settings.registry_hook_secret)
    enforce_billing(settings)
    removed = scrub_environment()
    if removed:
        log.warning("scrubbed process-global registry variables: %s", ", ".join(removed))
    if getattr(app.state, "clerk_verifier", None) is None:
        app.state.clerk_verifier = verifier_from_settings()
    if getattr(app.state, "clerk_users", None) is None:
        app.state.clerk_users = users_from_settings()
    if app.state.clerk_verifier is None:
        log.warning("Clerk is not configured: every /api/me route answers 503")
    if getattr(app.state, "token_signing_key", None) is None:
        if settings.token_key_path.exists():
            app.state.token_signing_key = SigningKey.load(settings.token_key_path, settings.token_kid)
        else:
            app.state.token_signing_key = None
            log.warning("no registry token key at %s: /v2/token answers 503", settings.token_key_path)
    try:
        async with polar_client(settings) as polar:
            if getattr(app.state, "polar", None) is None:
                app.state.polar = polar
            yield
    finally:
        verifier = getattr(app.state, "clerk_verifier", None)
        closer = getattr(verifier, "aclose", None)
        if closer is not None:
            await closer()


def create_app() -> FastAPI:
    app = FastAPI(title="empireo", version=__version__, lifespan=lifespan)

    @app.exception_handler(StarletteHTTPException)
    async def prevent_content_error_caching(request: Request, exc: StarletteHTTPException):
        response = await http_exception_handler(request, exc)
        if "/content/" in request.url.path:
            response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.get("/health/live")
    async def live() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready")
    async def ready(request: Request) -> JSONResponse:
        checks = {
            "postgres": await postgres_status(),
            "signing_key": signing_key_status(request.app),
        }
        status = "ok" if all(value == "ok" for value in checks.values()) else "fail"
        return JSONResponse(
            status_code=200 if status == "ok" else 503,
            content={"status": status, "checks": checks},
        )

    @app.exception_handler(BoltzmannError)
    async def protocol_error(_request: Request, error: BoltzmannError) -> JSONResponse:
        missing = isinstance(error, BlockNotFoundError)
        return JSONResponse(
            status_code=404 if missing else 422,
            content={
                "detail": {
                    "code": "block_not_found" if missing else "protocol_error",
                    "message": "Block not found" if missing else "Cannot read this brain",
                }
            },
        )

    api = APIRouter(prefix=settings.api_prefix)
    app.get("/.well-known/empireo.json")(discovery)
    api.include_router(cli_router)
    api.include_router(users_router)
    api.include_router(billing_router)
    api.include_router(subscriptions_router)
    api.include_router(ssh_keys_router)
    api.include_router(tokens_router)
    api.include_router(registries_router)
    api.include_router(external_webhooks_router)
    api.include_router(projects_router)
    api.include_router(brains_router)
    api.include_router(reader_router)
    api.include_router(runtime_router)
    api.include_router(proposals_router)
    api.include_router(signing_router)
    api.include_router(passkey_router)
    api.include_router(paired_router)
    api.include_router(mcp_draft_router)
    app.include_router(api)
    app.include_router(webhook_router)
    app.include_router(polar_router)
    app.include_router(registry_token_router)
    app.include_router(registry_events_router)
    app.include_router(registry_pause_router)
    return app


app = create_app()


def main() -> None:
    import uvicorn

    logging.basicConfig(level=logging.INFO)
    from empireo_api.metrics import configure_logging

    configure_logging()
    uvicorn.run("empireo_api.main:app", host=settings.host, port=settings.port, reload=False)
