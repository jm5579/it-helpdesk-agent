from typing import Any
from uuid import uuid4

import pytest
from psycopg import errors
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from helpdesk.mcp_server.audit import AuditEvent, record

Pool = AsyncConnectionPool[Any]


async def _row(auditor_pool: Pool, event_id: int) -> dict[str, Any]:
    async with auditor_pool.connection() as conn:
        cur = conn.cursor(row_factory=dict_row)
        await cur.execute("SELECT * FROM ops.audit_events WHERE id = %s", (event_id,))
        row = await cur.fetchone()
    assert row is not None
    return row


async def test_record_redacts_free_text(mcp_pool: Pool, auditor_pool: Pool) -> None:
    event = AuditEvent(
        request_id=uuid4(),
        actor_sub="sub-intern",
        tool="create_ticket",
        outcome="allowed",
        args={"description": "call me at +1 416 555 0199, cc boss@tidewell.example"},
    )
    async with mcp_pool.connection() as conn:
        event_id = await record(conn, event, keep_emails={"intern.ops@tidewell.example"})
    row = await _row(auditor_pool, event_id)
    assert row["args_redacted"] == {"description": "call me at [phone], cc [email]"}


async def test_record_keeps_the_actors_own_email(mcp_pool: Pool, auditor_pool: Pool) -> None:
    event = AuditEvent(
        request_id=uuid4(),
        actor_sub="sub-intern",
        tool="lookup_employee",
        outcome="allowed",
        args={"email": "intern.ops@tidewell.example"},
    )
    async with mcp_pool.connection() as conn:
        event_id = await record(conn, event, keep_emails={"intern.ops@tidewell.example"})
    assert (await _row(auditor_pool, event_id))["args_redacted"] == {
        "email": "intern.ops@tidewell.example"
    }


async def test_record_stores_every_field(mcp_pool: Pool, auditor_pool: Pool) -> None:
    request_id, action_id = uuid4(), uuid4()
    event = AuditEvent(
        request_id=request_id,
        actor_sub="sub-manager",
        actor_name="Marcus Bell",
        tool="request_group_access",
        outcome="approved",
        decision="approve",
        channel="rest",
        client_id="helpdesk-slack",
        on_behalf_of_sub="sub-rep",
        target_sub="sub-rep",
        reason="manager approved",
        pending_action_id=action_id,
        approver_sub="sub-manager",
        conversation_id="C123/1700000000.0001",
        trace_id="0af7651916cd43dd8448eb211c80319c",
        latency_ms=42,
    )
    async with mcp_pool.connection() as conn:
        first = await record(conn, event)
        second = await record(conn, event)
    assert second > first
    row = await _row(auditor_pool, first)
    assert {k: row[k] for k in ("request_id", "pending_action_id")} == {
        "request_id": request_id,
        "pending_action_id": action_id,
    }
    assert row["actor_name"] == "Marcus Bell"
    assert row["decision"] == "approve"
    assert row["channel"] == "rest"
    assert row["approver_sub"] == "sub-manager"
    assert row["latency_ms"] == 42
    assert row["args_redacted"] is None
    assert row["ts"] is not None


async def test_record_requires_known_outcome(mcp_pool: Pool) -> None:
    event = AuditEvent(request_id=uuid4(), actor_sub="s", tool="t", outcome="bogus")  # type: ignore[arg-type]
    async with mcp_pool.connection() as conn:
        with pytest.raises(errors.CheckViolation):
            await record(conn, event)


async def test_audit_row_survives_a_pool_without_autocommit(db: Any, auditor_pool: Pool) -> None:
    """Production wiring may use psycopg's default pool (autocommit off); rows must still land."""
    pool: Pool = AsyncConnectionPool(db.mcp_dsn, min_size=1, max_size=1, open=False)
    await pool.open(wait=True)
    try:
        async with pool.connection() as conn:
            event_id = await record(
                conn,
                AuditEvent(
                    request_id=uuid4(), actor_sub="sub-x", tool="search_kb", outcome="allowed"
                ),
            )
    finally:
        await pool.close()
    assert (await _row(auditor_pool, event_id))["actor_sub"] == "sub-x"
