"""reset_password: email the employee a reset link, after they click Confirm in Slack."""

from datetime import timedelta
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr

from helpdesk.mcp_server.pending import PendingAction
from helpdesk.mcp_server.pipeline import ToolContext, ToolDenied, ToolSpec
from helpdesk.mcp_server.policy import ToolCall
from helpdesk.mcp_server.ratelimit import check_and_record
from helpdesk.mcp_server.tools.common import STRICT

LIMIT = 3
WINDOW = timedelta(hours=1)
RATE_LIMITED = (
    "Too many password reset requests. Try again in an hour or call the helpdesk at extension 4357."
)


class ResetPasswordInput(BaseModel):
    model_config = STRICT
    email: EmailStr | None = None


class ResetPasswordResult(BaseModel):
    status: Literal["pending_confirmation", "reset_email_sent"]
    request_id: UUID | None = None


def _for_self(ctx: ToolContext, args: ResetPasswordInput) -> bool:
    return args.email is None or args.email.lower() == ctx.principal.email


async def _precheck(ctx: ToolContext, args: ResetPasswordInput) -> ResetPasswordResult | None:
    if not _for_self(ctx, args):
        return None  # policy denies resets for someone else
    async with ctx.deps.pool.connection() as conn:
        allowed = await check_and_record(
            conn,
            sub=ctx.principal.sub,
            tool="reset_password",
            limit=LIMIT,
            window=WINDOW,
            now=ctx.deps.clock(),
        )
    if not allowed:
        raise ToolDenied(RATE_LIMITED)
    return None


async def _to_call(ctx: ToolContext, args: ResetPasswordInput) -> ToolCall:
    if _for_self(ctx, args):
        return ToolCall("reset_password")
    assert args.email is not None  # noqa: S101 - narrowed by _for_self
    user = await ctx.deps.identity.find_by_email(args.email)
    return ToolCall("reset_password", target_sub=user.sub if user else f"unknown:{args.email}")


async def _run(ctx: ToolContext, args: ResetPasswordInput) -> ResetPasswordResult:
    """Runs only after the employee confirms."""
    await ctx.deps.identity.send_password_reset(ctx.principal.sub)
    return ResetPasswordResult(status="reset_email_sent")


def _pending(action: PendingAction) -> ResetPasswordResult:
    return ResetPasswordResult(status="pending_confirmation", request_id=action.id)


SPEC = ToolSpec(
    name="reset_password",
    description=(
        "Send the signed-in employee a password reset link by email. They must click Confirm "
        "in Slack first. Resets for someone else are handled by IT, not this tool."
    ),
    input_model=ResetPasswordInput,
    to_call=_to_call,
    run=_run,
    precheck=_precheck,
    pending_result=_pending,
)
