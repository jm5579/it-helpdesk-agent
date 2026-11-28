"""The ASGI app: the MCP endpoint at /mcp, plus the REST endpoint that Approve buttons call.

Approval decisions are deliberately *not* an MCP tool. A model, however it's prompted, can only
call tools; a decision needs a human's click, which carries the single-use nonce from the Slack
button, plus the clicker's own token (design §9).
"""

import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import FastAPI, Header
from fastapi.responses import JSONResponse
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel, ConfigDict, Field

from helpdesk.mcp_server import pending
from helpdesk.mcp_server.audit import AuditEvent, Outcome, record
from helpdesk.mcp_server.auth import AuthError, JwtVerifier
from helpdesk.mcp_server.deps import Deps
from helpdesk.mcp_server.executor import execute_action
from helpdesk.mcp_server.principal import Principal
from helpdesk.mcp_server.server import build_mcp_server

_STATUS_FOR = {"unknown action": 404, "not pending": 409}


class DecisionBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nonce: str = Field(min_length=1, max_length=256)
    decision: Literal["approve", "deny"]


def _unauthorized() -> JSONResponse:
    return JSONResponse({"error": "unauthorized"}, 401, headers={"WWW-Authenticate": "Bearer"})


def create_app(deps: Deps, verifier: JwtVerifier) -> FastAPI:
    mcp = build_mcp_server(deps, verifier)
    mcp_app = mcp.streamable_http_app(
        transport_security=TransportSecuritySettings(
            allowed_hosts=list(deps.settings.mcp_allowed_hosts)
        )
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        async with mcp.session_manager.run():
            yield

    app = FastAPI(
        title="Tidewell helpdesk MCP server",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    async def audit_decision(
        approver: Principal,
        action_id: UUID,
        tool: str,
        outcome: Outcome,
        started: float,
        reason: str | None = None,
    ) -> None:
        async with deps.pool.connection() as conn:
            await record(
                conn,
                AuditEvent(
                    request_id=uuid4(),
                    actor_sub=approver.sub,
                    actor_name=approver.name,
                    client_id=approver.client_id,
                    channel="rest",
                    tool=tool,
                    outcome=outcome,
                    decision="n/a",
                    pending_action_id=action_id,
                    approver_sub=approver.sub,
                    reason=reason,
                    latency_ms=int((time.monotonic() - started) * 1000),
                ),
            )

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/approvals/{action_id}/decision")
    async def decide_approval(
        action_id: UUID,
        body: DecisionBody,
        authorization: Annotated[str | None, Header()] = None,
    ) -> JSONResponse:
        started = time.monotonic()
        if not authorization or not authorization.startswith("Bearer "):
            return _unauthorized()
        try:
            approver = await verifier.principal(authorization.removeprefix("Bearer "))
        except AuthError:
            return _unauthorized()
        async with deps.pool.connection() as conn:
            action = await pending.load(conn, action_id)
        tool = action.tool if action else "unknown"
        try:
            async with deps.pool.connection() as conn:
                result = await pending.decide(
                    conn,
                    action_id=action_id,
                    nonce=body.nonce,
                    approver=approver,
                    approve=body.decision == "approve",
                    now=deps.clock(),
                    identity=deps.identity,
                )
        except pending.DecisionRejected as exc:
            await audit_decision(approver, action_id, tool, "rejected", started, exc.reason)
            return JSONResponse({"error": exc.reason}, _STATUS_FOR.get(exc.reason, 403))
        outcome: Outcome = "approved" if body.decision == "approve" else "denied"
        await audit_decision(approver, action_id, tool, outcome, started)
        if result != "ready":
            return JSONResponse({"status": result})
        async with deps.pool.connection() as conn:
            approved = await pending.load(conn, action_id)
        executed = await execute_action(deps, approved) if approved else {"error": "missing"}
        return JSONResponse({"status": "failed" if "error" in executed else "executed"})

    app.mount("/", mcp_app)
    return app
