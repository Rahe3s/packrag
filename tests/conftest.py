import os

import pytest


@pytest.fixture(autouse=True)
def clean_packrag_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stop PACKRAG_* variables set in the real shell from leaking into tests."""
    for name in list(os.environ):
        if name.startswith("PACKRAG_"):
            monkeypatch.delenv(name)
