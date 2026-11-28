"""An in-memory directory built from the fictional company. Records every change it's asked for."""

from helpdesk.adapters.identity.base import DirectoryUser, UnknownGroupError
from helpdesk.company.model import Company, Employee


class FakeIdentityProvider:
    def __init__(self, company: Company) -> None:
        self._employees = {e.sub: e for e in company.employees}
        self._by_email = {e.email.lower(): e.sub for e in company.employees}
        self._groups = set(company.group_paths())
        self._memberships = {e.sub: set(e.groups) for e in company.employees}
        self._managers = {e.sub: e.manager_sub for e in company.employees}
        self.mutations: list[tuple[str, str, str]] = []

    def set_manager(self, sub: str, manager_sub: str | None) -> None:
        """Simulate an HR change (a reorg) between a request and its approval."""
        self._managers[sub] = manager_sub

    def _user(self, employee: Employee) -> DirectoryUser:
        return DirectoryUser(
            sub=employee.sub,
            email=employee.email,
            name=employee.name,
            title=employee.title,
            department=employee.department,
            manager_sub=self._managers[employee.sub],
            groups=frozenset(self._memberships[employee.sub]),
        )

    async def get_user(self, sub: str) -> DirectoryUser | None:
        employee = self._employees.get(sub)
        return self._user(employee) if employee else None

    async def find_by_email(self, email: str) -> DirectoryUser | None:
        sub = self._by_email.get(email.strip().lower())
        return await self.get_user(sub) if sub else None

    async def group_exists(self, path: str) -> bool:
        return path in self._groups

    async def add_to_group(self, sub: str, path: str) -> None:
        if path not in self._groups:
            raise UnknownGroupError(path)
        if sub not in self._employees:
            raise LookupError(sub)
        self.mutations.append(("add_to_group", sub, path))
        self._memberships[sub].add(path)

    async def send_password_reset(self, sub: str) -> None:
        if sub not in self._employees:
            raise LookupError(sub)
        self.mutations.append(("send_password_reset", sub, ""))
