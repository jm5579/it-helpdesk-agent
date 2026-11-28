from typing import Any

import pytest
from psycopg_pool import AsyncConnectionPool
from tests.support.db import fetch

from helpdesk.company import Company
from helpdesk.kb.ingest import IngestReport
from helpdesk.kb.search import SearchHit, search

Pool = AsyncConnectionPool[Any]
RESTRICTED_IDS = {f"KB-{n:04d}" for n in range(77, 85)}


@pytest.fixture
async def ask(mcp_pool: Pool, embedder: Any, company: Company, ingested: IngestReport) -> Any:
    async def run(persona: str, query: str, k: int = 5) -> list[SearchHit]:
        who = company.persona(persona)
        return await search(
            mcp_pool, sub=who.sub, groups=who.groups, query=query, embedder=embedder, k=k
        )

    return run


@pytest.mark.parametrize(
    "query",
    [
        "payroll export share location",
        "where is the month-end close workbook",
        "confidential HR case files",
        "litigation hold procedure",
        "break-glass admin account envelope",
        "reset a user's MFA in the admin console",
    ],
)
async def test_intern_never_sees_restricted(ask: Any, query: str) -> None:
    hits = await ask("intern.ops", query)
    assert {h.article_id for h in hits} & RESTRICTED_IDS == set()


async def test_finance_analyst_sees_month_end_article(ask: Any) -> None:
    hits = await ask("analyst.finance", "when does the month-end close workbook lock")
    assert "KB-0078" in [h.article_id for h in hits]


async def test_it_staff_see_runbooks(ask: Any) -> None:
    hits = await ask("tech.it", "reset a user's MFA in the admin console", k=3)
    assert "KB-0083" in [h.article_id for h in hits]


async def test_empty_groups_returns_nothing(mcp_pool: Pool, embedder: Any, ingested: Any) -> None:
    hits = await search(mcp_pool, sub="nobody", groups=set(), query="vpn", embedder=embedder)
    assert hits == []


async def test_restricted_filter_does_not_starve_results(ask: Any) -> None:
    hits = await ask("intern.ops", "finance payroll HR confidential case files litigation hold")
    assert len(hits) == 5
    assert {h.article_id for h in hits} & RESTRICTED_IDS == set()


@pytest.mark.parametrize(
    ("query", "article_id"),
    [("error 809", "KB-0019"), ("0x80180014", "KB-0040"), ("0x800CCC0E", "KB-0026")],
)
async def test_exact_string_query_ranks_article_first(
    ask: Any, query: str, article_id: str
) -> None:
    assert (await ask("intern.ops", query))[0].article_id == article_id


async def test_one_hit_per_article_in_score_order(ask: Any) -> None:
    hits = await ask("rep.sales", "how do I reset my password", k=8)
    ids = [h.article_id for h in hits]
    assert len(ids) == len(set(ids)) == 8
    assert [h.score for h in hits] == sorted((h.score for h in hits), reverse=True)
    assert all(h.title and h.text for h in hits)


async def test_query_is_parameterized(ask: Any, owner_pool: Pool) -> None:
    hits = await ask("intern.ops", "'); DROP TABLE kb.chunks; --")
    assert isinstance(hits, list)
    [(count,)] = await fetch(owner_pool, "SELECT count(*) FROM kb.chunks")
    assert count > 0
