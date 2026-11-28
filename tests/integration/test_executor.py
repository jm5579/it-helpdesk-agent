"""The executor runs an approved action exactly once, and always ends it as executed or failed."""

import asyncio
import dataclasses
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from tests.support.tools import ToolEnv

from helpdesk.adapters.identity.base import DirectoryUser
from helpdesk.adapters.identity.fake import FakeIdentityProvider
from helpdesk.mcp_server import pending
from helpdesk.mcp_server.executor import execute_action

CRM = "/requestable/standard/crm-users"


class FlakyDirectory(FakeIdentityProvider):
    """A directory that can start failing, like Keycloak timing out mid-request."""

    broken = False

    async def get_user(self, sub: str) -> DirectoryUser | None:
        if self.broken:
            raise ConnectionError("directory unavailable")
        return await super().get_user(sub)


async def _approved_crm_request(tools: ToolEnv, owner_pool: Any) -> pending.PendingAction:
    r = await tools.call(
        "rep.sales", "request_group_access", {"group": CRM, "justification": "New Midwest accounts"}
    )
    assert r.request_id is not None
    async with owner_pool.connection() as conn:
        cur = await conn.execute(
            "SELECT payload->>'nonce' FROM ops.outbox WHERE payload->>'action_id' = %s",
            (str(r.request_id),),
        )
        row = await cur.fetchone()
    assert row is not None
    async with tools.deps.pool.connection() as conn:
        assert (
            await pending.decide(
                conn,
                action_id=r.request_id,
                nonce=row[0],
                approver=tools.principal("manager.sales"),
                approve=True,
                now=tools.deps.clock(),
                identity=tools.identity,
            )
            == "ready"
        )
        action = await pending.load(conn, r.request_id)
    assert action is not None
    return action


async def _status(tools: ToolEnv, action_id: UUID) -> str:
    async with tools.deps.pool.connection() as conn:
        action = await pending.load(conn, action_id)
    assert action is not None
    return action.status


async def test_concurrent_executions_run_once(tools: ToolEnv, owner_pool: Any) -> None:
    action = await _approved_crm_request(tools, owner_pool)
    results = await asyncio.gather(
        execute_action(tools.deps, action), execute_action(tools.deps, action)
    )
    rep = tools.principal("rep.sales").sub
    assert tools.identity.mutations == [("add_to_group", rep, CRM)]
    assert sorted(str(r) for r in results) == sorted(
        [
            str({"error": "not approved"}),
            str({"status": "added", "request_id": None, "waiting_for": []}),
        ]
    )
    assert await _status(tools, action.id) == "executed"


async def test_directory_failure_ends_failed_and_audited(
    tools: ToolEnv, owner_pool: Any, auditor_pool: Any
) -> None:
    flaky = FlakyDirectory(tools.company)
    tools.identity = flaky
    tools.deps = dataclasses.replace(tools.deps, identity=flaky)
    action = await _approved_crm_request(tools, owner_pool)
    flaky.broken = True
    result = await execute_action(tools.deps, action)
    assert result == {"error": "ConnectionError"}
    assert await _status(tools, action.id) == "failed"
    async with auditor_pool.connection() as conn:
        cur = await conn.execute(
            "SELECT outcome FROM ops.audit_events WHERE pending_action_id = %s"
            " AND client_id = 'helpdesk-executor'",
            (action.id,),
        )
        assert [r[0] for r in await cur.fetchall()] == ["failed"]
    assert flaky.mutations == []


async def test_stale_executing_actions_are_failed(tools: ToolEnv, owner_pool: Any) -> None:
    action = await _approved_crm_request(tools, owner_pool)
    claimed_at = datetime.now(UTC)
    async with tools.deps.pool.connection() as conn:
        claimed = await pending.claim_for_execution(conn, action.id, now=claimed_at)
        assert claimed is not None and claimed.status == "executing"
        assert await pending.claim_for_execution(conn, action.id, now=claimed_at) is None
        soon = claimed_at + timedelta(minutes=5)
        assert await pending.fail_stale_executions(conn, now=soon) == 0
        later = claimed_at + timedelta(minutes=20)
        assert await pending.fail_stale_executions(conn, now=later) >= 1
    assert await _status(tools, action.id) == "failed"
