"""
DB access for the app-owned tables (device_tokens, conversations, chat_messages,
daily_question_counts) via the gaffer_app role (DATABASE_APP_URL) — kept separate from
the read-only FPL data pool in server/tools/db.py. The users table is still in the
schema but nothing writes it since Google sign-in was removed (v0.113.0).
"""

import secrets

import asyncpg

from server.config import settings

_pool: asyncpg.Pool | None = None


async def init_pool() -> None:
    global _pool
    if not settings.database_app_url:
        return
    _pool = await asyncpg.create_pool(settings.database_app_url, min_size=1, max_size=5)


async def close_pool() -> None:
    global _pool
    if _pool:
        await _pool.close()
        _pool = None


async def get_or_create_device_token(existing: str | None) -> str:
    """
    Validate an existing device token (touching last_seen_at) or issue a new one.
    Falls back to an unpersisted token if DATABASE_APP_URL isn't configured
    (local dev) — the cookie still round-trips, it just isn't tracked server-side.
    """
    if not _pool:
        return existing or secrets.token_urlsafe(32)

    async with _pool.acquire() as conn:
        if existing:
            row = await conn.fetchrow(
                "UPDATE device_tokens SET last_seen_at = NOW() WHERE token = $1 RETURNING token",
                existing,
            )
            if row:
                return row["token"]
        token = secrets.token_urlsafe(32)
        await conn.execute("INSERT INTO device_tokens (token) VALUES ($1)", token)
        return token


async def upsert_conversation(
    client_session_id: str,
    device_token: str,
    fpl_team_id: int | None,
) -> int | None:
    """
    Best-effort — returns None if DATABASE_APP_URL isn't configured, so callers
    can skip persistence instead of crashing the chat response over it.

    Also returns None when client_session_id already exists but belongs to a
    different device: the id comes from the client, so without this check anyone
    who learned another thread's UUID could append messages to it.
    """
    if _pool is None:
        return None

    async with _pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO conversations (client_session_id, device_token, fpl_team_id)
            VALUES ($1, $2, $3)
            ON CONFLICT (client_session_id) DO UPDATE
                SET updated_at = NOW()
                WHERE conversations.device_token = EXCLUDED.device_token
            RETURNING id
            """,
            client_session_id,
            device_token,
            fpl_team_id,
        )
        return row["id"] if row else None


async def save_chat_messages(conversation_id: int, question: str, answer: str) -> None:
    """Best-effort — no-ops if DATABASE_APP_URL isn't configured."""
    if _pool is None:
        return

    async with _pool.acquire() as conn:
        await conn.executemany(
            "INSERT INTO chat_messages (conversation_id, role, content) VALUES ($1, $2, $3)",
            [(conversation_id, "user", question), (conversation_id, "assistant", answer)],
        )


async def count_question(usage_key: str) -> int | None:
    """
    Record one question against today's (UTC) allowance for usage_key and return the
    new total. Returns None if DATABASE_APP_URL isn't configured, so local dev has
    no daily limit.
    """
    if _pool is None:
        return None

    async with _pool.acquire() as conn:
        return await conn.fetchval(
            """
            INSERT INTO daily_question_counts (usage_key, day, question_count)
            VALUES ($1, (NOW() AT TIME ZONE 'UTC')::date, 1)
            ON CONFLICT (usage_key, day) DO UPDATE
                SET question_count = daily_question_counts.question_count + 1
            RETURNING question_count
            """,
            usage_key,
        )
