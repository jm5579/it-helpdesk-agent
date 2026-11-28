"""Database helpers for integration tests."""

from collections.abc import Iterable
from typing import Any

from psycopg import AsyncConnection
from psycopg_pool import AsyncConnectionPool


async def fetch(pool: AsyncConnectionPool[Any], query: str, params: Any = None) -> list[Any]:
    async with pool.connection() as conn:
        cur = await conn.execute(query, params)
        return await cur.fetchall()


async def insert_article(
    owner_pool: AsyncConnectionPool[Any], article_id: str, *, visible_to: Iterable[str]
) -> None:
    """Insert a bare article (no chunks) as the table owner. Idempotent."""
    async with owner_pool.connection() as conn, conn.transaction():
        await conn.execute(
            "INSERT INTO kb.articles (id, title, category, body) VALUES (%s, %s, 'access', %s)"
            " ON CONFLICT (id) DO NOTHING",
            (article_id, f"Test article {article_id}", "Body text."),
        )
        for path in visible_to:
            await conn.execute(
                "INSERT INTO kb.article_groups (article_id, group_path) VALUES (%s, %s)"
                " ON CONFLICT DO NOTHING",
                (article_id, path),
            )


async def ids(conn: AsyncConnection[Any], table: str) -> set[str]:
    cur = await conn.execute(f"SELECT id FROM {table}")  # noqa: S608 - test-only, fixed names
    return {row[0] for row in await cur.fetchall()}
