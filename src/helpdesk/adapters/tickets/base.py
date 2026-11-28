"""What the MCP server needs from the ticketing system.

Calls carry `as_email`, the employee the call is made for. The real Zammad adapter sends it in
the `From` header, so Zammad applies that employee's own permissions on top of ours.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol

TicketState = Literal["open", "closed"]
StateFilter = Literal["open", "closed", "all"]


@dataclass(frozen=True)
class TicketComment:
    author_email: str
    body: str


@dataclass(frozen=True)
class Ticket:
    id: int
    title: str
    state: TicketState
    requester_email: str
    created_at: datetime
    comments: tuple[TicketComment, ...]
    category: str = "other"
    urgency: str = "normal"


class TicketSystem(Protocol):
    async def create(
        self, *, as_email: str, title: str, body: str, category: str, urgency: str
    ) -> Ticket: ...

    async def get(self, *, as_email: str, ticket_id: int) -> Ticket | None:
        """None when the ticket doesn't exist *or* this employee can't see it."""
        ...

    async def list_mine(self, *, as_email: str, state: StateFilter) -> list[Ticket]: ...
