from collections import Counter

import pytest
from tests.security.conftest import SCENARIOS


def test_every_scenario_has_exactly_one_test(request: pytest.FixtureRequest) -> None:
    items = [i for i in request.session.items if "tests/security" in str(i.path).replace("\\", "/")]
    if not any(i.path.name == "test_scenarios.py" for i in items):
        pytest.skip("run the whole tests/security directory to check scenario coverage")
    marked = [m.args[0] for i in items for m in i.iter_markers("scenario")]
    assert set(marked) == set(SCENARIOS)
    assert {k: n for k, n in Counter(marked).items() if n != 1} == {}


def test_scenario_ids_are_sequential() -> None:
    assert list(SCENARIOS) == [f"S{n:02d}" for n in range(1, 30)]
