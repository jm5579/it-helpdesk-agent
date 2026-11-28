"""Give the login roles their passwords. The roles themselves are created by migration 0001."""

from collections.abc import Mapping

import psycopg
from psycopg import sql

LOGIN_ROLES = frozenset({"mcp_server", "audit_cli", "slack_bot"})


def set_login_passwords(dsn: str, passwords: Mapping[str, str]) -> None:
    unknown = set(passwords) - LOGIN_ROLES
    if unknown:
        raise ValueError(f"not a login role: {', '.join(sorted(unknown))}")
    with psycopg.connect(dsn, autocommit=True) as conn:
        for role, password in passwords.items():
            conn.execute(
                sql.SQL("ALTER ROLE {} WITH LOGIN PASSWORD {}").format(
                    sql.Identifier(role), sql.Literal(password)
                )
            )
