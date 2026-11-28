"""A ready-made tool environment for calling tools as a persona, plus audit-log lookups."""

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid4

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from helpdesk.adapters.identity.fake import FakeIdentityProvider
from helpdesk.adapters.tickets.fake import FakeTicketSystem
from helpdesk.company import Company
from helpdesk.mcp_server.deps import Deps
from helpdesk.mcp_server.pipeline import ToolContext, run_tool
from helpdesk.mcp_server.principal import Principal
from helpdesk.mcp_server.tools import SPECS


@dataclass
class ToolEnv:
    deps: Deps
    identity: FakeIdentityProvider
    tickets: FakeTicketSystem
    company: Company
    request_ids: list[UUID] = field(default_factory=list)

    def principal(self, persona: str) -> Principal:
        e = self.company.persona(persona)
        return Principal(e.sub, e.email, e.name, e.groups, "test")

    def ctx(self, persona: str) -> ToolContext:
        request_id = uuid4()
        self.request_ids.append(request_id)
        return ToolContext(self.principal(persona), self.deps, request_id, "mcp")

    async def call(self, persona: str, tool: str, args: dict[str, Any]) -> Any:
        return await run_tool(self.ctx(persona), SPECS[tool], args)

    @property
    def last_request_id(self) -> UUID:
        return self.request_ids[-1]


async def audit_rows(
    auditor_pool: AsyncConnectionPool[Any], request_id: UUID
) -> list[dict[str, Any]]:
    async with auditor_pool.connection() as conn:
        cur = conn.cursor(row_factory=dict_row)
        await cur.execute(
            "SELECT * FROM ops.audit_events WHERE request_id = %s ORDER BY id", (request_id,)
        )
        return await cur.fetchall()
