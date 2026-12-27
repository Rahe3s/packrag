from pathlib import Path

import pytest

from packrag.ingest.loaders import loader_for
from packrag.ingest.pipeline import folder_files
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


@pytest.mark.parametrize("pack_dir", PACK_DIRS, ids=lambda path: path.name)
def test_folder_pack_files_parse(pack_dir: Path) -> None:
    pack = load_pack(pack_dir)
    if pack.sources.folder is None:
        pytest.skip("web pack: its pages exist only after `packrag fetch`")

    files = folder_files(pack_dir, pack.sources.folder)
    assert files, f"no files in {pack.sources.folder}"
    for source in files:
        loader = loader_for(source.path)
        parsed = loader(source.path.read_bytes(), pack.parsing.skip_headings)
        assert parsed.title != "", source.uri
        assert parsed.sections[0].start == 0
        assert parsed.sections[-1].end == len(parsed.text)
        for section, next_section in zip(
            parsed.sections, parsed.sections[1:], strict=False
        ):
            assert section.end == next_section.start
        for section in parsed.sections:
            section_text = parsed.text[section.start : section.end]
            assert section_text.startswith(section.heading)
