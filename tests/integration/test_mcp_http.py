"""The MCP server and approvals endpoint, driven over real HTTP with real tokens."""

from collections.abc import Callable
from uuid import uuid4

import httpx2
import pytest
from tests.support.fixtures import Server
from tests.support.http import mcp_client

SIX_TOOLS = [
    "create_ticket",
    "get_ticket",
    "lookup_employee",
    "request_group_access",
    "reset_password",
    "search_kb",
]


async def test_healthz(server: Server) -> None:
    async with httpx2.AsyncClient() as http:
        r = await http.get(f"{server.url}/healthz")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


async def test_unauthenticated_gets_401_with_resource_metadata(server: Server) -> None:
    async with httpx2.AsyncClient() as http:
        r = await http.post(
            f"{server.url}/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            headers={"Accept": "application/json, text/event-stream"},
        )
    assert r.status_code == 401
    assert "resource_metadata=" in r.headers["www-authenticate"]


@pytest.mark.parametrize(
    "make",
    [
        lambda s: "garbage",
        lambda s: s.issuer.mint(s.tools.company.persona("intern.ops"), aud="http://other/mcp"),
    ],
)
async def test_bad_tokens_get_401(server: Server, make: Callable[[Server], str]) -> None:
    async with httpx2.AsyncClient() as http:
        r = await http.post(
            f"{server.url}/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            headers={
                "Accept": "application/json, text/event-stream",
                "Authorization": f"Bearer {make(server)}",
            },
        )
    assert r.status_code == 401


async def test_protected_resource_metadata(server: Server) -> None:
    async with httpx2.AsyncClient() as http:
        r = await http.get(f"{server.url}/.well-known/oauth-protected-resource/mcp")
    body = r.json()
    assert [a.rstrip("/") for a in body["authorization_servers"]] == [server.issuer.issuer]
    assert body["resource"].rstrip("/") == f"{server.url}/mcp"


async def test_lists_exactly_six_tools_sorted(server: Server) -> None:
    async with mcp_client(server.url, server.token("intern.ops")) as c:
        tools = (await c.list_tools()).tools
    assert [t.name for t in tools] == SIX_TOOLS
    search = next(t for t in tools if t.name == "search_kb")
    assert search.input_schema["properties"]["query"]["maxLength"] == 500


async def test_no_approval_tool_exposed(server: Server) -> None:
    async with mcp_client(server.url, server.token("manager.sales")) as c:
        r = await c.call_tool("decide_approval", {"action_id": str(uuid4()), "approve": True})
    assert r.is_error


async def test_search_over_mcp_returns_structured_citations(server: Server) -> None:
    async with mcp_client(server.url, server.token("intern.ops")) as c:
        r = await c.call_tool("search_kb", {"query": "vpn error 809"})
    assert not r.is_error
    assert r.structured_content is not None
    first = r.structured_content["results"][0]
    assert first["article_id"] == "KB-0019" and first["cite"].startswith("[KB-0019]")


async def test_denial_over_mcp_is_safe_text(server: Server) -> None:
    async with mcp_client(server.url, server.token("intern.ops")) as c:
        r = await c.call_tool("lookup_employee", {"email": "exec.cfo@tidewell.example"})
    text = r.content[0].text  # type: ignore[union-attr]
    assert r.is_error and "Only IT" in text and "Traceback" not in text


async def test_extra_arguments_rejected(server: Server) -> None:
    async with mcp_client(server.url, server.token("intern.ops")) as c:
        r = await c.call_tool("search_kb", {"query": "vpn", "groups": ["/privileged/it-admins"]})
    assert r.is_error
    assert "groups" in r.content[0].text  # type: ignore[union-attr]


async def test_decision_endpoint_end_to_end(server: Server) -> None:
    async with mcp_client(server.url, server.token("rep.sales")) as c:
        r = await c.call_tool(
            "request_group_access",
            {"group": "/requestable/standard/crm-users", "justification": "New Midwest accounts"},
        )
    assert not r.is_error and r.structured_content is not None
    action_id = r.structured_content["request_id"]
    nonce = await server.nonce_for(action_id)
    resp = await server.decide(
        action_id, server.token("manager.sales"), {"nonce": nonce, "decision": "approve"}
    )
    assert resp.status_code == 200 and resp.json() == {"status": "executed"}
    rep = server.tools.company.persona("rep.sales")
    assert server.tools.identity.mutations == [
        ("add_to_group", rep.sub, "/requestable/standard/crm-users")
    ]
    again = await server.decide(
        action_id, server.token("manager.sales"), {"nonce": nonce, "decision": "approve"}
    )
    assert again.status_code == 409


async def test_decision_endpoint_rejections(server: Server) -> None:
    async with mcp_client(server.url, server.token("rep.sales")) as c:
        r = await c.call_tool(
            "request_group_access",
            {"group": "/requestable/standard/crm-users", "justification": "New Midwest accounts"},
        )
    assert r.structured_content is not None
    action_id = r.structured_content["request_id"]
    nonce = await server.nonce_for(action_id)
    approve = {"nonce": nonce, "decision": "approve"}
    assert (await server.decide(action_id, None, approve)).status_code == 401
    assert (await server.decide(action_id, "not-a-jwt", approve)).status_code == 401
    assert (
        await server.decide(action_id, server.token("manager.sales"), {"decision": "approve"})
    ).status_code == 422
    wrong = await server.decide(
        action_id, server.token("manager.sales"), {"nonce": "x", "decision": "approve"}
    )
    assert wrong.status_code == 403 and wrong.json() == {"error": "nonce"}
    own = await server.decide(action_id, server.token("rep.sales"), approve)
    assert own.status_code == 403 and own.json() == {"error": "own request"}
    unknown = await server.decide(str(uuid4()), server.token("manager.sales"), approve)
    assert unknown.status_code == 404
    assert server.tools.identity.mutations == []
