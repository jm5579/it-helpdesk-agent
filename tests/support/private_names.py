"""Real names that must never appear in this repo: employers, clients, people.

The names are private themselves, so they never live in the repo. Set HELPDESK_PRIVATE_DENYLIST
(comma-separated) in the environment or in the git-ignored .env. Without it, the checks that use
these names skip.
"""

import os
from pathlib import Path

from dotenv import dotenv_values

KEY = "HELPDESK_PRIVATE_DENYLIST"


def private_names(env_file: Path = Path(".env")) -> tuple[str, ...]:
    raw = os.environ.get(KEY)
    if raw is None and env_file.is_file():
        raw = dotenv_values(env_file).get(KEY)
    return tuple(sorted({n.strip().lower() for n in (raw or "").split(",") if n.strip()}))
