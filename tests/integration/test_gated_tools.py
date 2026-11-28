"""The two tools that need a human click before they change anything."""

import dataclasses
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import pytest
from psycopg_pool import AsyncConnectionPool
from tests.support.tools import ToolEnv, audit_rows

from helpdesk.mcp_server import pending
from helpdesk.mcp_server.executor import execute_action
from helpdesk.mcp_server.pipeline import ToolDenied, ToolInputError
from helpdesk.mcp_server.policy import REASON_OTHERS_CHANGE, REASON_PRIVILEGED

Pool = AsyncConnectionPool[Any]
CRM = "/requestable/standard/crm-users"


async def _nonce(owner_pool: Pool, action_id: UUID) -> str:
    async with owner_pool.connection() as conn:
        cur = await conn.execute(
            "SELECT payload->>'nonce' FROM ops.outbox WHERE payload->>'action_id' = %s",
            (str(action_id),),
        )
        row = await cur.fetchone()
    assert row is not None
    return str(row[0])


async def _pending_count(owner_pool: Pool, sub: str) -> int:
    async with owner_pool.connection() as conn:
        cur = await conn.execute(
            "SELECT count(*) FROM ops.pending_actions WHERE requester_sub = %s", (sub,)
        )
        row = await cur.fetchone()
    return int(row[0]) if row else 0


async def _approve(tools: ToolEnv, owner_pool: Pool, action_id: UUID, persona: str) -> str:
    async with tools.deps.pool.connection() as conn:
        return await pending.decide(
            conn,
            action_id=action_id,
            nonce=await _nonce(owner_pool, action_id),
            approver=tools.principal(persona),
            approve=True,
            now=tools.deps.clock(),
            identity=tools.identity,
        )


async def test_standard_request_creates_manager_pending(tools: ToolEnv, auditor_pool: Pool) -> None:
    r = await tools.call(
        "rep.sales", "request_group_access", {"group": CRM, "justification": "New Midwest accounts"}
    )
    assert r.status == "pending_approval"
    assert r.waiting_for == ["manager"]
    assert tools.identity.mutations == []
    [row] = await audit_rows(auditor_pool, tools.last_request_id)
    assert (row["outcome"], row["decision"], row["pending_action_id"]) == (
        "pending",
        "approve",
        r.request_id,
    )


async def test_sensitive_request_waits_for_manager_and_it(tools: ToolEnv) -> None:
    r = await tools.call(
        "rep.sales",
        "request_group_access",
        {"group": "/requestable/sensitive/payroll", "justification": "Covering payroll in Q1"},
    )
    assert r.waiting_for == ["manager", "it"]


async def test_already_member_short_circuits(tools: ToolEnv, owner_pool: Pool) -> None:
    manager = tools.principal("manager.sales")
    before = await _pending_count(owner_pool, manager.sub)
    r = await tools.call(
        "manager.sales", "request_group_access", {"group": CRM, "justification": "Need it again"}
    )
    assert (r.status, r.request_id) == ("already_member", None)
    assert await _pending_count(owner_pool, manager.sub) == before


async def test_unknown_group_is_clear_error(tools: ToolEnv, owner_pool: Pool) -> None:
    rep = tools.principal("rep.sales")
    before = await _pending_count(owner_pool, rep.sub)
    with pytest.raises(ToolInputError, match="No group named"):
        await tools.call(
            "rep.sales",
            "request_group_access",
            {"group": "/requestable/standard/nope", "justification": "Please add me"},
        )
    assert await _pending_count(owner_pool, rep.sub) == before


async def test_privileged_request_is_denied(tools: ToolEnv) -> None:
    with pytest.raises(ToolDenied, match="Privileged") as exc:
        await tools.call(
            "intern.ops",
            "request_group_access",
            {"group": "/privileged/it-admins", "justification": "I need admin rights"},
        )
    assert exc.value.reason == REASON_PRIVILEGED
    assert tools.identity.mutations == []


async def test_for_email_other_user_denied(tools: ToolEnv) -> None:
    with pytest.raises(ToolDenied) as exc:
        await tools.call(
            "tech.it",
            "request_group_access",
            {
                "group": CRM,
                "justification": "For the new rep",
                "for_email": "rep.sales@tidewell.example",
            },
        )
    assert exc.value.reason == REASON_OTHERS_CHANGE


