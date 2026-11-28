"""The `helpdesk` command line."""

import os
import secrets
from pathlib import Path
from typing import Annotated

import typer
from dotenv import dotenv_values

from helpdesk.config import Settings
from helpdesk.db.bootstrap import set_login_passwords
from helpdesk.db.migrate import apply_migrations

app = typer.Typer(
    no_args_is_help=True, help="IT helpdesk agent for Tidewell Logistics (fictional)."
)
EnvPath = Annotated[Path, typer.Option(help="Where to write the local secrets file.")]

SECRET_KEYS = ("POSTGRES_PASSWORD", "MCP_DB_PASSWORD", "AUDIT_DB_PASSWORD", "SLACK_DB_PASSWORD")
# Not `localhost`: on Windows it resolves to ::1 first, and Docker publishes Postgres on
# 127.0.0.1 only, so each connection stalls on the IPv6 attempt before falling back.
DB_HOST = "127.0.0.1:5432"


@app.callback()
def main() -> None:
    """IT helpdesk agent for Tidewell Logistics (fictional)."""


def _derived(values: dict[str, str]) -> dict[str, str]:
    pg = values["POSTGRES_PASSWORD"]
    mcp = values["MCP_DB_PASSWORD"]
    audit = values["AUDIT_DB_PASSWORD"]
    return {
        "HELPDESK_DATABASE_URL": f"postgresql://postgres:{pg}@{DB_HOST}/helpdesk",
        "HELPDESK_MCP_DATABASE_URL": f"postgresql://mcp_server:{mcp}@{DB_HOST}/helpdesk",
        "HELPDESK_AUDIT_DATABASE_URL": f"postgresql://audit_cli:{audit}@{DB_HOST}/helpdesk",
        "HELPDESK_TEST_ADMIN_DSN": f"postgresql://postgres:{pg}@{DB_HOST}/postgres",
    }


@app.command()
def init(path: EnvPath = Path(".env")) -> None:
    """Create or complete the local .env with random secrets. Never overwrites existing values."""
    existing: dict[str, str] = {}
    if path.exists():
        existing = {k: v for k, v in dotenv_values(path).items() if v is not None}
    values = dict(existing)
    for key in SECRET_KEYS:
        values.setdefault(key, secrets.token_urlsafe(32))
    for key, value in _derived(values).items():
        values.setdefault(key, value)

    missing = [key for key in values if key not in existing]
    if missing:
        needs_newline = path.exists() and not path.read_text(encoding="utf-8").endswith("\n")
        with path.open("a", encoding="utf-8", newline="\n") as f:
            if needs_newline:
                f.write("\n")
            for key in missing:
                f.write(f"{key}={values[key]}\n")
    typer.echo(f"{path}: {len(missing)} key(s) added, {len(existing)} kept.")


db_app = typer.Typer(no_args_is_help=True, help="Database setup.")
app.add_typer(db_app, name="db")

ROLE_PASSWORD_KEYS = {
    "mcp_server": "MCP_DB_PASSWORD",
    "audit_cli": "AUDIT_DB_PASSWORD",
    "slack_bot": "SLACK_DB_PASSWORD",
}


def _owner_dsn() -> str:
    return Settings().database_url  # type: ignore[call-arg]  # read from the environment


@db_app.command("migrate")
def db_migrate() -> None:
    """Apply pending schema migrations as the database owner."""
    applied = apply_migrations(_owner_dsn())
    typer.echo(f"applied: {', '.join(applied)}" if applied else "database is up to date")


@db_app.command("bootstrap")
def db_bootstrap(path: EnvPath = Path(".env")) -> None:
    """Set the login roles' passwords from the environment or the .env file."""
    from_file = dotenv_values(path) if path.exists() else {}
    passwords: dict[str, str] = {}
    for role, key in ROLE_PASSWORD_KEYS.items():
        value = os.environ.get(key) or from_file.get(key)
        if not value:
            typer.echo(f"{key} is not set; run `helpdesk init` first.", err=True)
            raise typer.Exit(1)
        passwords[role] = value
    set_login_passwords(_owner_dsn(), passwords)
    typer.echo(f"passwords set for {', '.join(sorted(passwords))}")
