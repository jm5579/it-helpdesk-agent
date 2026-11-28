import asyncio
import sys
from collections.abc import Callable, Mapping
from pathlib import Path

import pytest

_DB_DIRS = ("integration", "security")

# Database, server and tool fixtures shared by tests/integration and tests/security.
pytest_plugins = ["tests.support.fixtures"]


def pytest_asyncio_loop_factories(
    config: pytest.Config, item: pytest.Item
) -> Mapping[str, Callable[[], asyncio.AbstractEventLoop]] | None:
    """psycopg's async mode can't run on Windows' default Proactor loop; use a selector loop."""
    if sys.platform == "win32":
        return {"selector": asyncio.SelectorEventLoop}
    return None


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Every test under tests/integration or tests/security needs Postgres."""
    for item in items:
        if any(part in _DB_DIRS for part in Path(str(item.path)).parts):
            item.add_marker(pytest.mark.integration)
