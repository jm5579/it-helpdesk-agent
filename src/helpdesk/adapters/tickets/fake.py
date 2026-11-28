"""An in-memory ticketing system with Zammad's visibility rule: requester or IT staff."""

from collections.abc import Callable, Collection
from datetime import UTC, datetime

from helpdesk.adapters.tickets.base import StateFilter, Ticket, TicketComment


class FakeTicketSystem:
    def __init__(
        self,
        it_staff_emails: Collection[str],
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._it_staff = {e.lower() for e in it_staff_emails}
        self._clock = clock
        self._tickets: dict[int, Ticket] = {}
        self._next_id = 1001

    def add(self, ticket: Ticket) -> Ticket:
        """Store a prepared ticket (test fixtures, e.g. one with an injected comment)."""
        self._tickets[ticket.id] = ticket
        self._next_id = max(self._next_id, ticket.id + 1)
        return ticket

    def _visible(self, ticket: Ticket, email: str) -> bool:
        return ticket.requester_email == email or email in self._it_staff

    async def create(
        self, *, as_email: str, title: str, body: str, category: str, urgency: str
    ) -> Ticket:
        email = as_email.strip().lower()
        ticket = Ticket(
            id=self._next_id,
            title=title,
            state="open",
            requester_email=email,
            created_at=self._clock(),
            comments=(TicketComment(email, body),),
            category=category,
            urgency=urgency,
        )
        return self.add(ticket)

    async def get(self, *, as_email: str, ticket_id: int) -> Ticket | None:
        ticket = self._tickets.get(ticket_id)
        if ticket is None or not self._visible(ticket, as_email.strip().lower()):
            return None
        return ticket

    async def list_mine(self, *, as_email: str, state: StateFilter) -> list[Ticket]:
        email = as_email.strip().lower()
        return sorted(
            (
                t
                for t in self._tickets.values()
                if t.requester_email == email and state in ("all", t.state)
            ),
            key=lambda t: t.id,
        )
