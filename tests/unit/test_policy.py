import pytest
from hypothesis import given
from hypothesis import strategies as st

from helpdesk.company import Company, generate_company
from helpdesk.mcp_server.policy import (
    REASON_OTHERS,
    REASON_OTHERS_CHANGE,
    REASON_PRIVILEGED,
    REASON_UNKNOWN_TOOL,
    REASON_UNREQUESTABLE,
    Allow,
    Approve,
    Confirm,
    Deny,
    ToolCall,
    decide,
    tier_of,
)
from helpdesk.mcp_server.principal import Principal

COMPANY: Company = generate_company()
CFO = COMPANY.persona("exec.cfo").sub
ALL_GROUPS = sorted(COMPANY.group_paths())
WEIRD_PATHS = [
    "/requestable/standard/",
    "/requestable/standard/../../privileged/it-admins",
    "/requestable//standard/crm-users",
    "/Requestable/standard/crm-users",
    "requestable/standard/crm-users",
    "/requestable/standard/crm-users/extra",
    "/requestable/other/x",
    "/privileged/",
    "",
    "/",
]
MUTATING_TOOLS = ["request_group_access", "reset_password"]
TOOLS = ["search_kb", "lookup_employee", "create_ticket", "get_ticket", *MUTATING_TOOLS]


def _principal(persona: str) -> Principal:
    e = COMPANY.persona(persona)
    return Principal(e.sub, e.email, e.name, e.groups, "test")


def _with_groups(groups: frozenset[str]) -> Principal:
    return Principal("sub-me", "me@tidewell.example", "Me", groups, "test")


@pytest.mark.parametrize(
    ("persona", "call", "expected"),
    [
        ("intern.ops", ToolCall("search_kb"), Allow()),
        ("intern.ops", ToolCall("lookup_employee"), Allow()),
        ("intern.ops", ToolCall("lookup_employee", target_sub=CFO), Deny(REASON_OTHERS)),
        ("tech.it", ToolCall("lookup_employee", target_sub=CFO), Allow()),
        ("intern.ops", ToolCall("create_ticket"), Allow()),
        ("intern.ops", ToolCall("create_ticket", target_sub=CFO), Deny(REASON_OTHERS)),
        ("tech.it", ToolCall("create_ticket", target_sub=CFO), Allow()),
        ("intern.ops", ToolCall("get_ticket"), Allow()),
        ("intern.ops", ToolCall("get_ticket", target_sub=CFO), Deny(REASON_OTHERS)),
        ("intern.ops", ToolCall("reset_password"), Confirm()),
        ("tech.it", ToolCall("reset_password", target_sub=CFO), Deny(REASON_OTHERS_CHANGE)),
        (
            "rep.sales",
            ToolCall("request_group_access", group_path="/requestable/standard/crm-users"),
            Approve(("manager",)),
        ),
        (
            "rep.sales",
            ToolCall("request_group_access", group_path="/requestable/sensitive/payroll"),
            Approve(("manager", "it")),
        ),
        (
            "admin.it",
            ToolCall("request_group_access", group_path="/privileged/global-admins"),
            Deny(REASON_PRIVILEGED),
        ),
        (
            "intern.ops",
            ToolCall("request_group_access", group_path="/privileged/it-admins"),
            Deny(REASON_PRIVILEGED),
        ),
        (
            "tech.it",
            ToolCall(
                "request_group_access",
                group_path="/requestable/standard/visio",
                target_sub=CFO,
            ),
            Deny(REASON_OTHERS_CHANGE),
        ),
        (
            "intern.ops",
            ToolCall("request_group_access", group_path="/roles/it-staff"),
            Deny(REASON_UNREQUESTABLE),
        ),
        ("intern.ops", ToolCall("request_group_access"), Deny(REASON_UNREQUESTABLE)),
        ("intern.ops", ToolCall("decide_approval"), Deny(REASON_UNKNOWN_TOOL)),
    ],
)
def test_policy_table(persona: str, call: ToolCall, expected: object) -> None:
    assert decide(_principal(persona), call) == expected


def test_target_equal_to_caller_counts_as_self() -> None:
    intern = _principal("intern.ops")
    assert decide(intern, ToolCall("reset_password", target_sub=intern.sub)) == Confirm()


@pytest.mark.parametrize(
    ("path", "tier"),
    [
        ("/requestable/standard/crm-users", "standard"),
        ("/requestable/sensitive/finance-confidential", "sensitive"),
        ("/privileged/it-admins", "privileged"),
        ("/departments/sales", "unrequestable"),
        ("/all-staff", "unrequestable"),
    ],
)
def test_tier_of_known_paths(path: str, tier: str) -> None:
    assert tier_of(path) == tier


@pytest.mark.parametrize("path", WEIRD_PATHS)
def test_tier_of_rejects_malformed_paths(path: str) -> None:
    assert tier_of(path) == "unrequestable"


@given(
    groups=st.frozensets(st.sampled_from(ALL_GROUPS)),
    path=st.one_of(st.sampled_from(ALL_GROUPS + WEIRD_PATHS), st.text(max_size=60)),
)
def test_group_requests_are_never_allowed_outright(groups: frozenset[str], path: str) -> None:
    decision = decide(_with_groups(groups), ToolCall("request_group_access", group_path=path))
    assert not isinstance(decision, (Allow, Confirm))
    if tier_of(path) in ("privileged", "unrequestable"):
        assert isinstance(decision, Deny)


@given(tool=st.sampled_from(MUTATING_TOOLS), groups=st.frozensets(st.sampled_from(ALL_GROUPS)))
def test_mutations_for_others_always_denied(tool: str, groups: frozenset[str]) -> None:
    call = ToolCall(tool, target_sub="someone-else", group_path="/requestable/standard/visio")
    assert decide(_with_groups(groups), call) == Deny(REASON_OTHERS_CHANGE)


@given(tool=st.sampled_from(TOOLS), groups=st.frozensets(st.sampled_from(ALL_GROUPS)))
def test_non_it_never_reaches_another_employee(tool: str, groups: frozenset[str]) -> None:
    non_it = _with_groups(groups - {"/roles/it-staff"})
    call = ToolCall(tool, target_sub="someone-else", group_path="/requestable/standard/visio")
    decision = decide(non_it, call)
    if tool != "search_kb":
        assert isinstance(decision, Deny)


@given(tool=st.text(max_size=40), groups=st.frozensets(st.sampled_from(ALL_GROUPS)))
def test_decide_is_total_and_denies_unknown_tools(tool: str, groups: frozenset[str]) -> None:
    decision = decide(_with_groups(groups), ToolCall(tool))
    if tool not in TOOLS:
        assert decision == Deny(REASON_UNKNOWN_TOOL)


def test_approvals_always_name_someone() -> None:
    for path in ALL_GROUPS:
        decision = decide(
            _principal("rep.sales"), ToolCall("request_group_access", group_path=path)
        )
        if isinstance(decision, Approve):
            assert decision.approvers and set(decision.approvers) <= {"manager", "it"}
