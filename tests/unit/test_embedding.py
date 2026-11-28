import math

import pytest

from helpdesk.kb.embedding import FastEmbedder, HashEmbedder


def _cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))  # both are unit length


def test_hash_embedder_deterministic_and_normalized() -> None:
    e = HashEmbedder()
    v = e.embed_query("vpn error 809")
    assert e.dim == 384
    assert len(v) == 384
    assert v == HashEmbedder().embed_query("vpn error 809")
    assert math.isclose(sum(x * x for x in v), 1.0, rel_tol=1e-9)


def test_hash_embedder_shared_words_score_higher() -> None:
    e = HashEmbedder()
    query = e.embed_query("vpn error 809")
    related, unrelated = e.embed_passages(["error 809 when the vpn connects", "printer toner"])
    assert _cosine(query, related) > _cosine(query, unrelated)


def test_hash_embedder_handles_empty_text() -> None:
    v = HashEmbedder().embed_query("")
    assert math.isclose(sum(x * x for x in v), 1.0, rel_tol=1e-9)


@pytest.mark.slow
def test_fastembedder_dimension_and_ranking() -> None:
    e = FastEmbedder()
    query = e.embed_query("how do I fix vpn error 809")
    related, unrelated = e.embed_passages(
        [
            "Error 809 means Tidewell Connect couldn't reach the VPN gateway.",
            "Toner is ordered and replaced by Facilities.",
        ]
    )
    assert e.dim == len(query) == len(related) == 384
    assert _cosine(query, related) > _cosine(query, unrelated)
