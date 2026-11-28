"""Load articles into Postgres: articles, their visibility groups, and embedded chunks.

Runs as the table owner, inside one transaction. Each article's old rows are deleted (the
foreign keys cascade to groups and chunks) and written again, so re-running is safe and a changed
`visible_to` takes effect immediately.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from psycopg import AsyncConnection

from helpdesk.kb.articles import Article
from helpdesk.kb.chunking import Chunk, chunk_article
from helpdesk.kb.embedding import Embedder, to_pgvector


@dataclass(frozen=True)
class IngestReport:
    articles: int
    chunks: int


def _passage(article: Article, chunk: Chunk) -> str:
    return f"{article.title}. {chunk.heading}. {chunk.text}"


async def ingest(
    conn: AsyncConnection[Any], articles: Sequence[Article], embedder: Embedder
) -> IngestReport:
    pairs = [(a, c) for a in articles for c in chunk_article(a)]
    vectors = embedder.embed_passages([_passage(a, c) for a, c in pairs])
    async with conn.transaction():
        for article in articles:
            await conn.execute("DELETE FROM kb.articles WHERE id = %s", (article.id,))
            await conn.execute(
                "INSERT INTO kb.articles (id, title, category, body) VALUES (%s, %s, %s, %s)",
                (article.id, article.title, article.category, article.body),
            )
            async with conn.cursor() as cur:
                await cur.executemany(
                    "INSERT INTO kb.article_groups (article_id, group_path) VALUES (%s, %s)",
                    [(article.id, group) for group in article.visible_to],
                )
        async with conn.cursor() as cur:
            await cur.executemany(
                "INSERT INTO kb.chunks (article_id, ordinal, heading, text, embedding, tsv)"
                " VALUES (%s, %s, %s, %s, %s::vector, to_tsvector('english', %s))",
                [
                    (a.id, c.ordinal, c.heading, c.text, to_pgvector(v), _passage(a, c))
                    for (a, c), v in zip(pairs, vectors, strict=True)
                ],
            )
    return IngestReport(articles=len(articles), chunks=len(pairs))
