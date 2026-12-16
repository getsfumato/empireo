"""Async engine and the request-scoped session dependency."""

from __future__ import annotations

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from empireo_api.settings import settings


def make_engine(url: str | None = None) -> AsyncEngine:
    return create_async_engine(url or settings.database_url, pool_pre_ping=True)


engine = make_engine()
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session


async def release(session: AsyncSession) -> None:
    """Hand the session's connection back to the pool before work that does not touch the database.

    A request-scoped session keeps the connection its first query took, inside an open transaction, until the
    request ends. A handler that then waits on the runtime holds one of the pool's connections for all of that
    wait, and enough slow readers leave none for anybody else. Rows already loaded stay readable: closing
    detaches them without expiring them. The session can be used again afterwards and takes a connection then.
    Anything not committed is rolled back, so call this only once the handler has nothing pending.
    """
    await session.close()
