"""Run an approved pending action, exactly as it was approved.

The action is re-read from the database, so only its stored arguments run, and only if its
status is 'approved'. Policy is checked again with the requester's current directory record, so
an approval can't outlive a rule change. The requester's identity comes from the directory, not
from any token, and the run is audited.
"""

import time
from typing import Any
from uuid import uuid4

from helpdesk.mcp_server.audit import AuditEvent, record
from helpdesk.mcp_server.deps import Deps
from helpdesk.mcp_server.pending import PendingAction, load, mark_executed
from helpdesk.mcp_server.pipeline import ToolContext
from helpdesk.mcp_server.policy import Deny, decide
from helpdesk.mcp_server.principal import Principal
from helpdesk.mcp_server.tools import SPECS

EXECUTOR_CLIENT = "helpdesk-executor"


async def _finish(
    deps: Deps,
    action_id: Any,
    actor_sub: str,
    tool: str,
    ok: bool,
    result: dict[str, Any],
    started: float,
) -> dict[str, Any]:
    async with deps.pool.connection() as conn:
        await mark_executed(conn, action_id, ok=ok, result=result)
        await record(
            conn,
            AuditEvent(
                request_id=uuid4(),
                actor_sub=actor_sub,
                tool=tool,
                outcome="executed" if ok else "failed",
                channel="rest",
                client_id=EXECUTOR_CLIENT,
                pending_action_id=action_id,
                reason=None if ok else str(result.get("error")),
                latency_ms=int((time.monotonic() - started) * 1000),
            ),
        )
    return result


async def execute_action(deps: Deps, action: PendingAction) -> dict[str, Any]:
    started = time.monotonic()
    async with deps.pool.connection() as conn:
        stored = await load(conn, action.id)
    if stored is None or stored.status != "approved":
        return {"error": "not approved"}
    spec = SPECS.get(stored.tool)
    user = await deps.identity.get_user(stored.requester_sub)
    if spec is None or user is None:
        error = "unknown tool" if spec is None else "requester not found"
        return await _finish(
            deps, stored.id, stored.requester_sub, stored.tool, False, {"error": error}, started
        )
    principal = Principal(user.sub, user.email, user.name, user.groups, EXECUTOR_CLIENT)
    ctx = ToolContext(principal, deps, uuid4(), "rest")
    args = spec.input_model.model_validate(stored.args)
    decision = decide(principal, await spec.to_call(ctx, args))
    if isinstance(decision, Deny):
        return await _finish(
            deps, stored.id, user.sub, stored.tool, False, {"error": decision.reason}, started
        )
    try:
        output = await spec.run(ctx, args)
    except Exception as exc:  # recorded as a failed execution; the caller reports it
        return await _finish(
            deps, stored.id, user.sub, stored.tool, False, {"error": type(exc).__name__}, started
        )
    return await _finish(
        deps, stored.id, user.sub, stored.tool, True, output.model_dump(mode="json"), started
    )
