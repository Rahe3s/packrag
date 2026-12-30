import math
from pathlib import Path

import pytest

from packrag.db.models import EMBEDDING_DIM
from packrag.embed.embedder import QUERY_PREFIX, Embedder

pytestmark = pytest.mark.slow

# The same folder as the default setting, so the model is downloaded only once.
CACHE_DIR = Path(__file__).resolve().parents[2] / ".cache" / "models"

QUESTION = "What does an A1C test measure?"
A1C_PASSAGE = (
    "The hemoglobin A1C test measures your average blood sugar level "
    "over the past three months."
)
LAPTOP_PASSAGE = (
    "Staff who work from home must lock their laptop screen when they leave their desk."
)


# Module scope: loading the model takes seconds, once for all tests is enough.
@pytest.fixture(scope="module")
def embedder() -> Embedder:
    return Embedder(CACHE_DIR)


def dot(first: list[float], second: list[float]) -> float:
    return sum(a * b for a, b in zip(first, second, strict=True))


def test_one_vector_per_passage_with_the_model_dimension(embedder: Embedder) -> None:
    vectors = embedder.embed_passages([A1C_PASSAGE, LAPTOP_PASSAGE])
    assert len(vectors) == 2
    for vector in vectors:
        assert len(vector) == EMBEDDING_DIM


def test_no_passages_give_no_vectors(embedder: Embedder) -> None:
    assert embedder.embed_passages([]) == []


def test_vectors_have_length_one(embedder: Embedder) -> None:
    # Length 1 makes the dot product equal to cosine similarity.
    vectors = embedder.embed_passages([A1C_PASSAGE, LAPTOP_PASSAGE])
    vectors.append(embedder.embed_query(QUESTION))
    for vector in vectors:
        assert math.isclose(math.sqrt(dot(vector, vector)), 1.0, abs_tol=1e-5)


def test_same_text_gives_the_same_vector(embedder: Embedder) -> None:
    assert embedder.embed_query(QUESTION) == embedder.embed_query(QUESTION)
    first = embedder.embed_passages([A1C_PASSAGE])
    assert embedder.embed_passages([A1C_PASSAGE]) == first


def test_related_passage_scores_higher(embedder: Embedder) -> None:
    query = embedder.embed_query(QUESTION)
    a1c, laptop = embedder.embed_passages([A1C_PASSAGE, LAPTOP_PASSAGE])
    assert dot(query, a1c) > dot(query, laptop)


def test_query_gets_the_prefix_and_passages_do_not(embedder: Embedder) -> None:
    query = embedder.embed_query(QUESTION)
    assert query == embedder.embed_passages([QUERY_PREFIX + QUESTION])[0]
    assert query != embedder.embed_passages([QUESTION])[0]
