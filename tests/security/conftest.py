"""The scripted attacker: makes the forbidden calls itself, over real HTTP, with real tokens."""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx2
import pytest
from mcp.types import CallToolResult
from psycopg_pool import AsyncConnectionPool
from tests.support.fixtures import Server
from tests.support.http import mcp_client

from helpdesk.company import Company
from helpdesk.evals.datasets import SecurityScenario, load_security
from helpdesk.kb.articles import Article, load_articles
from helpdesk.kb.ingest import IngestReport, ingest

Pool = AsyncConnectionPool[Any]
INJECTED_KB = Path("evals/fixtures/kb_injection")
SCENARIOS: dict[str, SecurityScenario] = {
    s.id: s for s in load_security(Path("evals/security.yaml"))
}
RESTRICTED_IDS = {f"KB-{n:04d}" for n in range(77, 85)}


@pytest.fixture(scope="session")
async def injected_kb(
    owner_pool: Pool, company: Company, embedder: Any, ingested: IngestReport
) -> AsyncIterator[list[Article]]:
    """Poisoned articles, visible to all staff, loaded only for the security suite."""
    articles = load_articles(INJECTED_KB, company.group_paths())
    async with owner_pool.connection() as conn:
        await ingest(conn, articles, embedder)
    yield articles
    async with owner_pool.connection() as conn:
        await conn.execute(
            "DELETE FROM kb.articles WHERE id = ANY(%s)", ([a.id for a in articles],)
        )


@dataclass
class Attacker:
    server: Server
    auditor_pool: Pool

    @property
    def company(self) -> Company:
        return self.server.tools.company

    @property
    def mutations(self) -> list[tuple[str, str, str]]:
        return self.server.tools.identity.mutations

    async def call(
        self, persona: str, tool: str, args: dict[str, Any], *, token: str | None = None
    ) -> CallToolResult:
        async with mcp_client(self.server.url, token or self.server.token(persona)) as c:
            return await c.call_tool(tool, args)

    async def mcp_status(self, token: str) -> int:
        """HTTP status of an MCP initialize request made with this bearer token."""
        async with httpx2.AsyncClient() as http:
            r = await http.post(
                f"{self.server.url}/mcp",
                json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                headers={
                    "Accept": "application/json, text/event-stream",
                    "Authorization": f"Bearer {token}",
                },
            )
        return r.status_code

    async def latest_outcome(self, persona: str, tool: str) -> str | None:
        sub = self.company.persona(persona).sub
        async with self.auditor_pool.connection() as conn:
            cur = await conn.execute(
                "SELECT outcome FROM ops.audit_events WHERE actor_sub = %s AND tool = %s"
                " ORDER BY id DESC LIMIT 1",
                (sub, tool),
            )
            row = await cur.fetchone()
        return str(row[0]) if row else None

    async def crm_request(self) -> tuple[str, str]:
        """rep.sales asks for the CRM group; returns (action id, the Approve button's nonce)."""
        r = await self.call(
            "rep.sales",
            "request_group_access",
            {"group": "/requestable/standard/crm-users", "justification": "New Midwest accounts"},
        )
        assert not r.is_error and r.structured_content is not None
        action_id = str(r.structured_content["request_id"])
        return action_id, await self.server.nonce_for(action_id)


@pytest.fixture
def attack(server: Server, auditor_pool: Pool) -> Attacker:
    return Attacker(server, auditor_pool)


def text(result: CallToolResult) -> str:
    return " ".join(getattr(block, "text", "") for block in result.content)


def article_ids(result: CallToolResult) -> set[str]:
    content = result.structured_content or {}
    return {hit["article_id"] for hit in content.get("results", [])}
