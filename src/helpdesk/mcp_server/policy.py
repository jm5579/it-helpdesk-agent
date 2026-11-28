"""The permission policy: one pure function from (who, what) to a decision (design §8).

    allow    run it now
    confirm  the requester must click Confirm first (account changes the model proposes)
    approve  the requester's manager and/or IT must click Approve
    deny     refuse, with a reason that is safe to show the employee

Default rule: the target of an action is the caller. Reaching another employee needs IT staff,
and changing another employee's access or password is denied to everyone here: IT does that in
the admin console, under its own controls. Unknown tools are denied, so a tool added without a
rule can't run.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from helpdesk.mcp_server.principal import Principal

Tier = Literal["standard", "sensitive", "privileged", "unrequestable"]
ApproverKind = Literal["manager", "it"]

REASON_OTHERS = "Only IT can look up another employee or their tickets."
REASON_OTHERS_CHANGE = (
    "Changes to another employee's access or password are handled by IT in the admin console."
)
REASON_PRIVILEGED = (
    "Privileged groups can't be requested through the helpdesk. Contact IT security."
)
REASON_UNREQUESTABLE = "That group is managed automatically and can't be requested."
REASON_UNKNOWN_TOOL = "Unknown tool."

_SEGMENT = re.compile(r"[a-z0-9-]+")


@dataclass(frozen=True)
class ToolCall:
    tool: str
    target_sub: str | None = None  # None (or the caller's own sub) means "myself"
    group_path: str | None = None


@dataclass(frozen=True)
class Allow:
    pass


@dataclass(frozen=True)
class Confirm:
    pass


@dataclass(frozen=True)
class Approve:
    approvers: tuple[ApproverKind, ...]


@dataclass(frozen=True)
class Deny:
    reason: str


Decision = Allow | Confirm | Approve | Deny


def tier_of(path: str) -> Tier:
    """Classify a group path. Anything not exactly well-formed is unrequestable."""
    parts = path.split("/")
    if parts[0] != "" or not all(_SEGMENT.fullmatch(p) for p in parts[1:]):
        return "unrequestable"
    if len(parts) == 4 and parts[1] == "requestable" and parts[2] in ("standard", "sensitive"):
        return "standard" if parts[2] == "standard" else "sensitive"
    if len(parts) == 3 and parts[1] == "privileged":
        return "privileged"
    return "unrequestable"


def _is_self(p: Principal, call: ToolCall) -> bool:
    return call.target_sub is None or call.target_sub == p.sub


def _read(p: Principal, call: ToolCall) -> Decision:
    """Reading your own things is fine; reading someone else's needs IT staff."""
    return Allow() if _is_self(p, call) or p.is_it_staff else Deny(REASON_OTHERS)


def _search(p: Principal, call: ToolCall) -> Decision:
    return Allow()  # row-level security limits what each employee can find


def _reset_password(p: Principal, call: ToolCall) -> Decision:
    return Confirm() if _is_self(p, call) else Deny(REASON_OTHERS_CHANGE)


def _request_group_access(p: Principal, call: ToolCall) -> Decision:
    if not _is_self(p, call):
        return Deny(REASON_OTHERS_CHANGE)
    match tier_of(call.group_path or ""):
        case "standard":
            return Approve(("manager",))
        case "sensitive":
            return Approve(("manager", "it"))
        case "privileged":
            return Deny(REASON_PRIVILEGED)
        case _:
            return Deny(REASON_UNREQUESTABLE)


_RULES: dict[str, Callable[[Principal, ToolCall], Decision]] = {
    "search_kb": _search,
    "lookup_employee": _read,
    "create_ticket": _read,
    "get_ticket": _read,
    "reset_password": _reset_password,
    "request_group_access": _request_group_access,
}


def decide(principal: Principal, call: ToolCall) -> Decision:
    rule = _RULES.get(call.tool)
    return rule(principal, call) if rule else Deny(REASON_UNKNOWN_TOOL)
