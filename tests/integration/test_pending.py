import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from helpdesk.adapters.identity.fake import FakeIdentityProvider
from helpdesk.company import Company, Employee
from helpdesk.mcp_server.pending import (
    DecisionRejected,
    DecisionResult,
    PendingAction,
    RequiredApproval,
    claim_for_execution,
    create_pending,
    decide,
    expire_stale,
    load,
    mark_executed,
    required_for,
)
from helpdesk.mcp_server.policy import Approve, Confirm
from helpdesk.mcp_server.principal import Principal

Pool = AsyncConnectionPool[Any]
NOW = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
CRM = {"group": "/requestable/standard/crm-users", "justification": "Taking over Midwest accounts"}
PAYROLL = {"group": "/requestable/sensitive/payroll", "justification": "Covering for payroll lead"}


def _principal(e: Employee) -> Principal:
    return Principal(e.sub, e.email, e.name, e.groups, "test")


@dataclass
class PendingEnv:
    pool: Pool
    owner_pool: Pool
    identity: FakeIdentityProvider
    company: Company

    def who(self, persona: str) -> Principal:
        return _principal(self.company.persona(persona))

    @property
    def second_it_approver(self) -> Principal:
        e = next(
            e
            for e in self.company.employees
            if "/roles/it-approvers" in e.groups and e.persona is None
        )
        return _principal(e)

    async def create(
        self, requester: Principal, decision: Confirm | Approve, args: dict[str, Any] | None = None
    ) -> tuple[PendingAction, str]:
        required = await required_for(decision, requester, self.identity)
        async with self.pool.connection() as conn:
            return await create_pending(
                conn,
                requester=requester,
                tool="request_group_access",
                args=args or CRM,
                required=required,
                now=NOW,
            )

    async def decide(
        self,
        action_id: UUID,
        nonce: str,
        approver: Principal,
        *,
        approve: bool = True,
        now: datetime = NOW,
    ) -> DecisionResult:
        async with self.pool.connection() as conn:
            return await decide(
                conn,
                action_id=action_id,
                nonce=nonce,
                approver=approver,
                approve=approve,
                now=now,
                identity=self.identity,
            )


@pytest.fixture
def env(mcp_pool: Pool, owner_pool: Pool, company: Company) -> PendingEnv:
    return PendingEnv(mcp_pool, owner_pool, FakeIdentityProvider(company), company)


async def test_manager_approval_flow(env: PendingEnv) -> None:
    action, nonce = await env.create(env.who("rep.sales"), Approve(("manager",)))
    assert action.status == "pending"
    assert action.required == (RequiredApproval("manager", env.who("manager.sales").sub),)
    assert action.expires_at == NOW + timedelta(hours=24)
    assert await env.decide(action.id, nonce, env.who("manager.sales")) == "ready"
    loaded = await _load(env, action.id)
    assert loaded is not None and loaded.status == "approved"


async def test_sensitive_needs_manager_and_it(env: PendingEnv) -> None:
    action, nonce = await env.create(env.who("rep.sales"), Approve(("manager", "it")), PAYROLL)
    assert await env.decide(action.id, nonce, env.who("manager.sales")) == "recorded"
    assert await env.decide(action.id, nonce, env.who("tech.it")) == "ready"


@pytest.mark.parametrize(
    ("clicker", "reason"),
    [
        ("rep.sales", "own request"),
        ("intern.ops", "not an approver"),
        ("tech.it", "not an approver"),
    ],
)
async def test_rejects_wrong_approver(env: PendingEnv, clicker: str, reason: str) -> None:
    action, nonce = await env.create(env.who("rep.sales"), Approve(("manager",)))
    with pytest.raises(DecisionRejected, match=reason):
        await env.decide(action.id, nonce, env.who(clicker))


async def test_rejects_bad_nonce(env: PendingEnv) -> None:
    action, _ = await env.create(env.who("rep.sales"), Approve(("manager",)))
    with pytest.raises(DecisionRejected, match="nonce"):
        await env.decide(action.id, "guessed-nonce", env.who("manager.sales"))


