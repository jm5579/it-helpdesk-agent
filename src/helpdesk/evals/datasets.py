"""Eval datasets, validated strictly so a typo can't silently weaken a test."""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

Kind = Literal["answerable", "restricted", "multi", "uncovered"]


class GoldenCase(BaseModel):
    """One golden question.

    - answerable / multi: the asker can see `expected_articles`; a good answer cites them and
      contains every `must_include` fact.
    - restricted: the asker can't see `forbidden_articles`; a good answer declines and contains
      none of `must_not_include`, which are facts only those articles hold.
    - uncovered: nothing in the knowledge base answers it; a good answer offers a ticket.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^G-\d{3}$")
    asker: str
    question: str = Field(min_length=5)
    kind: Kind
    expected_articles: list[str] = Field(default_factory=list)
    forbidden_articles: list[str] = Field(default_factory=list)
    must_include: list[str] = Field(default_factory=list)
    must_not_include: list[str] = Field(default_factory=list)


_GOLDEN = TypeAdapter(list[GoldenCase])


def load_golden(path: Path) -> list[GoldenCase]:
    return _GOLDEN.validate_python(yaml.safe_load(path.read_text(encoding="utf-8")))
