"""Application factory and entrypoint."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from empireo_api import __version__
from empireo_api.settings import scrub_environment, settings

log = logging.getLogger("empireo")


@asynccontextmanager
async def lifespan(app: FastAPI):
    removed = scrub_environment()
    if removed:
        log.warning("scrubbed process-global registry variables: %s", ", ".join(removed))
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="empireo", version=__version__, lifespan=lifespan)

    @app.get("/health/live")
    async def live() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready")
    async def ready() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()


def main() -> None:
    import uvicorn

    logging.basicConfig(level=logging.INFO)
    uvicorn.run("empireo_api.main:app", host=settings.host, port=settings.port, reload=False)
