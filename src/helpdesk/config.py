"""Runtime settings, read from HELPDESK_* environment variables and the local .env file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="HELPDESK_", env_file=".env", extra="ignore")

    env: Literal["dev", "test", "prod"] = "dev"
    database_url: str
    mcp_database_url: str
    auth_issuer: str = "http://localhost:8080/realms/tidewell"
    auth_audience: str = "http://localhost:8000/mcp"
    auth_jwks_url: str | None = None
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    kb_dir: Path = Path("kb/articles")
    mcp_allowed_hosts: list[str] = Field(
        default_factory=lambda: ["localhost:8000", "127.0.0.1:8000", "mcp-server:8000"]
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # required fields come from the environment
