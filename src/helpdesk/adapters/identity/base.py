"""What the MCP server needs from the directory. Keycloak today; Entra ID's Graph API maps onto it.

See docs/entra-id-mapping.md (phase 4) for the Graph call behind each method.
"""

from dataclasses import dataclass
from typing import Protocol


class UnknownGroupError(LookupError):
    """The group path doesn't exist in the directory."""


@dataclass(frozen=True)
class DirectoryUser:
    sub: str
    email: str
    name: str
    title: str
    department: str
    manager_sub: str | None
    groups: frozenset[str]


class IdentityProvider(Protocol):
    async def get_user(self, sub: str) -> DirectoryUser | None: ...

    async def find_by_email(self, email: str) -> DirectoryUser | None:
        """Case-insensitive lookup."""
        ...

    async def group_exists(self, path: str) -> bool: ...

    async def add_to_group(self, sub: str, path: str) -> None:
        """Idempotent. Raises UnknownGroupError for a missing group, LookupError for a user."""
        ...

    async def send_password_reset(self, sub: str) -> None:
        """Email the user a reset link. Raises LookupError for an unknown user."""
        ...
