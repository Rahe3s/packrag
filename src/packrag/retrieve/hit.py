"""One search result, the same shape for every kind of search."""

import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class Hit:
    chunk_id: uuid.UUID
    # Higher is better. Scores of different searches are not comparable; ranks are.
    score: float
    # 1 is the best hit.
    rank: int
