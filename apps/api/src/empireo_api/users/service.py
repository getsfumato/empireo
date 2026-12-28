"""What happens to an account's data when it is closed."""

from __future__ import annotations

import logging
from datetime import timedelta

from polar.base import PolarError
from polar.v2026_10 import PolarAsync
from sqlalchemy import String, cast, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from empireo_api.auth.clerk import ClerkUsers
from empireo_api.brains.removal import let_go_of_account
from empireo_api.db import ClosedAccount, SshKey, User
from empireo_api.db.base import utcnow
from empireo_api.db.models import Subscription, UsageEvent
from empireo_api.limits import STORAGE_OVER
from empireo_api.settings import settings
from empireo_api.users.subscriptions import end_customer

log = logging.getLogger("empireo.accounts")

# how long a closing has to finish by itself before `settle_closings` looks at it
SETTLE_AFTER = timedelta(minutes=2)


async def close_account(session: AsyncSession, user: User) -> None:
    """Delete the user with their projects, brains, keys and tokens. Usage already measured stays, tied to nobody, and
    the account is remembered as closed (ClosedAccount). The files of its brains go later (brains/removal.py)."""
    # the keys first, in the order an index takes them (brains/indexer.py): it needs the user's row after them
    await session.execute(select(SshKey.id).where(SshKey.user_id == user.id).order_by(SshKey.id).with_for_update())
    # the row as it is now, held: a handle chosen a moment ago is retired too, and a second closing finds nothing
    current = await session.scalar(
        select(User).where(User.id == user.id).with_for_update().execution_options(populate_existing=True)
    )
    if current is None:
        await session.rollback()
        return
    # by whatever way it was closed: there may be a subscription, or a payment on its way that nobody here knows of
    at_polar = settings.billing_enabled or await session.get(Subscription, current.id) is not None
    closed = insert(ClosedAccount).values(
        clerk_user_id=current.clerk_user_id, handle=current.handle, polar_customer=current.id if at_polar else None
    )
    await session.execute(closed.on_conflict_do_nothing())
    # the daily storage is told apart by the account's id (limits.record_holdings), which nothing measured may keep
    mine = (UsageEvent.user_id == current.id, UsageEvent.name.in_(("registry.storage_snapshot", STORAGE_OVER)))
    await session.execute(
        update(UsageEvent).where(*mine).values(external_id=func.concat("storage:", cast(UsageEvent.id, String)))
    )
    await let_go_of_account(session, current.id)
    await session.delete(current)
    await session.commit()


async def is_closed(session: AsyncSession, clerk_user_id: str) -> bool:
    return await session.get(ClosedAccount, clerk_user_id) is not None


async def settle_customers(session: AsyncSession, polar: PolarAsync) -> int:
    """Delete at Polar the customers of closed accounts, which ends what they were paying. One that fails is tried again
    on the next run."""
    pending = select(ClosedAccount.clerk_user_id, ClosedAccount.polar_customer).where(
        ClosedAccount.polar_customer.is_not(None)
    )
    settled = 0
    for clerk_user_id, customer in (await session.execute(pending)).all():
        await session.commit()
        try:
            await end_customer(polar, customer)
        except PolarError as exc:
            log.error("could not end what a closed account pays at Polar: %s", type(exc).__name__)
            continue
        same = ClosedAccount.clerk_user_id == clerk_user_id
        await session.execute(update(ClosedAccount).where(same).values(polar_customer=None))
        await session.commit()
        settled += 1
    return settled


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
