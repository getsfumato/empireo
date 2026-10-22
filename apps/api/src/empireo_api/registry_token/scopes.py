"""Scopes as the registry sends them: `repository:<name>:pull,push`, possibly several per request."""

from __future__ import annotations

from dataclasses import dataclass

ACTIONS = ("pull", "push", "delete")


@dataclass(frozen=True)
class ScopeRequest:
    type: str
    name: str
    actions: tuple[str, ...]


def parse_scope(value: str) -> ScopeRequest | None:
    """`repository:alex/facultad-simulacion:pull,push` -> ScopeRequest. Names may contain ':' only in a port, which
    a repository name in a scope never has, so the last two colons delimit the fields."""
    head, sep, actions = value.rpartition(":")
    if not sep:
        return None
    kind, sep, name = head.partition(":")
    if not sep or not name:
        return None
    wanted = tuple(dict.fromkeys(a.strip() for a in actions.split(",") if a.strip()))
    if not wanted:
        return None
    return ScopeRequest(type=kind, name=name, actions=wanted)


def parse_scopes(values: list[str]) -> list[ScopeRequest]:
    out: list[ScopeRequest] = []
    for value in values:
        for part in value.split():  # a client may also send several scopes space-separated in one parameter
            parsed = parse_scope(part)
            if parsed is not None:
                out.append(parsed)
    return out
