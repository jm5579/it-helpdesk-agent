from pathlib import Path
from typing import Any

import psycopg
from typer.testing import CliRunner

from helpdesk.cli import app

PASSWORD_KEYS = {
    "mcp_server": "MCP_DB_PASSWORD",
    "audit_cli": "AUDIT_DB_PASSWORD",
    "slack_bot": "SLACK_DB_PASSWORD",
}


def _settings_env(db: Any) -> dict[str, str | None]:
    return {"HELPDESK_DATABASE_URL": db.owner_dsn, "HELPDESK_MCP_DATABASE_URL": db.mcp_dsn}


def test_db_migrate_reports_up_to_date(db: Any) -> None:
    result = CliRunner().invoke(app, ["db", "migrate"], env=_settings_env(db))
    assert result.exit_code == 0, result.output
    assert "up to date" in result.output


def test_db_bootstrap_sets_login_passwords(db: Any, tmp_path: Path) -> None:
    env = _settings_env(db) | {key: db.passwords[role] for role, key in PASSWORD_KEYS.items()}
    result = CliRunner().invoke(
        app, ["db", "bootstrap", "--path", str(tmp_path / "missing.env")], env=env
    )
    assert result.exit_code == 0, result.output
    with psycopg.connect(db.auditor_dsn, connect_timeout=5) as conn:
        assert conn.execute("SELECT current_user").fetchone() == ("audit_cli",)


def test_db_bootstrap_requires_passwords(db: Any, tmp_path: Path) -> None:
    env = _settings_env(db) | dict.fromkeys(PASSWORD_KEYS.values())  # unset all three
    result = CliRunner().invoke(
        app, ["db", "bootstrap", "--path", str(tmp_path / "missing.env")], env=env
    )
    assert result.exit_code == 1
    assert "helpdesk init" in result.output


def test_seed_loads_devices_and_knowledge_base(db: Any) -> None:
    result = CliRunner().invoke(app, ["seed"], env=_settings_env(db))
    assert result.exit_code == 0, result.output
    assert "articles: 84" in result.output
    with psycopg.connect(db.owner_dsn, connect_timeout=5) as conn:
        row = conn.execute("SELECT count(*) FROM kb.articles WHERE id LIKE 'KB-00%'").fetchone()
        assert row == (84,)
        devices = conn.execute("SELECT count(*) FROM inventory.devices WHERE id LIKE 'DEV-%'")
        assert (devices.fetchone() or (0,))[0] >= 380
