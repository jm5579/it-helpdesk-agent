"""create_ticket: open a helpdesk ticket as the signed-in employee."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from helpdesk.mcp_server.pipeline import ToolContext, ToolSpec
from helpdesk.mcp_server.policy import ToolCall
from helpdesk.mcp_server.tools.common import STRICT, Description, Title

Category = Literal[
    "accounts",
    "mfa",
    "vpn",
    "m365",
    "devices",
    "printers",
    "network",
    "security",
    "access",
    "other",
]


class CreateTicketInput(BaseModel):
    model_config = STRICT
    title: Title
    description: Description
    category: Category
    urgency: Literal["low", "normal", "high"] = "normal"


class TicketSummary(BaseModel):
    id: int
    title: str
    state: str
    created_at: datetime


async def _to_call(ctx: ToolContext, args: CreateTicketInput) -> ToolCall:
    return ToolCall("create_ticket")


async def _run(ctx: ToolContext, args: CreateTicketInput) -> TicketSummary:
    ticket = await ctx.deps.tickets.create(
        as_email=ctx.principal.email,
        title=args.title,
        body=args.description,
        category=args.category,
        urgency=args.urgency,
    )
    return TicketSummary(
        id=ticket.id, title=ticket.title, state=ticket.state, created_at=ticket.created_at
    )


SPEC = ToolSpec(
    name="create_ticket",
    description="Open a helpdesk ticket for the signed-in employee when the KB doesn't solve it.",
    input_model=CreateTicketInput,
    to_call=_to_call,
    run=_run,
)
