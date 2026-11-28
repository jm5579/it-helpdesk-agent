"""Redact personal data and secrets from text before it reaches logs, traces or the audit log.

One redactor serves all three outputs (design §15). Patterns run in a fixed order so that a
token or card number is never half-eaten by the looser phone pattern.
"""

import re
from collections.abc import Collection

_TOKEN = re.compile(
    r"\beyJ[\w-]+\.[\w-]+\.[\w-]+"  # JWT
    r"|\bxox[abposr]-[\w-]+"  # Slack bot/user tokens
    r"|\bxapp-[\w-]+"  # Slack app-level tokens
)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_CARD_CANDIDATE = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")
_ID_NUMBER = re.compile(
    r"(?<![\w-])(?:\d{3}-\d{2}-\d{4}|\d{3}[- ]\d{3}[- ]\d{3})(?![\w-])"  # SSN, SIN
)
_PHONE = re.compile(r"(?<![\w+])(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}(?![\w])")


def _luhn_ok(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def _card(match: re.Match[str]) -> str:
    digits = re.sub(r"\D", "", match.group(0))
    return "[card]" if _luhn_ok(digits) else match.group(0)


def redact(text: str, *, keep_emails: Collection[str] = ()) -> str:
    keep = {e.lower() for e in keep_emails}
    text = _TOKEN.sub("[token]", text)
    text = _EMAIL.sub(lambda m: m.group(0) if m.group(0).lower() in keep else "[email]", text)
    text = _CARD_CANDIDATE.sub(_card, text)
    text = _ID_NUMBER.sub("[id-number]", text)
    return _PHONE.sub("[phone]", text)


def redact_value(value: object, *, keep_emails: Collection[str] = ()) -> object:
    """Redact every string inside dicts, lists and tuples. Keys and non-strings are left alone."""
    if isinstance(value, str):
        return redact(value, keep_emails=keep_emails)
    if isinstance(value, dict):
        return {k: redact_value(v, keep_emails=keep_emails) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_value(v, keep_emails=keep_emails) for v in value]
    if isinstance(value, tuple):
        return tuple(redact_value(v, keep_emails=keep_emails) for v in value)
    return value
