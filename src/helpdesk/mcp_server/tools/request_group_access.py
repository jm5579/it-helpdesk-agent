"""request_group_access: ask to join a group. Never immediate: the manager and/or IT approve."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr

from helpdesk.mcp_server.pending import PendingAction
from helpdesk.mcp_server.pipeline import ToolContext, ToolInputError, ToolSpec
from helpdesk.mcp_server.policy import ToolCall
from helpdesk.mcp_server.tools.common import STRICT, GroupPath, Justification


class RequestGroupAccessInput(BaseModel):
    model_config = STRICT
    group: GroupPath
    justification: Justification
    for_email: EmailStr | None = None


class AccessRequestResult(BaseModel):
    status: Literal["already_member", "pending_approval", "added"]
    request_id: UUID | None = None
    waiting_for: list[Literal["manager", "it"]] = []


def _for_self(ctx: ToolContext, args: RequestGroupAccessInput) -> bool:
    return args.for_email is None or args.for_email.lower() == ctx.principal.email


async def _precheck(ctx: ToolContext, args: RequestGroupAccessInput) -> AccessRequestResult | None:
    if not _for_self(ctx, args):
        return None  # policy denies requests for someone else
    if not await ctx.deps.identity.group_exists(args.group):
        raise ToolInputError(f"No group named {args.group!r}.")
    me = await ctx.deps.identity.get_user(ctx.principal.sub)
    if me is not None and args.group in me.groups:
        return AccessRequestResult(status="already_member")
    return None


async def _to_call(ctx: ToolContext, args: RequestGroupAccessInput) -> ToolCall:
    target = None
    if not _for_self(ctx, args):
        assert args.for_email is not None  # noqa: S101 - narrowed by _for_self
        user = await ctx.deps.identity.find_by_email(args.for_email)
        target = user.sub if user else f"unknown:{args.for_email}"
    return ToolCall("request_group_access", target_sub=target, group_path=args.group)


async def _run(ctx: ToolContext, args: RequestGroupAccessInput) -> AccessRequestResult:
    """Runs only after approval, as the requester, with the stored arguments."""
    await ctx.deps.identity.add_to_group(ctx.principal.sub, args.group)
    return AccessRequestResult(status="added")


def _pending(action: PendingAction) -> AccessRequestResult:
    return AccessRequestResult(
        status="pending_approval",
        request_id=action.id,
        waiting_for=[r.kind for r in action.required if r.kind != "self"],
    )


SPEC = ToolSpec(
    name="request_group_access",
    description=(
        "Request membership of a group or app licence for the signed-in employee, e.g. "
        "/requestable/standard/crm-users. Standard groups need the manager's approval in Slack, "
        "sensitive groups need the manager and IT. Privileged groups can't be requested."
    ),
    input_model=RequestGroupAccessInput,
    to_call=_to_call,
    run=_run,
    precheck=_precheck,
    pending_result=_pending,
)
