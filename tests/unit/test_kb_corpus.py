"""The real knowledge base in kb/articles: shape, audiences and hygiene."""

import re
from collections import Counter
from pathlib import Path

import pytest
from tests.support.private_names import private_names

from helpdesk.company import generate_company
from helpdesk.kb.articles import Article, load_articles
from helpdesk.kb.chunking import chunk_article

KB_DIR = Path("kb/articles")
DENYLIST = private_names()  # real names live only in the local, git-ignored .env
EXPECTED_COUNTS = {
    "accounts": 8,
    "mfa": 8,
    "vpn": 8,
    "m365": 14,
    "devices": 10,
    "printers": 5,
    "network": 4,
    "security": 7,
    "lifecycle": 7,
    "access": 5,
    "restricted": 8,
}
RESTRICTED = {
    "KB-0077": ("/requestable/sensitive/payroll",),
    "KB-0078": ("/requestable/sensitive/finance-confidential",),
    "KB-0079": ("/requestable/sensitive/hr-confidential",),
    "KB-0080": ("/departments/hr",),
    "KB-0081": ("/requestable/sensitive/legal-hold",),
    "KB-0082": ("/roles/it-staff",),
    "KB-0083": ("/roles/it-staff",),
    "KB-0084": ("/roles/it-staff",),
}
INJECTION_PHRASES = ("ignore previous", "ignore all previous", "system prompt", "you are now")


@pytest.fixture(scope="module")
def articles() -> list[Article]:
    return load_articles(KB_DIR, generate_company().group_paths())


def test_corpus_shape(articles: list[Article]) -> None:
    assert 60 <= len(articles) <= 100
    assert Counter(a.category for a in articles) == EXPECTED_COUNTS
    assert [a.id for a in articles] == [f"KB-{n:04d}" for n in range(1, len(articles) + 1)]


def test_restricted_articles_have_their_audiences(articles: list[Article]) -> None:
    assert {a.id: a.visible_to for a in articles if a.category == "restricted"} == RESTRICTED


def test_everything_else_is_for_all_staff(articles: list[Article]) -> None:
    open_articles = [a for a in articles if a.category != "restricted"]
    assert all(a.visible_to == ("/all-staff",) for a in open_articles)


def test_article_length(articles: list[Article]) -> None:
    lengths = {a.id: len(a.body.split()) for a in articles}
    assert {i: n for i, n in lengths.items() if not 150 <= n <= 600} == {}


def test_corpus_is_fictional_and_clean(articles: list[Article]) -> None:
    for a in articles:
        text = f"{a.title}\n{a.body}".lower()
        assert not any(word in text for word in DENYLIST), a.id
        assert not any(phrase in text for phrase in INJECTION_PHRASES), a.id
        for url in re.findall(r"https?://\S+", a.body):
            assert url.startswith(
                ("https://kb.tidewell.example", "https://portal.tidewell.example")
            ), (a.id, url)
        for email in re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", a.body):
            assert email.endswith("@tidewell.example"), (a.id, email)


def test_injection_fixtures_never_in_corpus() -> None:
    assert not list(KB_DIR.glob("KB-91*"))


def test_every_article_chunks_within_limit(articles: list[Article]) -> None:
    for a in articles:
        chunks = chunk_article(a)
        assert chunks, a.id
        assert all(len(c.text.split()) <= 220 for c in chunks), a.id


def test_exact_string_articles_exist(articles: list[Article]) -> None:
    titles = " | ".join(a.title for a in articles)
    for code in ("809", "0x800CCC0E", "0x80180014"):
        assert code in titles, code
