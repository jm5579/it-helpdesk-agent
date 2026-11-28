"""The MCP tools, keyed by name. Each module defines its input/output models and a ToolSpec."""

from typing import Any

from helpdesk.mcp_server.pipeline import ToolSpec
from helpdesk.mcp_server.tools import (
    create_ticket,
    get_ticket,
    lookup_employee,
    request_group_access,
    reset_password,
    search_kb,
)

_ALL: tuple[ToolSpec[Any, Any], ...] = (
    create_ticket.SPEC,
    get_ticket.SPEC,
    lookup_employee.SPEC,
    request_group_access.SPEC,
    reset_password.SPEC,
    search_kb.SPEC,
)

SPECS: dict[str, ToolSpec[Any, Any]] = {s.name: s for s in sorted(_ALL, key=lambda s: s.name)}
