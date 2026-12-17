"""Delegate audits to Vitruvio without keeping verdicts across requests."""

import asyncio
import inspect
from typing import Any


async def window(service: Any, *, offset: int, limit: int) -> list[dict[str, Any]]:
    """Use the window API when available. Older wheels only support prefix reads."""
    params = inspect.signature(service.history).parameters
    if "offset" in params:
        options = {"include_snapshots": False} if "include_snapshots" in params else {}
        result = await asyncio.to_thread(service.history, offset=offset, limit=limit, **options)
        return result["commits"]
    result = await asyncio.to_thread(service.history, limit=offset + limit)
    return result["commits"][offset : offset + limit]
