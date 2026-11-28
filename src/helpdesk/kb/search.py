"""Hybrid knowledge base search, run as the employee so Postgres row-level security filters it.

Two candidate lists are merged with reciprocal rank fusion (RRF):
- vector similarity (HNSW, cosine) for meaning: "my laptop can't reach the office network";
- full-text search for exact strings IT questions are full of: "error 809", "0x80180014".

RLS removes rows the employee can't see *after* the index scan. `hnsw.iterative_scan` keeps
the HNSW scan going until enough visible rows are found, so a restricted-heavy query still
returns a full page of results instead of an empty one.
"""

from collections.abc import Collection
from dataclasses import dataclass
from typing import Any

from psycopg_pool import AsyncConnectionPool

from helpdesk.db.scope import scoped
from helpdesk.kb.embedding import Embedder, to_pgvector

CANDIDATES = 20
RRF_K = 60

_SQL = """
WITH vec AS (
    SELECT id, row_number() OVER (ORDER BY dist) AS rank
    FROM (
        SELECT id, embedding <=> %(q)s::vector AS dist
        FROM kb.chunks ORDER BY dist LIMIT %(n)s
    ) nearest
), fts AS (
    SELECT id, row_number() OVER (ORDER BY score DESC) AS rank
    FROM (
        SELECT c.id, ts_rank_cd(c.tsv, query) AS score
        FROM kb.chunks c, websearch_to_tsquery('english', %(text)s) AS query
        WHERE c.tsv @@ query ORDER BY score DESC LIMIT %(n)s
    ) matched
), fused AS (
    SELECT id, sum(1.0 / (%(k)s + rank)) AS score
    FROM (SELECT * FROM vec UNION ALL SELECT * FROM fts) ranked
    GROUP BY id
)
SELECT c.article_id, a.title, c.heading, c.text, f.score::float8
FROM fused f
JOIN kb.chunks c ON c.id = f.id
JOIN kb.articles a ON a.id = c.article_id
ORDER BY f.score DESC, c.article_id, c.ordinal
"""


@dataclass(frozen=True)
class SearchHit:
    article_id: str
    title: str
    heading: str
    text: str
    score: float


async def search(
    pool: AsyncConnectionPool[Any],
    *,
    sub: str,
    groups: Collection[str],
    query: str,
    embedder: Embedder,
    k: int = 5,
) -> list[SearchHit]:
    """Return up to `k` hits, one (the best chunk) per article, visible to `groups` only."""
    vector = to_pgvector(embedder.embed_query(query))
    async with scoped(pool, sub=sub, groups=groups) as conn:
        await conn.execute("SET LOCAL hnsw.iterative_scan = relaxed_order")
        await conn.execute("SET LOCAL hnsw.ef_search = 100")
        cur = await conn.execute(_SQL, {"q": vector, "text": query, "n": CANDIDATES, "k": RRF_K})
        rows = await cur.fetchall()
    best: dict[str, SearchHit] = {}
    for article_id, title, heading, text, score in rows:
        if article_id not in best:
            best[article_id] = SearchHit(article_id, title, heading, text, float(score))
    return list(best.values())[:k]
