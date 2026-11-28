"""Input types and output helpers shared by the tools."""

import unicodedata
from typing import Annotated

from pydantic import BeforeValidator, ConfigDict, StringConstraints

STRICT = ConfigDict(extra="forbid")

_KEEP_CONTROLS = {"\n", "\t"}


def _clean(value: object) -> object:
    """Drop invisible format characters before length checks and storage.

    That covers zero-width spaces, soft hyphens, word joiners and the bidi controls (Unicode
    category Cf), plus control characters other than newline and tab. A right-to-left override
    could otherwise make the justification an approver reads look different from what's stored.
    """
    if not isinstance(value, str):
        return value
    kept = (
        ch
        for ch in value.replace("\r\n", "\n")
        if ch in _KEEP_CONTROLS or unicodedata.category(ch) not in ("Cf", "Cc")
    )
    return "".join(kept).strip()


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
