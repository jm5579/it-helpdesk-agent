"""The append-only audit log (design §13): who asked, what was decided, who approved, what ran.

The MCP server's database role can only INSERT here; reading needs the separate auditor role,
and nobody but the owner can change or delete a row. Free-text arguments are redacted before
they're stored. The actor's identity is kept on purpose: an audit log needs to say who.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Any, Literal
from uuid import UUID

from psycopg import AsyncConnection
from psycopg.types.json import Jsonb

from helpdesk.redaction import redact_value

Outcome = Literal[
    "received",
    "allowed",
    "denied",
    "pending",
    "approved",
    "rejected",
    "executed",
    "failed",
    "expired",
]
DecisionLabel = Literal["allow", "confirm", "approve", "deny", "n/a"]
Channel = Literal["mcp", "rest"]

_COLUMNS = (
    "request_id",
    "conversation_id",
    "trace_id",
    "channel",
    "client_id",
    "actor_sub",
    "actor_name",
    "on_behalf_of_sub",
    "target_sub",
    "tool",
    "args_redacted",
    "decision",
    "reason",
    "pending_action_id",
    "approver_sub",
    "outcome",
    "latency_ms",
)
_INSERT = (
    f"INSERT INTO ops.audit_events ({', '.join(_COLUMNS)})"  # noqa: S608 - fixed column list
    f" VALUES ({', '.join(['%s'] * len(_COLUMNS))}) RETURNING id"
)


@dataclass(frozen=True, kw_only=True)
class AuditEvent:
    request_id: UUID
    actor_sub: str
    tool: str
    outcome: Outcome
    channel: Channel = "mcp"
    decision: DecisionLabel = "n/a"
    actor_name: str | None = None
    client_id: str | None = None
    on_behalf_of_sub: str | None = None
    target_sub: str | None = None
    args: Mapping[str, Any] | None = None
    reason: str | None = None
    pending_action_id: UUID | None = None
    approver_sub: str | None = None
    conversation_id: str | None = None
    trace_id: str | None = None
    latency_ms: int | None = None


async def record(
    conn: AsyncConnection[Any], event: AuditEvent, *, keep_emails: Collection[str] = ()
) -> int:
    """Append one audit row and return its id."""
    args = (
        None
        if event.args is None
        else Jsonb(redact_value(dict(event.args), keep_emails=keep_emails))
    )
    values = {
        **{name: getattr(event, name) for name in _COLUMNS if name != "args_redacted"},
        "args_redacted": args,
    }
    cur = await conn.execute(_INSERT, [values[name] for name in _COLUMNS])
    row = await cur.fetchone()
    if row is None:  # INSERT ... RETURNING always returns the row; fail loudly if it didn't
        raise RuntimeError("audit insert returned no id")
    return int(row[0])
