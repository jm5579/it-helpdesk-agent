"""Write the fictional company's device inventory into Postgres (as the table owner)."""

from collections.abc import Sequence
from typing import Any

from psycopg import AsyncConnection

from helpdesk.company.model import Device


async def load_devices(conn: AsyncConnection[Any], devices: Sequence[Device]) -> int:
    """Insert or update every device. Idempotent. Returns the number of devices written."""
    async with conn.transaction(), conn.cursor() as cur:
        await cur.executemany(
            "INSERT INTO inventory.devices"
            " (id, owner_sub, kind, model, serial, os, compliant, last_check_in)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s)"
            " ON CONFLICT (id) DO UPDATE SET owner_sub = EXCLUDED.owner_sub, kind = EXCLUDED.kind,"
            " model = EXCLUDED.model, serial = EXCLUDED.serial, os = EXCLUDED.os,"
            " compliant = EXCLUDED.compliant, last_check_in = EXCLUDED.last_check_in",
            [
                (d.id, d.owner_sub, d.kind, d.model, d.serial, d.os, d.compliant, d.last_check_in)
                for d in devices
            ],
        )
    return len(devices)
