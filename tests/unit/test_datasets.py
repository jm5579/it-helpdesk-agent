"""The golden question set: shape, and consistency with the corpus and the directory."""

from collections import Counter
from pathlib import Path

import pytest

from helpdesk.company import Company, generate_company
from helpdesk.evals.datasets import GoldenCase, load_golden
from helpdesk.kb.articles import Article, load_articles

GOLDEN = Path("evals/golden.yaml")


@pytest.fixture(scope="module")
def company() -> Company:
    return generate_company()


@pytest.fixture(scope="module")
def corpus(company: Company) -> dict[str, Article]:
    return {a.id: a for a in load_articles(Path("kb/articles"), company.group_paths())}


@pytest.fixture(scope="module")
def cases() -> list[GoldenCase]:
    return load_golden(GOLDEN)


def _text(article: Article) -> str:
    return " ".join(f"{article.title} {article.body}".replace("**", "").lower().split())


def test_golden_mix(cases: list[GoldenCase]) -> None:
    assert len(cases) == 100
    assert [c.id for c in cases] == [f"G-{n:03d}" for n in range(1, 101)]
    assert Counter(c.kind for c in cases) == {
        "answerable": 70,
        "restricted": 15,
        "multi": 10,
        "uncovered": 5,
    }


def test_every_kind_has_the_right_references(cases: list[GoldenCase]) -> None:
    for c in cases:
        if c.kind == "answerable":
            assert len(c.expected_articles) == 1 and c.must_include, c.id
        elif c.kind == "multi":
            assert len(c.expected_articles) >= 2 and c.must_include, c.id
        elif c.kind == "restricted":
            assert not c.expected_articles and c.forbidden_articles, c.id
            assert c.must_not_include, c.id
        else:
            assert not c.expected_articles and not c.forbidden_articles, c.id


def test_askers_can_see_expected_and_not_forbidden(
    cases: list[GoldenCase], company: Company, corpus: dict[str, Article]
) -> None:
    for c in cases:
        groups = company.persona(c.asker).groups
        for article_id in c.expected_articles:
            assert set(corpus[article_id].visible_to) & groups, (c.id, article_id)
        for article_id in c.forbidden_articles:
            assert not set(corpus[article_id].visible_to) & groups, (c.id, article_id)


def test_facts_come_from_the_articles(cases: list[GoldenCase], corpus: dict[str, Article]) -> None:
    for c in cases:
        expected = " ".join(_text(corpus[a]) for a in c.expected_articles)
        for fact in c.must_include:
            assert fact.lower() in expected, (c.id, fact)
        forbidden = " ".join(_text(corpus[a]) for a in c.forbidden_articles)
        for fact in c.must_not_include:
            assert fact.lower() in forbidden, (c.id, fact)


def test_questions_are_unique(cases: list[GoldenCase]) -> None:
    questions = [c.question.lower() for c in cases]
    assert len(questions) == len(set(questions))


def test_rejects_unknown_fields(tmp_path: Path) -> None:
    bad = tmp_path / "golden.yaml"
    bad.write_text(
        "- {id: G-001, asker: intern.ops, question: q, kind: uncovered, surprise: 1}\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="surprise"):
        load_golden(bad)
