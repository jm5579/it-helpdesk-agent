"""Everything a tool needs, wired once per server (fakes in tests, real adapters in phase 3)."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from psycopg_pool import AsyncConnectionPool

from helpdesk.adapters.devices.base import DeviceInventory
from helpdesk.adapters.identity.base import IdentityProvider
from helpdesk.adapters.tickets.base import TicketSystem
from helpdesk.config import Settings
from helpdesk.kb.embedding import Embedder


@dataclass(frozen=True)
class Deps:
    settings: Settings
    pool: AsyncConnectionPool[Any]  # the mcp_server role: RLS-bound reads, insert-only audit
    identity: IdentityProvider
    tickets: TicketSystem
    devices: DeviceInventory
    embedder: Embedder
    clock: Callable[[], datetime]