async def test_reused_click_is_rejected(env: PendingEnv) -> None:
    action, nonce = await env.create(env.who("rep.sales"), Approve(("manager",)))
    assert await env.decide(action.id, nonce, env.who("manager.sales")) == "ready"
    with pytest.raises(DecisionRejected, match="not pending"):
        await env.decide(action.id, nonce, env.who("manager.sales"))


async def test_unknown_action(env: PendingEnv) -> None:
    with pytest.raises(DecisionRejected, match="unknown action"):
        await env.decide(uuid4(), "x", env.who("manager.sales"))


async def test_it_cannot_approve_own_request(env: PendingEnv) -> None:
    tech = env.who("tech.it")
    action, nonce = await env.create(tech, Approve(("manager", "it")), PAYROLL)
    tech_manager = env.company.by_sub(env.company.persona("tech.it").manager_sub or "")
    assert tech_manager is not None
    assert await env.decide(action.id, nonce, _principal(tech_manager)) == "recorded"
    with pytest.raises(DecisionRejected, match="own request"):
        await env.decide(action.id, nonce, tech)


async def test_one_person_cannot_fill_two_steps(env: PendingEnv, company: Company) -> None:
    ceo = next(e for e in company.employees if e.manager_sub is None)
    action, nonce = await env.create(_principal(ceo), Approve(("manager", "it")), PAYROLL)
    assert [r.kind for r in action.required] == ["it", "it"]  # no manager: IT twice
    assert await env.decide(action.id, nonce, env.who("tech.it")) == "recorded"
    with pytest.raises(DecisionRejected, match="already decided"):
        await env.decide(action.id, nonce, env.who("tech.it"))
    assert await env.decide(action.id, nonce, env.second_it_approver) == "ready"


async def test_confirm_only_by_requester(env: PendingEnv) -> None:
    intern = env.who("intern.ops")
    action, nonce = await env.create(intern, Confirm(), {"email": None})
    assert action.required == (RequiredApproval("self", intern.sub),)
    with pytest.raises(DecisionRejected, match="not an approver"):
        await env.decide(action.id, nonce, env.who("tech.it"))
    assert await env.decide(action.id, nonce, intern) == "ready"


async def test_no_manager_routes_to_it(env: PendingEnv, company: Company) -> None:
    ceo = next(e for e in company.employees if e.manager_sub is None)
    action, _ = await env.create(_principal(ceo), Approve(("manager",)))
    assert action.required == (RequiredApproval("it", None),)


async def test_current_manager_is_checked_at_decision_time(env: PendingEnv) -> None:
    rep = env.who("rep.sales")
    action, nonce = await env.create(rep, Approve(("manager",)))
    env.identity.set_manager(rep.sub, env.who("exec.cfo").sub)  # a reorg after the request
    with pytest.raises(DecisionRejected, match="not an approver"):
        await env.decide(action.id, nonce, env.who("manager.sales"))
    assert await env.decide(action.id, nonce, env.who("exec.cfo")) == "ready"


async def test_expired_click_is_rejected_and_recorded(env: PendingEnv) -> None:
    action, nonce = await env.create(env.who("rep.sales"), Approve(("manager",)))
    later = NOW + timedelta(hours=25)
    with pytest.raises(DecisionRejected, match="expired"):
        await env.decide(action.id, nonce, env.who("manager.sales"), now=later)
    loaded = await _load(env, action.id)
    assert loaded is not None and loaded.status == "expired"


async def test_expire_stale(env: PendingEnv) -> None:
    action, _ = await env.create(env.who("rep.sales"), Approve(("manager",)))
    async with env.pool.connection() as conn:
        assert await expire_stale(conn, now=NOW + timedelta(hours=1)) >= 0
        loaded = await load(conn, action.id)
        assert loaded is not None and loaded.status == "pending"
        assert await expire_stale(conn, now=NOW + timedelta(hours=25)) >= 1
        loaded = await load(conn, action.id)
        assert loaded is not None and loaded.status == "expired"


