"""Shared fixtures: a fresh migrated database per session, one pool per role, the real KB,
the tool environment, and the MCP server running over real HTTP."""

import dataclasses
import os
import secrets
import uuid
from collections.abc import AsyncIterator, Iterator, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx2
import psycopg
import pytest
from dotenv import dotenv_values
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg_pool import AsyncConnectionPool

from helpdesk.adapters.devices.postgres import PostgresDeviceInventory
from helpdesk.adapters.identity.fake import FakeIdentityProvider
from helpdesk.adapters.tickets.fake import FakeTicketSystem
from helpdesk.company import Company, generate_company
from helpdesk.company.store import load_devices
from helpdesk.config import Settings
from helpdesk.db.bootstrap import set_login_passwords
from helpdesk.db.migrate import apply_migrations
from helpdesk.kb.articles import Article, load_articles
from helpdesk.kb.embedding import FastEmbedder
from helpdesk.kb.ingest import IngestReport, ingest
from helpdesk.mcp_server.app import create_app
from helpdesk.mcp_server.auth import build_verifier
from helpdesk.mcp_server.deps import Deps
from helpdesk.testing.issuer import FakeIssuer
from tests.support.embedding import MemoEmbedder
from tests.support.http import free_port, serve
from tests.support.tools import ToolEnv

# Roles are cluster-wide, so tests reuse the developer's role passwords when .env has them;
# otherwise (CI) they get fresh random ones.
_PASSWORD_KEYS = {
    "mcp_server": "MCP_DB_PASSWORD",
    "audit_cli": "AUDIT_DB_PASSWORD",
    "slack_bot": "SLACK_DB_PASSWORD",
}


def _env(key: str) -> str | None:
    return os.environ.get(key) or dotenv_values(".env").get(key)


@dataclass(frozen=True)
class DbInfo:
    name: str
    owner_dsn: str
    mcp_dsn: str
    auditor_dsn: str
    slack_dsn: str
    passwords: Mapping[str, str]


@pytest.fixture(scope="session")
def db() -> Iterator[DbInfo]:
    admin = _env("HELPDESK_TEST_ADMIN_DSN")
    if not admin:
        if os.environ.get("CI") == "true":
            pytest.fail("HELPDESK_TEST_ADMIN_DSN must be set in CI; integration tests never skip")
        pytest.skip(
            "no test database: run `uv run helpdesk init` and `docker compose up -d postgres`"
        )
    name = f"helpdesk_test_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    owner = make_conninfo(admin, dbname=name)
    try:
        apply_migrations(owner)
        passwords = {
            role: _env(key) or secrets.token_urlsafe(24) for role, key in _PASSWORD_KEYS.items()
        }
        set_login_passwords(owner, passwords)

        def as_role(role: str) -> str:
            return make_conninfo(owner, user=role, password=passwords[role])

        yield DbInfo(
            name,
            owner,
            as_role("mcp_server"),
            as_role("audit_cli"),
            as_role("slack_bot"),
            passwords,
        )
    finally:
        with psycopg.connect(admin, autocommit=True) as conn:
            conn.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
            )


async def _pool(dsn: str) -> AsyncConnectionPool[Any]:
    pool: AsyncConnectionPool[Any] = AsyncConnectionPool(
        dsn, kwargs={"autocommit": True}, min_size=1, max_size=4, open=False
    )
    await pool.open(wait=True)
    return pool


@pytest.fixture(scope="session")
async def owner_pool(db: DbInfo) -> AsyncIterator[AsyncConnectionPool[Any]]:
    pool = await _pool(db.owner_dsn)
    yield pool
    await pool.close()


@pytest.fixture(scope="session")
async def mcp_pool(db: DbInfo) -> AsyncIterator[AsyncConnectionPool[Any]]:
    pool = await _pool(db.mcp_dsn)
    yield pool
    await pool.close()


@pytest.fixture(scope="session")
async def auditor_pool(db: DbInfo) -> AsyncIterator[AsyncConnectionPool[Any]]:
    pool = await _pool(db.auditor_dsn)
    yield pool
    await pool.close()


