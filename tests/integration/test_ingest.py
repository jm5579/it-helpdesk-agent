from typing import Any

from psycopg_pool import AsyncConnectionPool
from tests.support.db import fetch

from helpdesk.company import Company
from helpdesk.company.store import load_devices
from helpdesk.kb.articles import Article
from helpdesk.kb.ingest import IngestReport, ingest

Pool = AsyncConnectionPool[Any]


async def test_ingest_is_idempotent(
    owner_pool: Pool, corpus: list[Article], embedder: Any, ingested: IngestReport
) -> None:
    async with owner_pool.connection() as conn:
        again = await ingest(conn, corpus, embedder)
    assert again == ingested
    assert ingested.articles == len(corpus) == 84
    assert ingested.chunks >= ingested.articles
    corpus_ids = [a.id for a in corpus]
    [(chunks,)] = await fetch(
        owner_pool, "SELECT count(*) FROM kb.chunks WHERE article_id = ANY(%s)", (corpus_ids,)
    )
    assert chunks == ingested.chunks


async def test_ingested_rows_are_complete(
    owner_pool: Pool, corpus: list[Article], ingested: IngestReport
) -> None:
    corpus_ids = [a.id for a in corpus]
    [(bad,)] = await fetch(
        owner_pool,
        "SELECT count(*) FROM kb.chunks WHERE article_id = ANY(%s)"
        " AND (vector_dims(embedding) <> 384 OR tsv = ''::tsvector OR text = '')",
        (corpus_ids,),
    )
    assert bad == 0
    [(groups,)] = await fetch(
        owner_pool,
        "SELECT count(*) FROM kb.article_groups WHERE article_id = ANY(%s)",
        (corpus_ids,),
    )
    assert groups == sum(len(a.visible_to) for a in corpus)


async def test_ingest_replaces_changed_visibility(owner_pool: Pool, embedder: Any) -> None:
    first = Article("KB-0950", "Temp", "access", ("/all-staff",), "## Steps\n\nDo the thing.\n")
    changed = Article("KB-0950", "Temp", "access", ("/roles/it-staff",), "## Steps\n\nNew.\n")
    async with owner_pool.connection() as conn:
        await ingest(conn, [first], embedder)
        await ingest(conn, [changed], embedder)
    rows = await fetch(
        owner_pool, "SELECT group_path FROM kb.article_groups WHERE article_id = 'KB-0950'"
    )
    assert rows == [("/roles/it-staff",)]
    [(text,)] = await fetch(owner_pool, "SELECT text FROM kb.chunks WHERE article_id = 'KB-0950'")
    assert text == "New."


async def test_load_devices_is_idempotent(owner_pool: Pool, company: Company) -> None:
    async with owner_pool.connection() as conn:
        first = await load_devices(conn, company.devices)
        second = await load_devices(conn, company.devices)
    assert first == second == len(company.devices)
    ids = [d.id for d in company.devices]
    [(count,)] = await fetch(
        owner_pool, "SELECT count(*) FROM inventory.devices WHERE id = ANY(%s)", (ids,)
    )
    assert count == len(company.devices)
