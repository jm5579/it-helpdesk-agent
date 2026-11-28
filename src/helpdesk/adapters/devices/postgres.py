"""The device inventory in Postgres. Reads run as the viewer, so row-level security decides."""

from typing import Any

from psycopg_pool import AsyncConnectionPool

from helpdesk.company.model import Device
from helpdesk.db.scope import scoped
from helpdesk.mcp_server.principal import Principal

_SQL = (
    "SELECT id, owner_sub, kind, model, serial, os, compliant, last_check_in"
    " FROM inventory.devices WHERE owner_sub = %s ORDER BY id"
)


class PostgresDeviceInventory:
    def __init__(self, pool: AsyncConnectionPool[Any]) -> None:
        self._pool = pool

    async def list_for(self, owner_sub: str, *, viewer: Principal) -> list[Device]:
        async with scoped(self._pool, sub=viewer.sub, groups=viewer.groups) as conn:
            cur = await conn.execute(_SQL, (owner_sub,))
            rows = await cur.fetchall()
        return [Device(*row) for row in rows]
