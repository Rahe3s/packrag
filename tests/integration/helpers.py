"""Helpers for integration tests, in their own module because conftest.py should not be imported."""

import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def run_alembic(database_url: str, *args: str) -> None:
    """Run the real `alembic` command, as you would by hand, against database_url."""
    env = {**os.environ, "PACKRAG_DATABASE_URL": database_url}
    subprocess.run(
        [sys.executable, "-m", "alembic", *args], cwd=REPO_ROOT, env=env, check=True
    )
