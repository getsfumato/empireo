"""Upgrade an existing credential row and confirm the new columns land with safe defaults."""

from __future__ import annotations

import asyncio
import os
import subprocess
import uuid
from pathlib import Path

import asyncpg
import pytest
from cryptography.fernet import Fernet
from empireo_api.registries.crypto import decrypt
from empireo_api.settings import settings

ROOT = Path(__file__).resolve().parents[3]
MIG_URL = os.environ.get("EMPIREO_MIG_DATABASE_URL", "postgresql+asyncpg://empireo:empireo@localhost:5432/empireo_mig")


async def _ensure_database() -> str:
    plain = MIG_URL.replace("postgresql+asyncpg://", "postgresql://")
    base, _, name = plain.rpartition("/")
    conn = await asyncpg.connect(base + "/postgres")
    try:
        exists = await conn.fetchval("select 1 from pg_database where datname = $1", name)
        if exists:
            await conn.execute(f'drop database "{name}"')
        await conn.execute(f'create database "{name}"')
    finally:
        await conn.close()
    return plain


def _alembic(target: str) -> None:
    env = os.environ.copy()
    env["EMPIREO_DATABASE_URL"] = MIG_URL
    env["EMPIREO_ENV"] = "development"
    subprocess.run(
        ["uv", "run", "--project", "apps/api", "alembic", "-c", "apps/api/alembic.ini", "upgrade", target],
        cwd=ROOT,
        env=env,
        check=True,
    )


@pytest.mark.parametrize("intermediate", [None, "38ff14e991e0", "c8f1a2b94e70"])
async def test_upgrade_preserves_legacy_ciphertext(monkeypatch, intermediate):
    plain = await _ensure_database()
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "credential_key", key)
    monkeypatch.setattr(settings, "credential_keys", [])
    token = Fernet(key.encode()).encrypt(b"legacy-token")

    await asyncio.to_thread(_alembic, "2cca85ea421e")

    conn = await asyncpg.connect(plain)
    try:
        user_id = uuid.uuid4()
        cred_id = uuid.uuid4()
        await conn.execute(
            """
            insert into users (id, clerk_user_id, handle, created_at, updated_at)
            values ($1, 'user_mig', 'mig', now(), now())
            """,
            user_id,
        )
        await conn.execute(
            """
            insert into registry_credentials (id, user_id, host, username, token_ciphertext, created_at)
            values ($1, $2, 'ghcr.io', 'alex', $3, now())
            """,
            cred_id,
            user_id,
            token,
        )
    finally:
        await conn.close()

    if intermediate:
        await asyncio.to_thread(_alembic, intermediate)
    await asyncio.to_thread(_alembic, "head")

    conn = await asyncpg.connect(plain)
    try:
        for table in ("signing_credentials", "passkey_tickets", "passkey_confirmations"):
            assert await conn.fetchval("select to_regclass($1) is not null", table)
        row = await conn.fetchrow("select * from registry_credentials where id = $1", cred_id)
        assert row["provider"] == "oci"
        assert row["status"] == "unverified"
        assert row["can_pull"] is False and row["can_push"] is False
        assert decrypt(bytes(row["token_ciphertext"])) == "legacy-token"
        cols = {
            r["column_name"]
            for r in await conn.fetch("select column_name from information_schema.columns where table_name = 'brains'")
        }
        assert {
            "external_can_push",
            "last_synced_at",
            "sync_error_code",
            "webhook_secret_ciphertext",
            "sync_etag",
            "next_poll_at",
            "poll_failures",
            "sync_pending",
            "sync_requested_at",
        } <= cols
    finally:
        await conn.close()
