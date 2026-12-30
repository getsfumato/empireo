"""Bounded operational counters. Recording never raises and never stores secrets.

There is no public scrape endpoint: existing practice exposes only `/health/live` and
`/health/ready`. Operators read the `empireo.metrics` log line. Tests read `snapshot()`.
"""

from __future__ import annotations

import logging
import threading
from collections import Counter

log = logging.getLogger("empireo.metrics")

PROVIDERS = frozenset({"hosted", "oci", "harbor", "dockerhub", "ghcr", "ecr", "unknown"})
OPERATIONS = frozenset({"check", "query", "poll", "webhook", "promotion"})
OUTCOMES = frozenset({"success", "failure", "raced", "stale", "ignored"})

_lock = threading.Lock()
_counts: Counter[tuple[str, str, str]] = Counter()


def bound_provider(value: str | None) -> str:
    name = (value or "unknown").strip().lower()
    return name if name in PROVIDERS else "unknown"


def record(operation: str, outcome: str, provider: str | None = None) -> None:
    """Increment one counter. Unknown labels collapse; any error is swallowed."""
    try:
        if operation not in OPERATIONS:
            return
        result = outcome if outcome in OUTCOMES else "failure"
        label = bound_provider(provider)
        with _lock:
            _counts[(operation, result, label)] += 1
        log.info("metric operation=%s outcome=%s provider=%s", operation, result, label)
    except Exception:
        return


def snapshot() -> dict[str, int]:
    try:
        with _lock:
            return {
                f"{operation}.{outcome}.{provider}": count
                for (operation, outcome, provider), count in sorted(_counts.items())
            }
    except Exception:
        return {}


def reset() -> None:
    try:
        with _lock:
            _counts.clear()
    except Exception:
        return


async def provider_for_brain(session, brain) -> str:
    """Provider id for a brain. Hosted brains stay `hosted`; a missing adapter is `oci`."""
    try:
        if getattr(brain, "provider", None) != "external":
            return "hosted"
        credential_id = getattr(brain, "external_credential_id", None)
        if credential_id is None:
            return "oci"
        from empireo_api.db import RegistryCredential

        credential = await session.get(RegistryCredential, credential_id)
        if credential is None:
            return "oci"
        return bound_provider(credential.provider or "oci")
    except Exception:
        return "unknown"
