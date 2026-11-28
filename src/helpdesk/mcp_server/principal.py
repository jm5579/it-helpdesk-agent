"""Who is asking: the employee behind a verified token."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

IT_STAFF = "/roles/it-staff"
IT_APPROVERS = "/roles/it-approvers"


@dataclass(frozen=True)
class Principal:
    sub: str
    email: str
    name: str
    groups: frozenset[str]
    client_id: str

    @property
    def is_it_staff(self) -> bool:
        return IT_STAFF in self.groups

    @property
    def is_it_approver(self) -> bool:
        return IT_APPROVERS in self.groups

    @classmethod
    def from_claims(cls, claims: Mapping[str, Any], *, client_id: str) -> "Principal":
        email = str(claims["email"]).strip().lower()
        return cls(
            sub=str(claims["sub"]),
            email=email,
            name=str(claims.get("name") or email),
            groups=frozenset(str(g) for g in claims.get("groups") or ()),
            client_id=client_id,
        )
