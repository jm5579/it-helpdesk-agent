import re
from pathlib import Path

import pytest
from typer.testing import CliRunner

from helpdesk.cli import app
from helpdesk.config import Settings

SECRET_KEYS = ("POSTGRES_PASSWORD", "MCP_DB_PASSWORD", "AUDIT_DB_PASSWORD", "SLACK_DB_PASSWORD")


def test_settings_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HELPDESK_DATABASE_URL", "postgresql://o@h/db")
    monkeypatch.setenv("HELPDESK_MCP_DATABASE_URL", "postgresql://m@h/db")
    s = Settings(_env_file=None)
    assert s.env == "dev"
    assert s.auth_audience == "http://localhost:8000/mcp"
    assert s.auth_issuer == "http://localhost:8080/realms/tidewell"
    assert s.embedding_model == "BAAI/bge-small-en-v1.5"
    assert "mcp-server:8000" in s.mcp_allowed_hosts


def test_settings_require_database_urls(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("HELPDESK_DATABASE_URL", raising=False)
    monkeypatch.delenv("HELPDESK_MCP_DATABASE_URL", raising=False)
    with pytest.raises(ValueError, match="database_url"):
        Settings(_env_file=None)


def test_init_writes_env_once(tmp_path: Path) -> None:
    runner = CliRunner()
    env = tmp_path / ".env"
    assert runner.invoke(app, ["init", "--path", str(env)]).exit_code == 0
    first = env.read_text()
    for key in SECRET_KEYS:
        assert re.search(rf"^{key}=[A-Za-z0-9_-]{{32,}}$", first, re.M), key
    # IPv4 on purpose: on Windows `localhost` tries ::1 first, and Docker publishes the port on
    # 127.0.0.1 only, so every connection stalled ~10 s before falling back (docs/build-log.md).
    assert re.search(
        r"^HELPDESK_MCP_DATABASE_URL=postgresql://mcp_server:[^@]+@127\.0\.0\.1:5432/helpdesk$",
        first,
        re.M,
    )
    assert runner.invoke(app, ["init", "--path", str(env)]).exit_code == 0
    assert env.read_text() == first  # never overwrites existing secrets


def test_init_fills_only_missing_keys(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("POSTGRES_PASSWORD=keep-this-value-keep-this-value-xx\n")
    assert CliRunner().invoke(app, ["init", "--path", str(env)]).exit_code == 0
    text = env.read_text()
    assert "POSTGRES_PASSWORD=keep-this-value-keep-this-value-xx" in text
    assert text.count("POSTGRES_PASSWORD=") == 1
    assert re.search(r"^MCP_DB_PASSWORD=", text, re.M)
