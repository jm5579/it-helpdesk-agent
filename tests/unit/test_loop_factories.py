"""The loop-factory hook must satisfy pytest-asyncio on every platform CI or a developer uses."""

import sys
from typing import Any

import pytest
from tests.conftest import pytest_asyncio_loop_factories


@pytest.mark.parametrize("platform", ["win32", "linux", "darwin"])
def test_every_platform_gets_a_valid_loop_factory(
    platform: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """pytest-asyncio rejects None or an empty mapping once this hook exists (1.5.0+)."""
    monkeypatch.setattr(sys, "platform", platform)
    unused: Any = None
    factories = pytest_asyncio_loop_factories(config=unused, item=unused)
    assert factories
    assert all(isinstance(name, str) and name and callable(f) for name, f in factories.items())
