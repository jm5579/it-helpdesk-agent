"""The fictional company's people, groups and devices. Immutable once generated."""

from dataclasses import dataclass
from datetime import datetime
from functools import cached_property
from typing import Literal


@dataclass(frozen=True)
class Group:
    path: str
    description: str


@dataclass(frozen=True)
class Employee:
    sub: str
    email: str
    name: str
    title: str
    department: str
    manager_sub: str | None
    groups: frozenset[str]
    persona: str | None = None


@dataclass(frozen=True)
class Device:
    id: str
    owner_sub: str
    kind: Literal["laptop", "phone"]
    model: str
    serial: str
    os: str
    compliant: bool
    last_check_in: datetime


@dataclass(frozen=True)
class Company:
    employees: tuple[Employee, ...]
    groups: tuple[Group, ...]
    devices: tuple[Device, ...]

    @cached_property
    def _index_email(self) -> dict[str, Employee]:
        return {e.email.lower(): e for e in self.employees}

    @cached_property
    def _index_sub(self) -> dict[str, Employee]:
        return {e.sub: e for e in self.employees}

    @cached_property
    def _index_persona(self) -> dict[str, Employee]:
        return {e.persona: e for e in self.employees if e.persona is not None}

    def by_email(self, email: str) -> Employee | None:
        return self._index_email.get(email.strip().lower())

    def by_sub(self, sub: str) -> Employee | None:
        return self._index_sub.get(sub)

    def persona(self, name: str) -> Employee:
        """Return a demo persona such as ``persona("intern.ops")``; KeyError if unknown."""
        return self._index_persona[name]

    def group_paths(self) -> frozenset[str]:
        return frozenset(g.path for g in self.groups)
