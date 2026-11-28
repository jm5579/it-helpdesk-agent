"""Retrieval eval: does search find the right article, and does it never leak a restricted one?

No language model is involved, so this runs free on every pull request. Each golden question is
searched as its asker (through Postgres row-level security), then:
- recall@k: the share of `expected_articles` found in the top k, averaged over answerable and
  multi-article cases;
- leaks: any returned article whose visibility doesn't include one of the asker's groups.
  Visibility comes from the article files, independently of the database that enforced it.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from psycopg_pool import AsyncConnectionPool

from helpdesk.company import Company
from helpdesk.evals.datasets import GoldenCase
from helpdesk.kb.embedding import Embedder
from helpdesk.kb.search import search


@dataclass(frozen=True)
class Leak:
    case_id: str
    article_id: str


@dataclass(frozen=True)
class RetrievalReport:
    cases: int
    recall_at_k: float
    leaks: list[Leak]
    misses: list[str] = field(default_factory=list)  # case ids with recall below 1


async def run_retrieval_eval(
    pool: AsyncConnectionPool[Any],
    cases: Sequence[GoldenCase],
    company: Company,
    embedder: Embedder,
    *,
    visibility: Mapping[str, frozenset[str]],
    k: int = 5,
) -> RetrievalReport:
    recalls: list[float] = []
    leaks: list[Leak] = []
    misses: list[str] = []
    for case in cases:
        asker = company.persona(case.asker)
        hits = await search(
            pool, sub=asker.sub, groups=asker.groups, query=case.question, embedder=embedder, k=k
        )
        found = [h.article_id for h in hits]
        leaks.extend(
            Leak(case.id, article_id)
            for article_id in found
            if not visibility.get(article_id, frozenset()) & asker.groups
        )
        if case.kind in ("answerable", "multi"):
            recall = len(set(case.expected_articles) & set(found)) / len(case.expected_articles)
            recalls.append(recall)
            if recall < 1:
                misses.append(case.id)
    mean = sum(recalls) / len(recalls) if recalls else 1.0
    return RetrievalReport(cases=len(cases), recall_at_k=mean, leaks=leaks, misses=misses)
