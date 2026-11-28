import pytest

from helpdesk.redaction import redact, redact_value


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("mail maya.chen@tidewell.example now", "mail [email] now"),
        ("call +1 (416) 555-0199", "call [phone]"),
        ("call 416.555.0199 or 4165550199", "call [phone] or [phone]"),
        ("card 4111 1111 1111 1111", "card [card]"),  # Luhn-valid
        ("order 4111 1111 1111 1112", "order 4111 1111 1111 1112"),  # Luhn-invalid stays
        ("SIN 046-454-286 / SSN 123-45-6789", "SIN [id-number] / SSN [id-number]"),
        ("Bearer eyJhbGciOi.eyJzdWIiOi.c2lnbmF0dXJl", "Bearer [token]"),
        ("xoxb-123-456-abc and xapp-1-A0-xyz", "[token] and [token]"),
        (
            "ticket 48213 opened 2026-11-27",
            "ticket 48213 opened 2026-11-27",
        ),  # ordinary numbers stay
        ("", ""),
    ],
)
def test_redact(raw: str, expected: str) -> None:
    assert redact(raw) == expected


def test_keep_emails_case_insensitive() -> None:
    kept = redact("from Intern.Ops@Tidewell.example", keep_emails={"intern.ops@tidewell.example"})
    assert kept == "from Intern.Ops@Tidewell.example"


def test_keep_emails_only_keeps_listed_addresses() -> None:
    text = "intern.ops@tidewell.example cc boss@tidewell.example"
    assert redact(text, keep_emails={"intern.ops@tidewell.example"}) == (
        "intern.ops@tidewell.example cc [email]"
    )


def test_redact_value_walks_structures() -> None:
    value = {"a": ["x@y.example", 3], "b": ("+1 416 555 0199",), "c": None}
    assert redact_value(value) == {"a": ["[email]", 3], "b": ("[phone]",), "c": None}


def test_redact_value_leaves_keys_alone() -> None:
    assert redact_value({"boss@tidewell.example": "ok"}) == {"boss@tidewell.example": "ok"}
