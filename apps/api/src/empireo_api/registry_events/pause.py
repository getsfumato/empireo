"""Pushes stop while the registry collects garbage: it deletes what no manifest names, and a push in progress is exactly
that. The proxy asks for every request (registry_token/router.py), so no token issued before gets around it.

The pause is a lease. The collection renews it, and stops if it was lost (infra/registry/collect.sh). It is a row
and not a key in Redis: one that a restart forgets would open the pushes in the middle.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from empireo_api.auth.deps import DbSession
from empireo_api.db.models import RegistryPause
from empireo_api.registry_events.router import require_hook_secret

router = APIRouter(tags=["hooks"])

LEASE = timedelta(minutes=2)
READS = frozenset({"GET", "HEAD", "OPTIONS"})


async def refuses(session: AsyncSession, method: str) -> bool:
    """Whether a request to the registry waits. A read never does, nor asks."""
    if method.upper() in READS:
        return False
    return await session.scalar(select(RegistryPause.id).where(RegistryPause.until > func.now())) is not None


@router.post("/hooks/registry/pause", status_code=204, dependencies=[Depends(require_hook_secret)])
async def pause(
    session: DbSession,
    holder: Annotated[str, Query(min_length=8, max_length=64)],
    do: Literal["start", "renew", "end"],
) -> None:
    until = func.now() + LEASE
    if do == "end":
        await session.execute(delete(RegistryPause).where(RegistryPause.holder == holder))
        await session.commit()
        return
    if do == "start":
        row = insert(RegistryPause).values(id=1, holder=holder, until=until)
        taken = row.on_conflict_do_update(
            index_elements=[RegistryPause.id],
            set_={"holder": holder, "until": until},
            where=RegistryPause.until <= func.now(),
        ).returning(RegistryPause.id)
    else:
        mine = (RegistryPause.holder == holder, RegistryPause.until > func.now())
        taken = update(RegistryPause).where(*mine).values(until=until).returning(RegistryPause.id)
    held = await session.scalar(taken)
    await session.commit()
    if held is None:
        raise HTTPException(409, {"code": "pause_not_held", "message": "another collection holds it, or it ran out"})
