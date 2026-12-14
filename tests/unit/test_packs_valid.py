from pathlib import Path

import pytest

from packrag.pack.loader import load_pack

PACKS_DIR = Path(__file__).resolve().parents[2] / "packs"
PACK_DIRS = sorted(path for path in PACKS_DIR.iterdir() if path.is_dir())


# Without this, an empty or moved packs/ folder would make the test below
# silently run zero cases.
def test_at_least_one_pack_exists() -> None:
    assert PACK_DIRS, f"no pack folders found in {PACKS_DIR}"


# A new pack folder is picked up automatically, with no change to this test.
@pytest.mark.parametrize("pack_dir", PACK_DIRS, ids=lambda path: path.name)
def test_pack_loads(pack_dir: Path) -> None:
    pack = load_pack(pack_dir)
    assert pack.name == pack_dir.name