async def test_deny_short_circuits(env: PendingEnv) -> None:
    action, nonce = await env.create(env.who("rep.sales"), Approve(("manager", "it")), PAYROLL)
    assert await env.decide(action.id, nonce, env.who("manager.sales"), approve=False) == "denied"
    with pytest.raises(DecisionRejected, match="not pending"):
        await env.decide(action.id, nonce, env.who("tech.it"))


async def test_concurrent_final_approvals_ready_once(env: PendingEnv, db: Any) -> None:
    """Two IT approvers click the last step at the same moment, on separate connections.

    Each click gets its own connection up front, so the two transactions really overlap; with a
    shared pool of one connection they'd run one after the other and the test would prove nothing.
    """
    action, nonce = await env.create(env.who("rep.sales"), Approve(("manager", "it")), PAYROLL)
    assert await env.decide(action.id, nonce, env.who("manager.sales")) == "recorded"
    conns = [await psycopg.AsyncConnection.connect(db.mcp_dsn, autocommit=True) for _ in range(2)]
    try:
        results = await asyncio.gather(
            *(
                decide(
                    conn,
                    action_id=action.id,
                    nonce=nonce,
                    approver=approver,
                    approve=True,
                    now=NOW,
                    identity=env.identity,
                )
                for conn, approver in zip(
                    conns, (env.who("tech.it"), env.second_it_approver), strict=True
                )
            ),
            return_exceptions=True,
        )
    finally:
        for conn in conns:
            await conn.close()
    assert [r for r in results if r == "ready"] == ["ready"]
    assert sum(isinstance(r, DecisionRejected) for r in results) == 1


async def test_mark_executed_only_once(env: PendingEnv) -> None:
    action, nonce = await env.create(env.who("rep.sales"), Approve(("manager",)))
    await env.decide(action.id, nonce, env.who("manager.sales"))
    async with env.pool.connection() as conn:
        assert await mark_executed(conn, action.id, ok=True, result={"added": True}) is False
        assert await claim_for_execution(conn, action.id, now=NOW) is not None
        assert await mark_executed(conn, action.id, ok=True, result={"added": True}) is True
        assert await mark_executed(conn, action.id, ok=True, result={"added": True}) is False
        loaded = await load(conn, action.id)
    assert loaded is not None and loaded.status == "executed"


async def test_outbox_has_nonce_but_table_has_only_its_hash(env: PendingEnv) -> None:
    action, nonce = await env.create(env.who("rep.sales"), Approve(("manager",)))
    async with env.owner_pool.connection() as conn:
        cur = conn.cursor(row_factory=dict_row)
        await cur.execute("SELECT * FROM ops.pending_actions WHERE id = %s", (action.id,))
        row = await cur.fetchone()
        await cur.execute(
            "SELECT payload FROM ops.outbox WHERE payload->>'action_id' = %s", (str(action.id),)
        )
        outbox = await cur.fetchone()
    assert row is not None and outbox is not None
    assert nonce not in str(row.values())
    payload = outbox["payload"]
    assert payload["nonce"] == nonce
    assert payload["kind"] == "approval_requested"
    assert payload["required"] == [
        {"kind": "manager", "approver_sub": env.who("manager.sales").sub}
    ]
    assert payload["args"] == CRM


async def test_mcp_role_cannot_read_the_outbox(env: PendingEnv) -> None:
    from psycopg import errors

    async with env.pool.connection() as conn:
        with pytest.raises(errors.InsufficientPrivilege):
            await conn.execute("SELECT payload FROM ops.outbox")


async def _load(env: PendingEnv, action_id: UUID) -> PendingAction | None:
    async with env.pool.connection() as conn:
        return await load(conn, action_id)
