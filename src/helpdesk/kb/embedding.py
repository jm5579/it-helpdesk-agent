"""Text embeddings for KB search.

`FastEmbedder` runs BAAI/bge-small-en-v1.5 locally through fastembed (ONNX on CPU): no API key,
the same vectors on every machine, and fast enough for GitHub's standard runners.
`HashEmbedder` is a tiny deterministic stand-in for unit tests that don't need real semantics.
"""

import hashlib
import math
import re
from collections.abc import Sequence
from typing import Any, Protocol

DIM = 384


class Embedder(Protocol):
    @property
    def dim(self) -> int: ...

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class FastEmbedder:
    def __init__(self, model_name: str = "BAAI/bge-small-en-v1.5") -> None:
        from fastembed import TextEmbedding  # heavy import, deferred until a model is needed

        self._model: Any = TextEmbedding(model_name=model_name)

    @property
    def dim(self) -> int:
        return DIM

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]:
        return [vector.tolist() for vector in self._model.passage_embed(list(texts))]

    def embed_query(self, text: str) -> list[float]:
        return [float(x) for x in next(iter(self._model.query_embed(text)))]


class HashEmbedder:
    """Bag-of-words feature hashing, L2-normalized. Shared words mean higher cosine similarity."""

    def __init__(self, dim: int = DIM) -> None:
        self._dim = dim

    @property
    def dim(self) -> int:
        return self._dim

    def _vector(self, text: str) -> list[float]:
        vector = [0.0] * self._dim
        for token in re.findall(r"[a-z0-9]+", text.lower()):
            digest = hashlib.blake2b(token.encode(), digest_size=8).digest()
            index = int.from_bytes(digest[:4], "little") % self._dim
            vector[index] += 1.0 if digest[4] % 2 == 0 else -1.0
        norm = math.sqrt(sum(x * x for x in vector))
        if norm == 0.0:
            vector[0] = 1.0
            return vector
        return [x / norm for x in vector]

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._vector(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)


def to_pgvector(vector: Sequence[float]) -> str:
    """pgvector's text format, so callers can pass embeddings as `%s::vector`."""
    return "[" + ",".join(format(x, ".7g") for x in vector) + "]"
