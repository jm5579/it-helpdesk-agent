"""Nothing private reaches the public repo: not in tracked files, not in commit metadata."""

import subprocess
from pathlib import Path

import pytest
from tests.support.private_names import KEY, private_names


def _git(*args: str) -> str:
    return subprocess.run(  # noqa: S603 - fixed git arguments, no user input
        ["git", *args],  # noqa: S607
        capture_output=True,
        check=True,
        text=True,
        encoding="utf-8",
    ).stdout


@pytest.fixture(scope="module")
def names() -> tuple[str, ...]:
    found = private_names()
    if not found:
        pytest.skip(f"{KEY} is not set; it lives only in the local, git-ignored .env")
    return found


def test_private_names_parse(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(KEY, raising=False)
    env_file = tmp_path / ".env"
    assert private_names(env_file) == ()
    env_file.write_text(f"{KEY}= Acme Corp ,globex,,ACME CORP\n", encoding="utf-8")
    assert private_names(env_file) == ("acme corp", "globex")
    monkeypatch.setenv(KEY, "initech")
    assert private_names(env_file) == ("initech",)


def test_no_private_names_in_tracked_files(names: tuple[str, ...]) -> None:
    hits = []
    for path in map(Path, filter(None, _git("ls-files", "-z").split("\0"))):
        if path.is_file():
            text = path.read_text(encoding="utf-8", errors="ignore").lower()
            hits += [f"{path}: {name}" for name in names if name in text]
    assert hits == []


def test_no_private_names_in_commit_metadata(names: tuple[str, ...]) -> None:
    hits = []
    log = _git("log", "-z", "--format=%h%n%an%n%ae%n%cn%n%ce%n%B")
    for commit in filter(None, log.split("\0")):
        text = commit.lower()
        hits += [f"{commit.split(chr(10), 1)[0]}: {name}" for name in names if name in text]
    assert hits == []
