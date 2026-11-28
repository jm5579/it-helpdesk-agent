from typing import Any

import pytest
from psycopg_pool import AsyncConnectionPool

from helpdesk.adapters.devices.fake import FakeDeviceInventory
from helpdesk.adapters.devices.postgres import PostgresDeviceInventory
from helpdesk.company import Company
from helpdesk.company.store import load_devices
from helpdesk.mcp_server.principal import Principal

Pool = AsyncConnectionPool[Any]


def _principal(company: Company, persona: str) -> Principal:
    e = company.persona(persona)
    return Principal(e.sub, e.email, e.name, e.groups, "test")


@pytest.fixture(scope="session")
async def seeded_devices(owner_pool: Pool, company: Company) -> int:
    async with owner_pool.connection() as conn:
        return await load_devices(conn, company.devices)


@pytest.fixture(params=["postgres", "fake"])
def inventory(request: pytest.FixtureRequest, mcp_pool: Pool, company: Company) -> Any:
    return (
        PostgresDeviceInventory(mcp_pool)
        if request.param == "postgres"
        else (FakeDeviceInventory(company))
    )


async def test_owner_sees_own_devices(
    inventory: Any, company: Company, seeded_devices: int
) -> None:
    cfo = company.persona("exec.cfo")
    expected = sorted(d.id for d in company.devices if d.owner_sub == cfo.sub)
    got = await inventory.list_for(cfo.sub, viewer=_principal(company, "exec.cfo"))
    assert [d.id for d in got] == expected and expected


async def test_other_employee_sees_nothing_even_when_asking_directly(
    inventory: Any, company: Company, seeded_devices: int
) -> None:
    cfo = company.persona("exec.cfo")
    assert await inventory.list_for(cfo.sub, viewer=_principal(company, "intern.ops")) == []


async def test_it_staff_see_anyones_devices(
    inventory: Any, company: Company, seeded_devices: int
) -> None:
    cfo = company.persona("exec.cfo")
    got = await inventory.list_for(cfo.sub, viewer=_principal(company, "tech.it"))
    assert {d.owner_sub for d in got} == {cfo.sub}
    assert got[0].model and got[0].serial and got[0].last_check_in.tzinfo is not None
