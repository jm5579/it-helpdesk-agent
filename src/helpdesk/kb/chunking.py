"""Split an article into heading-scoped chunks small enough to embed and cite.

Each `## ` section becomes one chunk when it fits in `max_words`; longer sections are split on
paragraph boundaries, and a single over-long paragraph is split by words. Text before the first
heading is filed under "Overview". Headings are kept apart from the text so citations can name
the section.
"""

from dataclasses import dataclass

from helpdesk.kb.articles import Article


@dataclass(frozen=True)
class Chunk:
    ordinal: int
    heading: str
    text: str


def _sections(body: str) -> list[tuple[str, str]]:
    sections: list[tuple[str, list[str]]] = [("Overview", [])]
    for line in body.splitlines():
        if line.startswith("## "):
            sections.append((line[3:].strip(), []))
        else:
            sections[-1][1].append(line)
    return [(heading, "\n".join(lines).strip()) for heading, lines in sections]


def _pieces(text: str, max_words: int) -> list[str]:
    pieces: list[str] = []
    current: list[str] = []
    count = 0
    for paragraph in (p.strip() for p in text.split("\n\n")):
        if not paragraph:
            continue
        words = paragraph.split()
        if len(words) > max_words:
            if current:
                pieces.append("\n\n".join(current))
                current, count = [], 0
            for i in range(0, len(words), max_words):
                pieces.append(" ".join(words[i : i + max_words]))
            continue
        if count + len(words) > max_words and current:
            pieces.append("\n\n".join(current))
            current, count = [], 0
        current.append(paragraph)
        count += len(words)
    if current:
        pieces.append("\n\n".join(current))
    return pieces


def chunk_article(article: Article, *, max_words: int = 220) -> list[Chunk]:
    chunks: list[Chunk] = []
    for heading, text in _sections(article.body):
        for piece in _pieces(text, max_words):
            chunks.append(Chunk(len(chunks), heading, piece))
    return chunks
