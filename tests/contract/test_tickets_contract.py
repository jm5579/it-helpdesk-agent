from helpdesk.adapters.tickets.base import TicketSystem

INTERN = "intern.ops@tidewell.example"
REP = "rep.sales@tidewell.example"
TECH = "tech.it@tidewell.example"


async def test_create_then_get(tickets: TicketSystem) -> None:
    t = await tickets.create(
        as_email=INTERN,
        title="Printer jam",
        body="3rd floor",
        category="printers",
        urgency="normal",
    )
    got = await tickets.get(as_email=INTERN, ticket_id=t.id)
    assert got is not None
    assert (got.title, got.state, got.requester_email) == ("Printer jam", "open", INTERN)
    assert [c.body for c in got.comments] == ["3rd floor"]


async def test_tickets_visible_to_requester_and_it_only(tickets: TicketSystem) -> None:
    t = await tickets.create(
        as_email=INTERN,
        title="Printer jam",
        body="3rd floor",
        category="printers",
        urgency="normal",
    )
    assert await tickets.get(as_email=REP, ticket_id=t.id) is None
    assert await tickets.get(as_email=TECH, ticket_id=t.id) is not None


async def test_fake_tickets_match_email_case_insensitively(tickets: TicketSystem) -> None:
    t = await tickets.create(
        as_email="Intern.Ops@Tidewell.Example",
        title="Monitor flickers",
        body="desk 4",
        category="devices",
        urgency="low",
    )
    assert t.requester_email == INTERN
    assert await tickets.get(as_email=INTERN, ticket_id=t.id) is not None
    assert [
        x.id for x in await tickets.list_mine(as_email="INTERN.OPS@tidewell.example", state="all")
    ] == [t.id]


async def test_list_mine_only_lists_my_tickets(tickets: TicketSystem) -> None:
    mine = await tickets.create(
        as_email=REP, title="VPN slow", body="home", category="vpn", urgency="normal"
    )
    await tickets.create(
        as_email=INTERN, title="Badge", body="lost", category="other", urgency="normal"
    )
    assert [t.id for t in await tickets.list_mine(as_email=REP, state="open")] == [mine.id]
    assert await tickets.list_mine(as_email=REP, state="closed") == []


async def test_unknown_ticket_is_none(tickets: TicketSystem) -> None:
    assert await tickets.get(as_email=TECH, ticket_id=999_999) is None
