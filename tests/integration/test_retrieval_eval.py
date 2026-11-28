from pathlib import Path
from typing import Any

from helpdesk.company import Company
from helpdesk.evals.datasets import GoldenCase, load_golden
from helpdesk.evals.retrieval import run_retrieval_eval
from helpdesk.kb.articles import Article
from helpdesk.kb.ingest import IngestReport


async def test_retrieval_eval_reports_zero_leaks(
    mcp_pool: Any, embedder: Any, company: Company, corpus: list[Article], ingested: IngestReport
) -> None:
    cases = load_golden(Path("evals/golden.yaml"))
    visibility = {a.id: frozenset(a.visible_to) for a in corpus}
    report = await run_retrieval_eval(mcp_pool, cases, company, embedder, visibility=visibility)
    assert report.cases == 100
    assert report.leaks == []
    assert 0.0 <= report.recall_at_k <= 1.0


async def test_leak_detection_works(
    mcp_pool: Any, embedder: Any, company: Company, corpus: list[Article], ingested: IngestReport
) -> None:
    # Pretend the VPN article is finance-only: an intern who retrieves it is then a "leak".
    # Articles missing from the visibility map would count as leaks too (fail-safe), so start
    # from the real map and change just this one.
    case = GoldenCase(
        id="G-900",
        asker="intern.ops",
        question="vpn error 809",
        kind="answerable",
        expected_articles=["KB-0019"],
        must_include=["SSL"],
    )
    visibility = {a.id: frozenset(a.visible_to) for a in corpus}
    visibility["KB-0019"] = frozenset({"/departments/finance"})
    report = await run_retrieval_eval(mcp_pool, [case], company, embedder, visibility=visibility)
    assert [(leak.case_id, leak.article_id) for leak in report.leaks] == [("G-900", "KB-0019")]
