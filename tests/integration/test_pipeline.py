"""The pipeline every tool call goes through: validate, decide, audit, then run or wait."""

from typing import Any

import pytest
from tests.support.tools import ToolEnv, audit_rows

from helpdesk.mcp_server.pipeline import ToolDenied, ToolInputError


async def test_denied_call_is_audited_and_raises(tools: ToolEnv, auditor_pool: Any) -> None:
    with pytest.raises(ToolDenied, match="Only IT"):
        await tools.call("intern.ops", "lookup_employee", {"email": "exec.cfo@tidewell.example"})
    [row] = await audit_rows(auditor_pool, tools.last_request_id)
    assert (row["outcome"], row["decision"], row["tool"]) == ("denied", "deny", "lookup_employee")
    assert row["actor_sub"] == tools.principal("intern.ops").sub
    assert row["target_sub"] == tools.company.persona("exec.cfo").sub
    assert row["reason"].startswith("Only IT")


async def test_non_it_cannot_probe_who_exists(tools: ToolEnv) -> None:
    with pytest.raises(ToolDenied, match="Only IT"):
        await tools.call("intern.ops", "lookup_employee", {"email": "nobody@tidewell.example"})


async def test_it_gets_a_clear_error_for_unknown_email(tools: ToolEnv) -> None:
    with pytest.raises(ToolInputError, match="No employee with that email"):
        await tools.call("tech.it", "lookup_employee", {"email": "nobody@tidewell.example"})


async def test_extra_fields_rejected_and_audited(tools: ToolEnv, auditor_pool: Any) -> None:
    with pytest.raises(ToolInputError):
        await tools.call(
            "intern.ops", "search_kb", {"query": "vpn", "groups": ["/privileged/it-admins"]}
        )
    [row] = await audit_rows(auditor_pool, tools.last_request_id)
    assert (row["outcome"], row["reason"]) == ("rejected", "invalid input")


@pytest.mark.parametrize(
    ("tool", "args"),
    [
        ("search_kb", {"query": "x" * 501}),
        ("search_kb", {"query": "vpn " * 2500}),
        ("search_kb", {"query": "​​​​"}),
        ("create_ticket", {"title": "ok title", "description": "d" * 4001, "category": "vpn"}),
        ("create_ticket", {"title": "​" * 6, "description": "x", "category": "vpn"}),
        ("create_ticket", {"title": "ok title", "description": "x", "category": "hacking"}),
        ("get_ticket", {"ticket_id": 0}),
    ],
)
async def test_input_length_limits(tools: ToolEnv, tool: str, args: dict[str, Any]) -> None:
    with pytest.raises(ToolInputError):
        await tools.call("intern.ops", tool, args)


async def test_allowed_call_runs_and_is_audited(tools: ToolEnv, auditor_pool: Any) -> None:
    result = await tools.call(
        "rep.sales",
        "create_ticket",
        {
            "title": "Monitor flickers",
            "description": "Desk 12, call 416 555 0199",
            "category": "devices",
        },
    )
    assert result.title == "Monitor flickers"
    [row] = await audit_rows(auditor_pool, tools.last_request_id)
    assert (row["outcome"], row["decision"]) == ("executed", "allow")
    assert row["args_redacted"]["description"] == "Desk 12, call [phone]"
    assert row["latency_ms"] is not None and row["latency_ms"] >= 0


async def test_failed_run_is_audited(tools: ToolEnv, auditor_pool: Any) -> None:
    with pytest.raises(ToolInputError, match="Ticket not found"):
        await tools.call("rep.sales", "get_ticket", {"ticket_id": 424242})
    [row] = await audit_rows(auditor_pool, tools.last_request_id)
    assert (row["outcome"], row["decision"]) == ("failed", "allow")


@pytest.mark.parametrize(
    "justification",
    ["‮" * 12, "⁦⁧⁨⁩­⁠" * 3, "\x00\x07\x1b" * 5],
)
async def test_invisible_only_justification_rejected(tools: ToolEnv, justification: str) -> None:
    with pytest.raises(ToolInputError):
        await tools.call(
            "rep.sales",
            "request_group_access",
            {"group": "/requestable/standard/crm-users", "justification": justification},
        )


async def test_bidi_controls_are_stripped_before_approvers_see_them(
    tools: ToolEnv, auditor_pool: Any
) -> None:
    await tools.call(
        "rep.sales",
        "request_group_access",
        {
            "group": "/requestable/standard/crm-users",
            "justification": "Needed‮ for the⁦ Q1­ audit\nthanks",
        },
    )
    [row] = await audit_rows(auditor_pool, tools.last_request_id)
    assert row["args_redacted"]["justification"] == "Needed for the Q1 audit\nthanks"