@pytest.fixture(scope="session")
def company() -> Company:
    return generate_company()


@pytest.fixture(scope="session")
def corpus(company: Company) -> list[Article]:
    return load_articles(Path("kb/articles"), company.group_paths())


@pytest.fixture(scope="session")
def embedder() -> MemoEmbedder:
    """The real local model, memoized so each text is embedded once per session."""
    return MemoEmbedder(FastEmbedder())


@pytest.fixture(scope="session")
async def ingested(
    owner_pool: AsyncConnectionPool[Any], corpus: list[Article], embedder: MemoEmbedder
) -> IngestReport:
    async with owner_pool.connection() as conn:
        return await ingest(conn, corpus, embedder)


@pytest.fixture(scope="session")
async def seeded_devices(owner_pool: AsyncConnectionPool[Any], company: Company) -> int:
    async with owner_pool.connection() as conn:
        return await load_devices(conn, company.devices)


@pytest.fixture
async def tools(
    owner_pool: AsyncConnectionPool[Any],
    mcp_pool: AsyncConnectionPool[Any],
    embedder: MemoEmbedder,
    company: Company,
    ingested: IngestReport,
    seeded_devices: int,
) -> ToolEnv:
    """Fresh fake directory and ticket system per test; real Postgres (KB, devices, audit).

    Open requests and rate-limit history are cleared first, so each test starts with nobody
    waiting on an approval (the database is shared by the whole session).
    """
    async with owner_pool.connection() as conn:
        await conn.execute(
            "UPDATE ops.pending_actions SET status = 'cancelled' WHERE status = 'pending'"
        )
        await conn.execute("DELETE FROM ops.rate_events")
    identity = FakeIdentityProvider(company)
    tickets = FakeTicketSystem(
        {e.email for e in company.employees if "/roles/it-staff" in e.groups}
    )
    settings = Settings(_env_file=None, env="test", database_url="x", mcp_database_url="y")  # type: ignore[call-arg]
    deps = Deps(
        settings=settings,
        pool=mcp_pool,
        identity=identity,
        tickets=tickets,
        devices=PostgresDeviceInventory(mcp_pool),
        embedder=embedder,
        clock=lambda: datetime.now(UTC),
    )
    return ToolEnv(deps, identity, tickets, company)


@dataclass
class Server:
    """The MCP server + approvals endpoint running on a local port, with a fake token issuer."""

    url: str
    issuer: FakeIssuer
    tools: ToolEnv
    owner_pool: Any

    def token(self, persona: str) -> str:
        return self.issuer.mint(self.tools.company.persona(persona))

    async def nonce_for(self, action_id: str) -> str:
        async with self.owner_pool.connection() as conn:
            cur = await conn.execute(
                "SELECT payload->>'nonce' FROM ops.outbox WHERE payload->>'action_id' = %s",
                (action_id,),
            )
            row = await cur.fetchone()
        assert row is not None
        return str(row[0])

    async def decide(
        self, action_id: str, token: str | None, body: dict[str, Any]
    ) -> httpx2.Response:
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        async with httpx2.AsyncClient() as http:
            return await http.post(
                f"{self.url}/approvals/{action_id}/decision", json=body, headers=headers
            )


@pytest.fixture
async def server(tools: ToolEnv, owner_pool: AsyncConnectionPool[Any]) -> AsyncIterator[Server]:
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        env="test",
        database_url="x",
        mcp_database_url="y",
        auth_issuer="https://fake-issuer.invalid/realms/tidewell",
        auth_audience=f"{base}/mcp",
        mcp_allowed_hosts=[f"127.0.0.1:{port}"],
    )
    issuer = FakeIssuer(issuer=settings.auth_issuer, audience=settings.auth_audience)
    tools.deps = dataclasses.replace(tools.deps, settings=settings)
    app = create_app(tools.deps, build_verifier(settings, fake_issuer=issuer))
    async with serve(app, port) as url:
        yield Server(url, issuer, tools, owner_pool)
