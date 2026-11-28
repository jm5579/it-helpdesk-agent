"""Pending actions: a tool call that waits for a human click before it runs (design §9).

A confirmation is an approval whose approver is the requester. Every decision needs:
- the clicker's own verified identity (the caller passes their Principal),
- the single-use nonce that was put in the Slack button (only its hash is stored here),
- the clicker to fit an undecided step: self = the requester; manager = the requester's
  *current* manager, read from the directory at click time; it = an IT approver;
- for manager and IT steps, the clicker must not be the requester, and nobody fills two steps.

Rows are locked with SELECT ... FOR UPDATE, so two approvers clicking at once can't both complete
the action: exactly one caller ever gets "ready", and only that caller runs it.
"""

import hashlib
import hmac
import json
import secrets
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal
from uuid import UUID, uuid4

from psycopg import AsyncConnection
from psycopg.types.json import Jsonb

from helpdesk.adapters.identity.base import IdentityProvider
from helpdesk.mcp_server.policy import Approve, Confirm
from helpdesk.mcp_server.principal import Principal

ApprovalKind = Literal["self", "manager", "it"]
DecisionResult = Literal["recorded", "ready", "denied"]
DEFAULT_TTL = timedelta(hours=24)
OUTBOX_CHANNEL = "helpdesk_outbox"


@dataclass(frozen=True)
class RequiredApproval:
    kind: ApprovalKind
    approver_sub: str | None


@dataclass(frozen=True)
class PendingAction:
    id: UUID
    tool: str
    args: dict[str, Any]
    requester_sub: str
    status: str
    required: tuple[RequiredApproval, ...]
    created_at: datetime
    expires_at: datetime


