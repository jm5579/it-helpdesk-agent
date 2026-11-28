"""What the MCP server needs from the device inventory (Intune `managedDevices` in Entra terms)."""

from typing import Protocol

from helpdesk.company.model import Device
from helpdesk.mcp_server.principal import Principal


class DeviceInventory(Protocol):
    async def list_for(self, owner_sub: str, *, viewer: Principal) -> list[Device]:
        """The owner's devices, as `viewer` is allowed to see them (empty if not allowed)."""
        ...
