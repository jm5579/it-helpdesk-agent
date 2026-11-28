from pathlib import Path
from typing import Any

import pytest
import yaml

from helpdesk.kb.articles import Article, ArticleError, load_articles
from helpdesk.kb.chunking import chunk_article

FIXTURES = Path(__file__).parent / "fixtures" / "kb"
KNOWN = {"/all-staff", "/departments/finance"}
VALID_FRONT: dict[str, Any] = {
    "id": "KB-0100",
    "title": "A title",
    "category": "vpn",
    "visible_to": ["/all-staff"],
}


def _write(directory: Path, name: str, front: dict[str, Any], body: str = "Body.\n") -> None:
    text = f"---\n{yaml.safe_dump(front, sort_keys=False)}---\n{body}"
    (directory / name).write_text(text, encoding="utf-8")


def test_loads_and_sorts() -> None:
    articles = load_articles(FIXTURES, KNOWN)
    assert [a.id for a in articles] == ["KB-0001", "KB-0002", "KB-0003"]
    vpn = articles[1]
    assert vpn.title == "VPN error 809"
    assert vpn.category == "vpn"
    assert vpn.visible_to == ("/all-staff",)
    assert vpn.body.startswith("## Overview")
    assert articles[2].visible_to == ("/departments/finance",)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"id": "KB-1"}, r"id must match KB-\\d\{4\}"),
        ({"visible_to": []}, "visible_to must not be empty"),
        ({"visible_to": ["/nope"]}, "unknown group /nope"),
        ({"category": "misc"}, "unknown category misc"),
        ({"title": ""}, "title must not be empty"),
        ({"owner": "someone"}, "unexpected key owner"),
    ],
)
def test_rejects_bad_frontmatter(tmp_path: Path, change: dict[str, Any], message: str) -> None:
    _write(tmp_path, "bad.md", VALID_FRONT | change)
    with pytest.raises(ArticleError, match=message):
        load_articles(tmp_path, KNOWN)


def test_rejects_missing_key(tmp_path: Path) -> None:
    _write(tmp_path, "bad.md", {k: v for k, v in VALID_FRONT.items() if k != "category"})
    with pytest.raises(ArticleError, match="missing key category"):
        load_articles(tmp_path, KNOWN)


def test_rejects_missing_frontmatter(tmp_path: Path) -> None:
    (tmp_path / "bad.md").write_text("# Just a heading\n", encoding="utf-8")
    with pytest.raises(ArticleError, match="frontmatter"):
        load_articles(tmp_path, KNOWN)


def test_malformed_yaml_names_the_file(tmp_path: Path) -> None:
    text = "---\nid: KB-0100\ntitle: Teams meetings: no audio\ncategory: m365\n"
    text += "visible_to: [/all-staff]\n---\nBody.\n"
    (tmp_path / "KB-0100-teams.md").write_text(text, encoding="utf-8")
    with pytest.raises(ArticleError, match=r"KB-0100-teams\.md: frontmatter is not valid YAML"):
        load_articles(tmp_path, KNOWN)


def test_rejects_empty_body(tmp_path: Path) -> None:
    _write(tmp_path, "bad.md", VALID_FRONT, body="\n  \n")
    with pytest.raises(ArticleError, match="body must not be empty"):
        load_articles(tmp_path, KNOWN)


def test_duplicate_ids_rejected(tmp_path: Path) -> None:
    _write(tmp_path, "a.md", VALID_FRONT)
    _write(tmp_path, "b.md", VALID_FRONT)
    with pytest.raises(ArticleError, match="duplicate id KB-0100"):
        load_articles(tmp_path, KNOWN)


def _two_sections_one_long() -> Article:
    long_paragraphs = "\n\n".join(" ".join(f"step{p}word{w}" for w in range(90)) for p in range(5))
    body = f"## Before you start\n\nCharge your laptop.\n\n## Steps\n\n{long_paragraphs}\n"
    return Article("KB-0200", "Long article", "devices", ("/all-staff",), body)


def test_chunks_follow_headings_and_size() -> None:
    chunks = chunk_article(_two_sections_one_long())
    assert [c.heading for c in chunks] == ["Before you start", "Steps", "Steps", "Steps"]
    assert chunks[0].text == "Charge your laptop."
    assert all(len(c.text.split()) <= 220 for c in chunks)
    assert all(not c.text.startswith("##") for c in chunks)  # headings are stored separately
    assert [c.ordinal for c in chunks] == [0, 1, 2, 3]
    # Every word of the long section survives, in order, across its chunks.
    steps_words = " ".join(c.text for c in chunks[1:]).split()
    assert steps_words == [f"step{p}word{w}" for p in range(5) for w in range(90)]


def test_text_before_first_heading_is_overview() -> None:
    article = load_articles(FIXTURES, KNOWN)[0]
    chunks = chunk_article(article)
    assert chunks[0].heading == "Overview"
    assert chunks[0].text == "Use the self-service portal to reset a forgotten password."
    assert chunks[1].heading == "Steps"


def test_single_paragraph_longer_than_limit_is_split() -> None:
    body = "## Steps\n\n" + " ".join(f"w{i}" for i in range(500)) + "\n"
    chunks = chunk_article(Article("KB-0201", "t", "devices", ("/all-staff",), body))
    assert [len(c.text.split()) for c in chunks] == [220, 220, 60]
