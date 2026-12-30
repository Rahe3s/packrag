"""Turn text into vectors with one fixed embedding model, never a substitute."""

from pathlib import Path

from fastembed import TextEmbedding

# Vectors from two different models cannot be compared, so changing this means
# a migration (the vector column has a fixed size) and embedding every chunk again.
EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"

# From the model card: bge matches a short question against longer passages best
# when the question starts with this instruction. Passages get no prefix.
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


class Embedder:
    def __init__(self, cache_dir: Path) -> None:
        # Downloads the model on first use. Any failure is raised, so there is
        # no way to end up with vectors from a different model.
        self.model = TextEmbedding(EMBEDDING_MODEL, cache_dir=str(cache_dir))

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        vectors = []
        for vector in self.model.embed(texts):
            values: list[float] = vector.tolist()
            vectors.append(values)
        return vectors

    def embed_query(self, query: str) -> list[float]:
        vectors = list(self.model.embed([QUERY_PREFIX + query]))
        values: list[float] = vectors[0].tolist()
        return values
