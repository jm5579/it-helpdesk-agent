"""In-memory device inventory with the same visibility rule as the Postgres RLS policy."""

from helpdesk.company.model import Company, Device
from helpdesk.mcp_server.principal import Principal


class FakeDeviceInventory:
    def __init__(self, company: Company) -> None:
        self._devices = company.devices

    async def list_for(self, owner_sub: str, *, viewer: Principal) -> list[Device]:
        if viewer.sub != owner_sub and not viewer.is_it_staff:
            return []
        return sorted((d for d in self._devices if d.owner_sub == owner_sub), key=lambda d: d.id)
