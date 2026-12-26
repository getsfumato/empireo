"""What happens to an account's data when it is closed."""

from __future__ import annotations

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from empireo_api.db import RetiredHandle, User


async def close_account(session: AsyncSession, user: User) -> None:
    """Delete the user with their projects, brains, keys and tokens. Usage already measured stays, tied to nobody.

    The handle is retired: it names repositories whose bytes the registry still stores and a subject that trust roots
    elsewhere still list, so giving it to someone else would hand them both."""
    if user.handle is not None:
        await session.execute(insert(RetiredHandle).values(handle=user.handle).on_conflict_do_nothing())
    await session.delete(user)
    await session.commit()
