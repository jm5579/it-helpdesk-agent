"""A memoizing embedder wrapper so the real model embeds each text once per test session."""

from collections.abc import Sequence

from helpdesk.kb.embedding import Embedder


class MemoEmbedder:
    def __init__(self, inner: Embedder) -> None:
        self._inner = inner
        self._passages: dict[str, list[float]] = {}
        self._queries: dict[str, list[float]] = {}

    @property
    def dim(self) -> int:
        return self._inner.dim

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]:
        missing = [t for t in dict.fromkeys(texts) if t not in self._passages]
        if missing:
            self._passages.update(zip(missing, self._inner.embed_passages(missing), strict=True))
        return [self._passages[t] for t in texts]

    def embed_query(self, text: str) -> list[float]:
        if text not in self._queries:
            self._queries[text] = self._inner.embed_query(text)
        return self._queries[text]
