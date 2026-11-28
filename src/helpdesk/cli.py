"""The `helpdesk` command line."""

import secrets
from pathlib import Path
from typing import Annotated

import typer
from dotenv import dotenv_values

app = typer.Typer(
    no_args_is_help=True, help="IT helpdesk agent for Tidewell Logistics (fictional)."
)
EnvPath = Annotated[Path, typer.Option(help="Where to write the local secrets file.")]

SECRET_KEYS = ("POSTGRES_PASSWORD", "MCP_DB_PASSWORD", "AUDIT_DB_PASSWORD", "SLACK_DB_PASSWORD")
DB_HOST = "localhost:5432"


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