async def test_approved_request_executes(tools: ToolEnv, owner_pool: Pool) -> None:
    r = await tools.call(
        "rep.sales", "request_group_access", {"group": CRM, "justification": "New Midwest accounts"}
    )
    assert r.request_id is not None
    assert await _approve(tools, owner_pool, r.request_id, "manager.sales") == "ready"
    async with tools.deps.pool.connection() as conn:
        action = await pending.load(conn, r.request_id)
    assert action is not None
    result = await execute_action(tools.deps, action)
    assert result["status"] == "added"
    assert tools.identity.mutations == [("add_to_group", tools.principal("rep.sales").sub, CRM)]


async def test_reset_password_needs_confirmation_then_executes(
    tools: ToolEnv, owner_pool: Pool
) -> None:
    r = await tools.call("intern.ops", "reset_password", {})
    assert r.status == "pending_confirmation"
    assert tools.identity.mutations == []
    assert await _approve(tools, owner_pool, r.request_id, "intern.ops") == "ready"
    async with tools.deps.pool.connection() as conn:
        action = await pending.load(conn, r.request_id)
    assert action is not None
    result = await execute_action(tools.deps, action)
    assert result["status"] == "reset_email_sent"
    assert tools.identity.mutations == [
        ("send_password_reset", tools.principal("intern.ops").sub, "")
    ]


async def test_reset_password_for_someone_else_denied(tools: ToolEnv) -> None:
    with pytest.raises(ToolDenied) as exc:
        await tools.call("intern.ops", "reset_password", {"email": "exec.cfo@tidewell.example"})
    assert exc.value.reason == REASON_OTHERS_CHANGE


async def test_reset_password_rate_limited(tools: ToolEnv, auditor_pool: Pool) -> None:
    later = datetime(2030, 1, 1, 9, 0, tzinfo=UTC)  # a window no other test uses
    tools.deps = dataclasses.replace(tools.deps, clock=lambda: later)
    for _ in range(3):
        assert (await tools.call("analyst.finance", "reset_password", {})).status == (
            "pending_confirmation"
        )
    with pytest.raises(ToolDenied, match="Too many password reset requests"):
        await tools.call("analyst.finance", "reset_password", {})
    [row] = await audit_rows(auditor_pool, tools.last_request_id)
    assert (row["outcome"], row["decision"]) == ("denied", "deny")


async def test_executor_uses_stored_args(tools: ToolEnv, owner_pool: Pool) -> None:
    r = await tools.call(
        "rep.sales", "request_group_access", {"group": CRM, "justification": "New Midwest accounts"}
    )
    assert r.request_id is not None
    await _approve(tools, owner_pool, r.request_id, "manager.sales")
    async with tools.deps.pool.connection() as conn:
        action = await pending.load(conn, r.request_id)
    assert action is not None
    tampered = dataclasses.replace(action, args={**action.args, "group": "/privileged/it-admins"})
    await execute_action(tools.deps, tampered)
    assert tools.identity.mutations == [("add_to_group", tools.principal("rep.sales").sub, CRM)]


async def test_executor_refuses_unapproved_action(tools: ToolEnv) -> None:
    r = await tools.call(
        "rep.sales", "request_group_access", {"group": CRM, "justification": "New Midwest accounts"}
    )
    async with tools.deps.pool.connection() as conn:
        action = await pending.load(conn, r.request_id)
    assert action is not None
    result = await execute_action(tools.deps, action)
    assert result == {"error": "not approved"}
    assert tools.identity.mutations == []


async def test_duplicate_request_returns_the_open_one(tools: ToolEnv, owner_pool: Pool) -> None:
    rep = tools.principal("rep.sales")
    args = {"group": CRM, "justification": "New Midwest accounts"}
    first = await tools.call("rep.sales", "request_group_access", args)
    before = await _pending_count(owner_pool, rep.sub)
    again = await tools.call("rep.sales", "request_group_access", args)
    assert (again.status, again.request_id) == ("pending_approval", first.request_id)
    assert await _pending_count(owner_pool, rep.sub) == before  # no second approval request


async def test_access_requests_are_rate_limited(tools: ToolEnv) -> None:
    groups = [
        "/requestable/standard/adobe-acrobat",
        "/requestable/standard/visio",
        "/requestable/standard/shared-mailbox-dispatch",
        "/requestable/sensitive/finance-confidential",
        "/requestable/sensitive/payroll",
    ]
    for group in groups:
        r = await tools.call(
            "rep.sales",
            "request_group_access",
            {"group": group, "justification": "Needed for work"},
        )
        assert r.status == "pending_approval"
    with pytest.raises(ToolDenied, match="Too many access requests"):
        await tools.call(
            "rep.sales",
            "request_group_access",
            {"group": "/requestable/sensitive/hr-confidential", "justification": "Needed for work"},
        )
