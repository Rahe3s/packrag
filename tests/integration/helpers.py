"""Helpers for integration tests, in their own module because conftest.py should not be imported."""

import os
import subprocess
import sys
from pathlib import Path

from packrag.db.models import EMBEDDING_DIM
from packrag.embed.embedder import Embedder

REPO_ROOT = Path(__file__).resolve().parents[2]


def run_alembic(database_url: str, *args: str) -> None:
    """Run the real `alembic` command, as you would by hand, against database_url."""
    env = {**os.environ, "PACKRAG_DATABASE_URL": database_url}
    subprocess.run(
        [sys.executable, "-m", "alembic", *args], cwd=REPO_ROOT, env=env, check=True
    )


class FakeEmbedder(Embedder):
    """Fixed vectors without loading a model: for tests of the pipeline, not of the model."""

    def __init__(self) -> None:
        # No super().__init__(): that is what would load the real model.
        self.batch_sizes: list[int] = []

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        self.batch_sizes.append(len(texts))
        vectors = []
        for _ in texts:
            vectors.append([1.0] + [0.0] * (EMBEDDING_DIM - 1))
        return vectors
