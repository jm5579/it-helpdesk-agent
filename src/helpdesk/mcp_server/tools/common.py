"""Input types and output helpers shared by the tools."""

import re
from typing import Annotated

from pydantic import BeforeValidator, ConfigDict, StringConstraints

STRICT = ConfigDict(extra="forbid")

_INVISIBLE = re.compile(r"[​-‍﻿]")


def _clean(value: object) -> object:
    """Drop zero-width characters and surrounding whitespace before length checks."""
    return _INVISIBLE.sub("", value).strip() if isinstance(value, str) else value


Query = Annotated[str, BeforeValidator(_clean), StringConstraints(min_length=3, max_length=500)]
Title = Annotated[str, BeforeValidator(_clean), StringConstraints(min_length=5, max_length=120)]
Description = Annotated[
    str, BeforeValidator(_clean), StringConstraints(min_length=1, max_length=4000)
]
Justification = Annotated[
    str, BeforeValidator(_clean), StringConstraints(min_length=10, max_length=500)
]
GroupPath = Annotated[str, BeforeValidator(_clean), StringConstraints(min_length=3, max_length=120)]


def untrusted(source: str, text: str) -> str:
    """Wrap third-party text so the model sees it as data. Angle brackets are escaped, so the
    text can't close the wrapper early or open a fake one."""
    escaped = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return f'<untrusted source="{source}">{escaped}</untrusted>'
