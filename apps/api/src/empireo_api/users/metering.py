"""Storage over a paid plan, sent to Polar, which charges it (ADR-0018). The day's figure is written by
limits.record_holdings; here it only travels. Off unless EMPIREO_POLAR_STORAGE_METER names the meter.

Query events stay in the ledger. Polar has no query meter yet: extra-query prices are undecided, and the runtime
plan is not on sale.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from polar.base import PolarClientError, PolarError
from polar.v2026_10 import PolarAsync
from polar.v2026_10.inputs import EventCreateExternalCustomer
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from empireo_api.db.base import utcnow
from empireo_api.db.models import UsageEvent
from empireo_api.limits import STORAGE_OVER
from empireo_api.usage import record

log = logging.getLogger("empireo.billing")


async def record_query(
    session: AsyncSession,
    owner: UUID,
    operation: str,
    external_id: str,
    brain_id: UUID,
    *,
    billable: bool,
) -> bool:
    """One successful query. The same external id is stored once, including a retried Idempotency-Key."""
    return await record(
        session,
        owner,
        f"query.{operation}",
        1,
        external_id,
        {"brain_id": str(brain_id), "billable": billable, "unit": "request"},
    )


BATCH = 100
# older than this it is not sent: its invoice went out long ago
TOO_OLD = timedelta(days=30)


def _event(row: Any) -> EventCreateExternalCustomer:
    return {
        "name": STORAGE_OVER,
        "external_customer_id": str(row.user_id),
        # Polar skips one it has, so sending twice charges once
        "external_id": row.external_id,
        "timestamp": row.occurred_at.isoformat(),
        "metadata": {"mib_months": row.quantity},
    }


async def _deliver(polar: PolarAsync, rows: list[Any]) -> list[Any]:
    """The rows Polar has now. One invalid event makes it refuse a whole batch, so then they go one by one."""
    try:
        await polar.events.ingest(events=[_event(row) for row in rows])
        return rows
    except PolarClientError as exc:
        if exc.status_code != 422:
            raise
        if len(rows) == 1:
            # its own id: the external one names the account
            log.error("Polar refuses a day of storage as invalid: usage event %s, tried again next hour", rows[0].id)
            return []
    return [row for one in rows for row in await _deliver(polar, [one])]


async def send_usage(session: AsyncSession, polar: PolarAsync) -> int:
    """Send what was not sent, the oldest first. What fails waits for the next run."""
    sent = 0
    after: tuple[Any, Any] | None = None
    while True:
        waiting = select(
            UsageEvent.id, UsageEvent.user_id, UsageEvent.quantity, UsageEvent.external_id, UsageEvent.occurred_at
        ).where(
            UsageEvent.name == STORAGE_OVER,
            UsageEvent.sent_at.is_(None),
            UsageEvent.user_id.is_not(None),
            UsageEvent.occurred_at > utcnow() - TOO_OLD,
        )
        if after is not None:
            waiting = waiting.where(func.row(UsageEvent.occurred_at, UsageEvent.id) > func.row(*after))
        rows = list((await session.execute(waiting.order_by(UsageEvent.occurred_at, UsageEvent.id).limit(BATCH))).all())
        await session.commit()  # nothing is held while Polar answers
        if not rows:
            return sent
        after = rows[-1].occurred_at, rows[-1].id
        try:
            taken = await _deliver(polar, rows)
        except PolarError as exc:
            log.error("could not send storage to Polar: %s", type(exc).__name__)
            return sent
        await session.execute(
            update(UsageEvent).where(UsageEvent.id.in_([row.id for row in taken])).values(sent_at=utcnow())
        )
        await session.commit()
        sent += len(taken)


async def drift(session: AsyncSession, polar: PolarAsync, meter: str, now: datetime | None = None) -> float | None:
    """How much more Polar counted than the ledger says was sent, over the seven days before yesterday. None when it
    cannot be asked. Anything but zero is said in the log, for somebody to look at; and so is what was never sent."""
    today = (now or utcnow()).astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    start, end = today - timedelta(days=8), today - timedelta(days=1)
    unsent = select(func.count()).where(
        UsageEvent.name == STORAGE_OVER,
        UsageEvent.sent_at.is_(None),
        UsageEvent.user_id.is_not(None),
        UsageEvent.occurred_at < today - timedelta(days=1),
    )
    if waiting := await session.scalar(unsent):
        log.error("%d days of storage did not reach Polar; after %d days they are not sent", waiting, TOO_OLD.days)
    ours = await session.scalar(
        select(func.coalesce(func.sum(UsageEvent.quantity), 0)).where(
            UsageEvent.name == STORAGE_OVER,
            UsageEvent.occurred_at >= start,
            UsageEvent.occurred_at < end,
            UsageEvent.sent_at.is_not(None),
        )
    )
    await session.commit()
    last = end - timedelta(seconds=1)
    try:
        theirs = await polar.meters.quantities(
            meter, start_timestamp=start.isoformat(), end_timestamp=last.isoformat(), interval="day"
        )
    except PolarError as exc:
        log.error("could not compare storage with Polar: %s", type(exc).__name__)
        return None
    more = theirs.total - int(ours or 0)
    if more:
        log.error("Polar counts %+g MiB-months of storage against the ledger, from %s to %s", more, start, end)
    return more
