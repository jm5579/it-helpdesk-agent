"""A sliding-window rate limit per employee and tool, stored in Postgres."""

from datetime import datetime, timedelta
from typing import Any

from psycopg import AsyncConnection


async def check_and_record(
    conn: AsyncConnection[Any],
    *,
    sub: str,
    tool: str,
    limit: int,
    window: timedelta,
    now: datetime,
) -> bool:
    """Count this attempt if it's within the limit. Returns False (and records nothing) if not.

    An advisory lock per (employee, tool) makes the count-then-insert atomic, so parallel calls
    can't all slip under the limit at once.
    """
    async with conn.transaction():
        await conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"{sub}:{tool}",))
        cur = await conn.execute(
            "SELECT count(*) FROM ops.rate_events WHERE sub = %s AND tool = %s AND ts > %s",
            (sub, tool, now - window),
        )
        row = await cur.fetchone()
        if row is not None and row[0] >= limit:
            return False
        await conn.execute(
            "INSERT INTO ops.rate_events (sub, tool, ts) VALUES (%s, %s, %s)", (sub, tool, now)
        )
    return True
