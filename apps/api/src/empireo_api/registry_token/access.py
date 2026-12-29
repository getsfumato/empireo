"""Who may do what to a repository. The registry is dumb; this is where empireo decides.

A repository is `<handle>/<project>-<brain>`; the token names it without the host. Rules (ARCHITECTURE.md):
public brains pull anonymously; private ones pull for project members; push is for the project's owner and
maintainers, and only with a token that carries registry:write. A repository nobody registered grants nothing, so a
push to an unknown name is refused rather than creating a brain by accident. A push is refused too while the project
owner's plan has no storage left (limits.py); a pull never is.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from empireo_api.db import Brain, PersonalAccessToken, Project, User
from empireo_api.limits import storage_full
from empireo_api.registry_token.scopes import ScopeRequest
from empireo_api.settings import settings

WRITE_ROLES = frozenset({"owner", "maintainer"})


@dataclass(frozen=True)
class Account:
    user: User
    token: PersonalAccessToken | None  # None for a session-backed caller (the web app)

    @property
    def can_pull(self) -> bool:
        return self.token is None or bool({"registry:read", "registry:write"}.intersection(self.token.scopes or []))

    @property
    def can_write(self) -> bool:
        return self.token is None or "registry:write" in (self.token.scopes or [])


async def brain_for_repository(session: AsyncSession, name: str, host: str | None = None) -> Brain | None:
    repository = f"{host or settings.registry_host}/{name}"
    return (
        await session.execute(
            select(Brain)
            .where(Brain.repository == repository)
            .options(selectinload(Brain.project).selectinload(Project.members))
        )
    ).scalar_one_or_none()


def role_in(project: Project, user: User | None) -> str | None:
    if user is None:
        return None
    if project.owner_user_id == user.id:
        return "owner"
    for member in project.members:
        if member.user_id == user.id:
            return member.role
    return None


def can_read(brain: Brain, user: User | None, project: Project | None = None) -> bool:
    """Pass the project when it is already loaded: in asyncio a lazy load of brain.project is an error."""
    return brain.visibility == "public" or role_in(project or brain.project, user) is not None


def can_write(project: Project, user: User | None) -> bool:
    return role_in(project, user) in WRITE_ROLES


async def grant(session: AsyncSession, account: Account | None, scope: ScopeRequest) -> list[str]:
    """The subset of the requested actions this account gets on this repository."""
    if scope.type != "repository":
        return []
    brain = await brain_for_repository(session, scope.name)
    if brain is None:
        return []
    user = account.user if account else None
    allowed: list[str] = []
    if (
        "pull" in scope.actions
        and can_read(brain, user)
        and (brain.visibility == "public" or (account and account.can_pull))
    ):
        allowed.append("pull")
    if brain.repository in settings.protected_repositories:
        return allowed
    if "push" in scope.actions and account is not None and account.can_write and can_write(brain.project, user):
        if await storage_full(session, brain.project.owner_user_id):
            return allowed
        allowed.append("push")
    return allowed
