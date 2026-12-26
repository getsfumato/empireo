"""What happens to an account's data when it is closed."""

from __future__ import annotations

import logging
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from empireo_api.auth.clerk import ClerkUsers
from empireo_api.db import ClosedAccount, User
from empireo_api.db.base import utcnow

log = logging.getLogger("empireo.accounts")

# how long a closing has to finish by itself before `settle_closings` looks at it
SETTLE_AFTER = timedelta(minutes=2)


async def close_account(session: AsyncSession, user: User) -> None:
    """Delete the user with their projects, brains, keys and tokens. Usage already measured stays, tied to nobody, and
    the account is remembered as closed (ClosedAccount)."""
    # the row as it is now, held: a handle chosen a moment ago is retired too, and a second closing finds nothing
    current = await session.scalar(
        select(User).where(User.id == user.id).with_for_update().execution_options(populate_existing=True)
    )
    if current is None:
        await session.rollback()
        return
    closed = insert(ClosedAccount).values(clerk_user_id=current.clerk_user_id, handle=current.handle)
    await session.execute(closed.on_conflict_do_nothing())
    await session.delete(current)
    await session.commit()


async def is_closed(session: AsyncSession, clerk_user_id: str) -> bool:
    return await session.get(ClosedAccount, clerk_user_id) is not None


async def settle_closings(session: AsyncSession, clerk_users: ClerkUsers) -> int:
    """Finish the closings that were cut short: Clerk did not answer, or this API stopped halfway. Clerk is asked what
    became of the identity: gone, the account goes too; still there, nothing was closed and it goes on as before."""
    late = select(User.id, User.clerk_user_id, User.closing_at).where(User.closing_at < utcnow() - SETTLE_AFTER)
    settled = 0
    for user_id, clerk_user_id, since in (await session.execute(late)).all():
        try:
            if await clerk_users.get(clerk_user_id) is None:
                user = await session.get(User, user_id)
                if user is not None:
                    await close_account(session, user)
            else:
                # unless the person asked again meanwhile: that closing is its own
                same = (User.id == user_id, User.closing_at == since)
                await session.execute(update(User).where(*same).values(closing_at=None))
                await session.commit()
        except Exception:  # noqa: BLE001 - one account must not hold up the others; the next run asks again
            await session.rollback()
            log.exception("could not settle a closing account")
            continue
        settled += 1
    return settled