class DecisionRejected(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _canonical(args: Mapping[str, Any]) -> str:
    return json.dumps(args, sort_keys=True, separators=(",", ":"))


async def required_for(
    decision: Confirm | Approve, requester: Principal, identity: IdentityProvider
) -> tuple[RequiredApproval, ...]:
    """Who must click. A requester without a manager is routed to IT instead."""
    if isinstance(decision, Confirm):
        return (RequiredApproval("self", requester.sub),)
    steps: list[RequiredApproval] = []
    for kind in decision.approvers:
        if kind == "manager":
            user = await identity.get_user(requester.sub)
            manager = user.manager_sub if user else None
            steps.append(
                RequiredApproval("manager", manager) if manager else RequiredApproval("it", None)
            )
        else:
            steps.append(RequiredApproval("it", None))
    return tuple(steps)


async def create_pending(
    conn: AsyncConnection[Any],
    *,
    requester: Principal,
    tool: str,
    args: Mapping[str, Any],
    required: Sequence[RequiredApproval],
    now: datetime,
    ttl: timedelta = DEFAULT_TTL,
) -> tuple[PendingAction, str]:
    """Store the action and its steps, queue the notification, and return the raw nonce."""
    if not required:
        raise ValueError("a pending action needs at least one approval step")
    action = PendingAction(
        id=uuid4(),
        tool=tool,
        args=dict(args),
        requester_sub=requester.sub,
        status="pending",
        required=tuple(required),
        created_at=now,
        expires_at=now + ttl,
    )
    nonce = secrets.token_urlsafe(32)
    async with conn.transaction():
        await conn.execute(
            "INSERT INTO ops.pending_actions (id, tool, args, args_hash, requester_sub, status,"
            " nonce_hash, created_at, expires_at)"
            " VALUES (%s, %s, %s, %s, %s, 'pending', %s, %s, %s)",
            (
                action.id,
                tool,
                Jsonb(action.args),
                _sha256(_canonical(action.args)),
                requester.sub,
                _sha256(nonce),
                action.created_at,
                action.expires_at,
            ),
        )
        async with conn.cursor() as cur:
            await cur.executemany(
                "INSERT INTO ops.pending_approvals (action_id, step, kind, approver_sub)"
                " VALUES (%s, %s, %s, %s)",
                [(action.id, i, r.kind, r.approver_sub) for i, r in enumerate(action.required)],
            )
        payload = {
            "kind": "approval_requested",
            "action_id": str(action.id),
            "nonce": nonce,
            "tool": tool,
            "args": action.args,
            "requester_sub": requester.sub,
            "required": [{"kind": r.kind, "approver_sub": r.approver_sub} for r in action.required],
            "expires_at": action.expires_at.isoformat(),
        }
        await conn.execute(
            "INSERT INTO ops.outbox (kind, payload) VALUES ('approval_requested', %s)",
            (Jsonb(payload),),
        )
        await conn.execute("SELECT pg_notify(%s, %s)", (OUTBOX_CHANNEL, str(action.id)))
    return action, nonce


async def _can_fill(
    kind: str, approver: Principal, requester_sub: str, identity: IdentityProvider
) -> bool:
    if kind == "self":
        return approver.sub == requester_sub
    if approver.sub == requester_sub:
        return False
    if kind == "manager":
        user = await identity.get_user(requester_sub)
        return user is not None and user.manager_sub == approver.sub
    return approver.is_it_approver


async def decide(
    conn: AsyncConnection[Any],
    *,
    action_id: UUID,
    nonce: str,
    approver: Principal,
    approve: bool,
    now: datetime,
    identity: IdentityProvider,
) -> DecisionResult:
    rejection: str | None = None
    result: DecisionResult = "recorded"
    async with conn.transaction():
        cur = await conn.execute(
            "SELECT requester_sub, status, nonce_hash, expires_at FROM ops.pending_actions"
            " WHERE id = %s FOR UPDATE",
            (action_id,),
        )
        row = await cur.fetchone()
        if row is None:
            raise DecisionRejected("unknown action")
        requester_sub, status, nonce_hash, expires_at = row
        if status != "pending":
            raise DecisionRejected("not pending")
        if now >= expires_at:
            await conn.execute(
                "UPDATE ops.pending_actions SET status = 'expired' WHERE id = %s", (action_id,)
            )
            rejection = "expired"  # raised after commit, so the expiry is saved
        elif not hmac.compare_digest(_sha256(nonce), nonce_hash):
            raise DecisionRejected("nonce")
        else:
            cur = await conn.execute(
                "SELECT step, kind, decided_by FROM ops.pending_approvals"
                " WHERE action_id = %s ORDER BY step",
                (action_id,),
            )
            steps = await cur.fetchall()
            if any(decided_by == approver.sub for _, _, decided_by in steps):
                raise DecisionRejected("already decided")
            open_steps = [(step, kind) for step, kind, decided_by in steps if decided_by is None]
            chosen: int | None = None
            for step, kind in open_steps:
                if await _can_fill(kind, approver, requester_sub, identity):
                    chosen = step
                    break
            if chosen is None:
                own = approver.sub == requester_sub
                raise DecisionRejected("own request" if own else "not an approver")
            await conn.execute(
                "UPDATE ops.pending_approvals SET decided_by = %s, decided_at = %s, approved = %s"
                " WHERE action_id = %s AND step = %s",
                (approver.sub, now, approve, action_id, chosen),
            )
            if not approve:
                await conn.execute(
                    "UPDATE ops.pending_actions SET status = 'denied' WHERE id = %s", (action_id,)
                )
                result = "denied"
            elif len(open_steps) == 1:
                await conn.execute(
                    "UPDATE ops.pending_actions SET status = 'approved' WHERE id = %s", (action_id,)
                )
                result = "ready"
    if rejection:
        raise DecisionRejected(rejection)
    return result


async def load(conn: AsyncConnection[Any], action_id: UUID) -> PendingAction | None:
    cur = await conn.execute(
        "SELECT id, tool, args, requester_sub, status, created_at, expires_at"
        " FROM ops.pending_actions WHERE id = %s",
        (action_id,),
    )
    row = await cur.fetchone()
    if row is None:
        return None
    cur = await conn.execute(
        "SELECT kind, approver_sub FROM ops.pending_approvals WHERE action_id = %s ORDER BY step",
        (action_id,),
    )
    required = tuple(RequiredApproval(kind, sub) for kind, sub in await cur.fetchall())
    id_, tool, args, requester_sub, status, created_at, expires_at = row
    return PendingAction(id_, tool, args, requester_sub, status, required, created_at, expires_at)


async def mark_executed(
    conn: AsyncConnection[Any], action_id: UUID, *, ok: bool, result: Mapping[str, Any]
) -> bool:
    """Record the outcome of a claimed action. False if it wasn't being executed."""
    cur = await conn.execute(
        "UPDATE ops.pending_actions SET status = %s, executed_at = now(), result = %s"
        " WHERE id = %s AND status = 'executing'",
        ("executed" if ok else "failed", Jsonb(dict(result)), action_id),
    )
    return cur.rowcount == 1


async def expire_stale(conn: AsyncConnection[Any], *, now: datetime) -> int:
    cur = await conn.execute(
        "UPDATE ops.pending_actions SET status = 'expired'"
        " WHERE status = 'pending' AND expires_at <= %s",
        (now,),
    )
    return cur.rowcount


async def claim_for_execution(
    conn: AsyncConnection[Any], action_id: UUID, *, now: datetime
) -> PendingAction | None:
    """Atomically move an approved action to 'executing'. Only one caller can ever win."""
    cur = await conn.execute(
        "UPDATE ops.pending_actions SET status = 'executing', claimed_at = %s"
        " WHERE id = %s AND status = 'approved' RETURNING id",
        (now, action_id),
    )
    if await cur.fetchone() is None:
        return None
    return await load(conn, action_id)


async def fail_stale_executions(
    conn: AsyncConnection[Any], *, now: datetime, older_than: timedelta = timedelta(minutes=15)
) -> int:
    """Mark runs that died midway (still 'executing' long after their claim) as failed."""
    cur = await conn.execute(
        "UPDATE ops.pending_actions SET status = 'failed', executed_at = %s,"
        ' result = \'{"error": "execution did not finish"}\'::jsonb'
        " WHERE status = 'executing' AND claimed_at < %s",
        (now, now - older_than),
    )
    return cur.rowcount
