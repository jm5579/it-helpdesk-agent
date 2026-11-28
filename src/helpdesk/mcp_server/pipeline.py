"""The one path every tool call takes (design §8):

    strict input validation -> optional precheck -> policy.decide -> audit
      allow            run now with the narrow service account, audit executed or failed
      confirm/approve  store a pending action for a human click, audit pending
      deny             audit denied, raise ToolDenied with a reason safe to show

Nothing in here trusts the model: arguments are validated against a strict schema, the
decision comes from the employee's verified token, and the outcome is always written down.
"""

import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ValidationError

from helpdesk.mcp_server.audit import AuditEvent, Channel, DecisionLabel, Outcome, record
from helpdesk.mcp_server.deps import Deps
from helpdesk.mcp_server.pending import PendingAction, create_pending, required_for
from helpdesk.mcp_server.policy import Allow, Approve, Confirm, Decision, Deny, ToolCall, decide
from helpdesk.mcp_server.principal import Principal


class ToolDenied(Exception):
    """Policy said no. The reason is written for the employee and safe to relay."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class ToolInputError(Exception):
    """The request can't be carried out as asked (bad input, not found). Safe to relay."""


@dataclass(frozen=True)
class ToolContext:
    principal: Principal
    deps: Deps
    request_id: UUID
    channel: Channel = "mcp"


@dataclass(frozen=True)
class ToolSpec[I: BaseModel, O: BaseModel]:
    name: str
    description: str
    input_model: type[I]
    to_call: Callable[[ToolContext, I], Awaitable[ToolCall]]
    run: Callable[[ToolContext, I], Awaitable[O]]
    precheck: Callable[[ToolContext, I], Awaitable[O | None]] | None = None
    pending_result: Callable[[PendingAction], O] | None = None


def _label(decision: Decision) -> DecisionLabel:
    match decision:
        case Allow():
            return "allow"
        case Confirm():
            return "confirm"
        case Approve():
            return "approve"
        case Deny():
            return "deny"


def _describe(exc: ValidationError) -> str:
    """Field-level messages without echoing the (possibly hostile) input back."""
    parts = []
    for err in exc.errors(include_input=False, include_url=False):
        where = ".".join(str(x) for x in err["loc"]) or "input"
        parts.append(f"{where}: {err['msg']}")
    return "Invalid input. " + "; ".join(parts)


async def _audit(
    ctx: ToolContext,
    tool: str,
    outcome: Outcome,
    *,
    started: float,
    decision: DecisionLabel = "n/a",
    args: Mapping[str, Any] | None = None,
    reason: str | None = None,
    target_sub: str | None = None,
    pending_action_id: UUID | None = None,
) -> None:
    p = ctx.principal
    event = AuditEvent(
        request_id=ctx.request_id,
        actor_sub=p.sub,
        actor_name=p.name,
        client_id=p.client_id,
        channel=ctx.channel,
        tool=tool,
        outcome=outcome,
        decision=decision,
        args=args,
        reason=reason,
        target_sub=target_sub,
        pending_action_id=pending_action_id,
        latency_ms=int((time.monotonic() - started) * 1000),
    )
    async with ctx.deps.pool.connection() as conn:
        await record(conn, event, keep_emails={p.email})


async def run_tool[I: BaseModel, O: BaseModel](
    ctx: ToolContext, spec: ToolSpec[I, O], raw_args: Mapping[str, Any]
) -> O:
    started = time.monotonic()
    try:
        args = spec.input_model.model_validate(dict(raw_args))
    except ValidationError as exc:
        await _audit(ctx, spec.name, "rejected", started=started, reason="invalid input")
        raise ToolInputError(_describe(exc)) from None
    dumped = args.model_dump(mode="json")

    if spec.precheck is not None:
        try:
            early = await spec.precheck(ctx, args)
        except ToolInputError as exc:
            await _audit(ctx, spec.name, "rejected", started=started, args=dumped, reason=str(exc))
            raise
        except ToolDenied as exc:  # e.g. a rate limit
            await _audit(
                ctx,
                spec.name,
                "denied",
                started=started,
                decision="deny",
                args=dumped,
                reason=exc.reason,
            )
            raise
        if early is not None:
            await _audit(
                ctx, spec.name, "allowed", started=started, args=dumped, reason="no change needed"
            )
            return early

    call = await spec.to_call(ctx, args)
    decision = decide(ctx.principal, call)
    label = _label(decision)
    target = call.target_sub if call.target_sub != ctx.principal.sub else None

    if isinstance(decision, Deny):
        await _audit(
            ctx,
            spec.name,
            "denied",
            started=started,
            decision=label,
            args=dumped,
            reason=decision.reason,
            target_sub=target,
        )
        raise ToolDenied(decision.reason)

    if isinstance(decision, Allow):
        try:
            result = await spec.run(ctx, args)
        except ToolInputError as exc:
            await _audit(
                ctx,
                spec.name,
                "failed",
                started=started,
                decision=label,
                args=dumped,
                reason=str(exc),
                target_sub=target,
            )
            raise
        except Exception:
            await _audit(
                ctx,
                spec.name,
                "failed",
                started=started,
                decision=label,
                args=dumped,
                reason="internal error",
                target_sub=target,
            )
            raise
        await _audit(
            ctx,
            spec.name,
            "executed",
            started=started,
            decision=label,
            args=dumped,
            target_sub=target,
        )
        return result

    if spec.pending_result is None:
        raise RuntimeError(f"{spec.name} needs a pending_result to support {label}")
    required = await required_for(decision, ctx.principal, ctx.deps.identity)
    async with ctx.deps.pool.connection() as conn:
        action, _nonce = await create_pending(  # the nonce goes to the outbox, never the model
            conn,
            requester=ctx.principal,
            tool=spec.name,
            args=dumped,
            required=required,
            now=ctx.deps.clock(),
        )
    await _audit(
        ctx,
        spec.name,
        "pending",
        started=started,
        decision=label,
        args=dumped,
        pending_action_id=action.id,
    )
    return spec.pending_result(action)
