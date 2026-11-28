"""Run queries as one employee, so Postgres row-level security can filter what they see.

The setting is transaction-local (`set_config(..., true)`), so a pooled connection never carries
one employee's groups into the next request. Outside `scoped`, RLS sees no groups and returns
nothing: the database fails closed.
"""

import json
from collections.abc import AsyncIterator, Collection
from contextlib import asynccontextmanager
from typing import Any

from psycopg import AsyncConnection
from psycopg_pool import AsyncConnectionPool


@asynccontextmanager
async def scoped(
    pool: AsyncConnectionPool[Any], *, sub: str, groups: Collection[str]
) -> AsyncIterator[AsyncConnection[Any]]:
    async with pool.connection() as conn, conn.transaction():
        await conn.execute(
            "SELECT set_config('app.sub', %s, true), set_config('app.groups', %s, true)",
            (sub, json.dumps(sorted(groups))),
        )
        yield conn
