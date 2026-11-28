from typing import Any
from uuid import uuid4

import psycopg
import pytest
from psycopg import errors
from psycopg_pool import AsyncConnectionPool
from tests.support.db import fetch, ids, insert_article

from helpdesk.db.migrate import apply_migrations
from helpdesk.db.scope import scoped

Pool = AsyncConnectionPool[Any]


async def test_migrations_idempotent(db: Any) -> None:
    assert apply_migrations(db.owner_dsn) == []


async def test_login_roles_cannot_bypass_rls(owner_pool: Pool) -> None:
    rows = await fetch(
        owner_pool,
        "SELECT rolname, rolbypassrls, rolsuper FROM pg_roles"
        " WHERE rolname IN ('mcp_server', 'audit_cli', 'slack_bot')",
    )
    assert len(rows) == 3
    assert not any(bypass or superuser for _, bypass, superuser in rows)


async def test_kb_fails_closed_without_scope(owner_pool: Pool, mcp_pool: Pool) -> None:
    await insert_article(owner_pool, "KB-9001", visible_to=["/all-staff"])
    async with mcp_pool.connection() as conn:  # no set_config at all
        cur = await conn.execute("SELECT count(*) FROM kb.articles")
        assert await cur.fetchone() == (0,)


async def test_kb_visible_only_to_matching_groups(owner_pool: Pool, mcp_pool: Pool) -> None:
    await insert_article(owner_pool, "KB-9003", visible_to=["/test/rls-a"])
    await insert_article(owner_pool, "KB-9004", visible_to=["/test/rls-b"])
    async with scoped(mcp_pool, sub="s1", groups={"/test/rls-a"}) as conn:
        assert await ids(conn, "kb.articles") == {"KB-9003"}
    async with scoped(mcp_pool, sub="s2", groups={"/test/rls-a", "/test/rls-b"}) as conn:
        assert await ids(conn, "kb.articles") == {"KB-9003", "KB-9004"}
    async with scoped(mcp_pool, sub="s3", groups=set()) as conn:
        assert await ids(conn, "kb.articles") == set()


async def test_chunks_follow_article_visibility(owner_pool: Pool, mcp_pool: Pool) -> None:
    await insert_article(owner_pool, "KB-9005", visible_to=["/test/rls-c"])
    async with owner_pool.connection() as conn:
        await conn.execute(
            "INSERT INTO kb.chunks (article_id, ordinal, heading, text, embedding, tsv)"
            " VALUES ('KB-9005', 0, 'Overview', 'secret steps',"
            " array_fill(0.1, ARRAY[384])::vector, to_tsvector('english', 'secret steps'))"
        )
    query = "SELECT count(*) FROM kb.chunks WHERE article_id = 'KB-9005'"
    async with scoped(mcp_pool, sub="s1", groups={"/test/rls-a"}) as conn:
        assert await (await conn.execute(query)).fetchone() == (0,)
    async with scoped(mcp_pool, sub="s1", groups={"/test/rls-c"}) as conn:
        assert await (await conn.execute(query)).fetchone() == (1,)


async def test_devices_visible_to_owner_or_it(owner_pool: Pool, mcp_pool: Pool) -> None:
    async with owner_pool.connection() as conn:
        await conn.execute(
            "INSERT INTO inventory.devices (id, owner_sub, kind, model, serial, os, compliant,"
            " last_check_in) VALUES ('DEV-T0001', 'sub-owner', 'laptop', 'Test', 'SN1',"
            " 'Windows 11', true, now()) ON CONFLICT DO NOTHING"
        )
    query = "SELECT count(*) FROM inventory.devices WHERE id = 'DEV-T0001'"
    async with scoped(mcp_pool, sub="sub-owner", groups={"/all-staff"}) as conn:
        assert await (await conn.execute(query)).fetchone() == (1,)
    async with scoped(mcp_pool, sub="sub-other", groups={"/all-staff"}) as conn:
        assert await (await conn.execute(query)).fetchone() == (0,)
    async with scoped(mcp_pool, sub="sub-it", groups={"/roles/it-staff"}) as conn:
        assert await (await conn.execute(query)).fetchone() == (1,)


async def test_audit_is_insert_only(mcp_pool: Pool, auditor_pool: Pool) -> None:
    insert = (
        "INSERT INTO ops.audit_events (request_id, channel, actor_sub, tool, decision, outcome)"
        " VALUES (%s, 'mcp', 'sub-1', 'search_kb', 'allow', 'allowed')"
    )
    async with mcp_pool.connection() as conn:
        await conn.execute(insert, (uuid4(),))
        for statement in (
            "UPDATE ops.audit_events SET outcome = 'denied'",
            "DELETE FROM ops.audit_events",
            "SELECT actor_sub, args_redacted FROM ops.audit_events",
        ):
            with pytest.raises(errors.InsufficientPrivilege):
                await conn.execute(statement)
    async with auditor_pool.connection() as conn:
        cur = await conn.execute("SELECT count(*) FROM ops.audit_events WHERE actor_sub = 'sub-1'")
        row = await cur.fetchone()
        assert row is not None and row[0] >= 1
        with pytest.raises(errors.InsufficientPrivilege):
            await conn.execute(insert, (uuid4(),))


async def test_kb_reader_cannot_write_kb(mcp_pool: Pool) -> None:
    async with mcp_pool.connection() as conn:
        with pytest.raises(errors.InsufficientPrivilege):
            await conn.execute(
                "INSERT INTO kb.articles (id, title, category, body)"
                " VALUES ('KB-9099', 't', 'access', 'b')"
            )


async def test_malformed_groups_setting_errors(mcp_pool: Pool) -> None:
    async with mcp_pool.connection() as conn:
        with pytest.raises(psycopg.Error):
            async with conn.transaction():
                await conn.execute("SELECT set_config('app.groups', 'not json', true)")
                await conn.execute("SELECT id FROM kb.articles")
