"""Load knowledge base articles: Markdown files with YAML frontmatter.

    ---
    id: KB-0042
    title: Connect to VPN from home
    category: vpn
    visible_to: [/all-staff]
    ---
    ## Overview
    ...

`visible_to` lists the directory groups that may read the article. It becomes rows in
kb.article_groups, which Postgres row-level security checks on every read.
"""

import re
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

CATEGORIES = frozenset(
    {
        "accounts",
        "mfa",
        "vpn",
        "m365",
        "devices",
        "printers",
        "network",
        "security",
        "lifecycle",
        "access",
        "restricted",
    }
)
_KEYS = ("id", "title", "category", "visible_to")
_ID = re.compile(r"KB-\d{4}")


class ArticleError(ValueError):
    """An article file is malformed. The message names the file and the problem."""


@dataclass(frozen=True)
class Article:
    id: str
    title: str
    category: str
    visible_to: tuple[str, ...]
    body: str


def _parse(path: Path, known_groups: Collection[str]) -> Article:
    def fail(problem: str) -> ArticleError:
        return ArticleError(f"{path.name}: {problem}")

    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    if not text.startswith("---\n") or "\n---\n" not in text[3:]:
        raise fail("must start with YAML frontmatter between --- lines")
    front_text, body = text[4:].split("\n---\n", 1)
    try:
        front: Any = yaml.safe_load(front_text)
    except yaml.YAMLError as exc:
        raise fail(f"frontmatter is not valid YAML ({exc.__class__.__name__})") from exc
    if not isinstance(front, dict):
        raise fail("frontmatter must be a mapping")
    for key in front:
        if key not in _KEYS:
            raise fail(f"unexpected key {key}")
    for key in _KEYS:
        if key not in front:
            raise fail(f"missing key {key}")

    article_id, title, category, visible_to = (front[k] for k in _KEYS)
    if not isinstance(article_id, str) or not _ID.fullmatch(article_id):
        raise fail(r"id must match KB-\d{4}")
    if not isinstance(title, str) or not title.strip():
        raise fail("title must not be empty")
    if category not in CATEGORIES:
        raise fail(f"unknown category {category}")
    if not isinstance(visible_to, list) or not visible_to:
        raise fail("visible_to must not be empty")
    for group in visible_to:
        if group not in known_groups:
            raise fail(f"unknown group {group}")
    if not body.strip():
        raise fail("body must not be empty")
    return Article(article_id, title.strip(), category, tuple(visible_to), body.strip() + "\n")


def load_articles(directory: Path, known_groups: Collection[str]) -> list[Article]:
    """Load and validate every *.md file in `directory`, sorted by article id."""
    articles = [_parse(path, known_groups) for path in sorted(directory.glob("*.md"))]
    seen: set[str] = set()
    for article in articles:
        if article.id in seen:
            raise ArticleError(f"duplicate id {article.id}")
        seen.add(article.id)
    return sorted(articles, key=lambda a: a.id)
