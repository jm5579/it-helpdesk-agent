"""Contract tests run the same cases against every implementation of an adapter Protocol.

Phase 1 has only the fakes. Phase 3 adds Keycloak and Zammad to these parameter lists, so the
fakes the rest of the suite relies on can never drift from the real systems.
"""

import pytest

from helpdesk.adapters.identity.base import IdentityProvider
from helpdesk.adapters.identity.fake import FakeIdentityProvider
from helpdesk.adapters.tickets.base import TicketSystem
from helpdesk.adapters.tickets.fake import FakeTicketSystem
from helpdesk.company import Company, generate_company


@pytest.fixture(scope="session")
def company() -> Company:
    return generate_company()


@pytest.fixture(params=["fake"])
def identity(request: pytest.FixtureRequest, company: Company) -> IdentityProvider:
    return FakeIdentityProvider(company)


@pytest.fixture(params=["fake"])
def tickets(request: pytest.FixtureRequest, company: Company) -> TicketSystem:
    it_staff = {e.email for e in company.employees if "/roles/it-staff" in e.groups}
    return FakeTicketSystem(it_staff)
