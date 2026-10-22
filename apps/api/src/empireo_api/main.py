"""Application factory and entrypoint."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI

from empireo_api import __version__
from empireo_api.auth.clerk import users_from_settings, verifier_from_settings
from empireo_api.auth.webhook import router as webhook_router
from empireo_api.settings import scrub_environment, settings
from empireo_api.ssh_keys.router import router as ssh_keys_router
from empireo_api.tokens.router import router as tokens_router
from empireo_api.users.router import router as users_router

log = logging.getLogger("empireo")


@asynccontextmanager
async def lifespan(app: FastAPI):
    removed = scrub_environment()
    if removed:
        log.warning("scrubbed process-global registry variables: %s", ", ".join(removed))
    if getattr(app.state, "clerk_verifier", None) is None:
        app.state.clerk_verifier = verifier_from_settings()
    if getattr(app.state, "clerk_users", None) is None:
        app.state.clerk_users = users_from_settings()
    if app.state.clerk_verifier is None:
        log.warning("Clerk is not configured: every /api/me route answers 503")
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="empireo", version=__version__, lifespan=lifespan)

    @app.get("/health/live")
    async def live() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready")
    async def ready() -> dict[str, str]:
        return {"status": "ok"}

    api = APIRouter(prefix=settings.api_prefix)
    api.include_router(users_router)
    api.include_router(ssh_keys_router)
    api.include_router(tokens_router)
    app.include_router(api)
    app.include_router(webhook_router)
    return app


app = create_app()


def main() -> None:
    import uvicorn

    logging.basicConfig(level=logging.INFO)
    uvicorn.run("empireo_api.main:app", host=settings.host, port=settings.port, reload=False)
