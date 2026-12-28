"""The handle: lowercase, a valid OCI path component, and not a route of the web app."""

from __future__ import annotations

import re

HANDLE_RE = re.compile(r"^[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*$")
RESERVED = frozenset(
    {
        "api",
        "hooks",
        "v2",
        "health",
        "sign-in",
        "sign-up",
        "onboarding",
        "settings",
        "projects",
        "new",
        "en",
        "es",
        "admin",
        "empireo",
        "vitruvio",
        "boltzmann",
        "about",
        "docs",
        "login",
        "logout",
        "me",
        "terms",
        "privacy",
        "refunds",
    }
)


def validate_handle(handle: str) -> str:
    candidate = handle.strip()
    if not (2 <= len(candidate) <= 39):
        raise ValueError("a handle has between 2 and 39 characters")
    if candidate != candidate.lower():
        raise ValueError("a handle is lowercase")
    if not HANDLE_RE.match(candidate):
        raise ValueError("a handle uses letters, digits and single separators (. _ -), like an OCI repository name")
    if candidate in RESERVED:
        raise ValueError("that handle is reserved")
    return candidate
