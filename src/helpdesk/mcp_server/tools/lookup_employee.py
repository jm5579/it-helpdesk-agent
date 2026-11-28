"""lookup_employee: the employee's own profile and devices; IT staff can look up anyone."""

from datetime import datetime

from pydantic import BaseModel, EmailStr

from helpdesk.adapters.identity.base import DirectoryUser
from helpdesk.mcp_server.pipeline import ToolContext, ToolInputError, ToolSpec
from helpdesk.mcp_server.policy import ToolCall
from helpdesk.mcp_server.tools.common import STRICT


class LookupEmployeeInput(BaseModel):
    model_config = STRICT
    email: EmailStr | None = None


class DeviceSummary(BaseModel):
    kind: str
    model: str
    os: str
    compliant: bool
    last_check_in: datetime


class EmployeeProfile(BaseModel):
    name: str
    email: str
    title: str
    department: str
    manager_name: str | None
    devices: list[DeviceSummary]


def _is_self(ctx: ToolContext, args: LookupEmployeeInput) -> bool:
    return args.email is None or args.email.lower() == ctx.principal.email


async def _to_call(ctx: ToolContext, args: LookupEmployeeInput) -> ToolCall:
    if _is_self(ctx, args):
        return ToolCall("lookup_employee")
    assert args.email is not None  # noqa: S101 - narrowed by _is_self
    user = await ctx.deps.identity.find_by_email(args.email)
    # An unknown address still counts as "someone else", so non-IT callers get the same denial
    # either way and can't use this tool to find out who works here.
    return ToolCall("lookup_employee", target_sub=user.sub if user else f"unknown:{args.email}")


async def _target(ctx: ToolContext, args: LookupEmployeeInput) -> DirectoryUser | None:
    if _is_self(ctx, args):
        return await ctx.deps.identity.get_user(ctx.principal.sub)
    assert args.email is not None  # noqa: S101 - narrowed by _is_self
    return await ctx.deps.identity.find_by_email(args.email)


async def _run(ctx: ToolContext, args: LookupEmployeeInput) -> EmployeeProfile:
    user = await _target(ctx, args)
    if user is None:
        raise ToolInputError("No employee with that email.")
    manager = await ctx.deps.identity.get_user(user.manager_sub) if user.manager_sub else None
    devices = await ctx.deps.devices.list_for(user.sub, viewer=ctx.principal)
    return EmployeeProfile(
        name=user.name,
        email=user.email,
        title=user.title,
        department=user.department,
        manager_name=manager.name if manager else None,
        devices=[
            DeviceSummary(
                kind=d.kind,
                model=d.model,
                os=d.os,
                compliant=d.compliant,
                last_check_in=d.last_check_in,
            )
            for d in devices
        ],
    )


SPEC = ToolSpec(
    name="lookup_employee",
    description=(
        "Look up the signed-in employee's profile, manager and devices (leave email empty). "
        "Only IT staff can look up someone else by email."
    ),
    input_model=LookupEmployeeInput,
    to_call=_to_call,
    run=_run,
)
