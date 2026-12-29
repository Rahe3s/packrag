from pathlib import Path

import pytest

from packrag.pack.loader import PackError, load_pack

FIXTURE_PACK = Path(__file__).parent.parent / "fixtures" / "packs" / "minimal"

VALID_YAML = """\
name: demo
version: "0.1.0"
description: A test pack
sources:
  list_file: sources.txt
"""

FOLDER_YAML = VALID_YAML.replace("list_file: sources.txt", "folder: source")


def write_pack(
    tmp_path: Path, yaml_text: str, folder: str = "demo", with_sources: bool = True
) -> Path:
    pack_dir = tmp_path / folder
    pack_dir.mkdir()
    (pack_dir / "pack.yaml").write_text(yaml_text, encoding="utf-8")
    if with_sources:
        (pack_dir / "sources.txt").write_text(
            "https://example.org/\n", encoding="utf-8"
        )
    return pack_dir


def test_fixture_pack_loads() -> None:
    pack = load_pack(FIXTURE_PACK)
    assert pack.name == "minimal"
    assert pack.version == "0.1.0"
    assert pack.sources.list_file == (FIXTURE_PACK / "sources.txt").resolve()
    assert pack.sources.folder is None


def test_folder_pack_loads(tmp_path: Path) -> None:
    pack_dir = write_pack(tmp_path, FOLDER_YAML, with_sources=False)
    (pack_dir / "source").mkdir()
    pack = load_pack(pack_dir)
    assert pack.sources.folder == (pack_dir / "source").resolve()
    assert pack.sources.list_file is None


def test_missing_source_folder(tmp_path: Path) -> None:
    pack_dir = write_pack(tmp_path, FOLDER_YAML, with_sources=False)
    with pytest.raises(PackError, match="sources.folder not found"):
        load_pack(pack_dir)


def test_list_file_and_folder_together_rejected(tmp_path: Path) -> None:
    pack_dir = write_pack(tmp_path, VALID_YAML + "  folder: source\n")
    (pack_dir / "source").mkdir()
    with pytest.raises(PackError, match="not both"):
        load_pack(pack_dir)


def test_sources_without_list_file_or_folder_rejected(tmp_path: Path) -> None:
    yaml_text = VALID_YAML.replace("sources:\n  list_file: sources.txt", "sources: {}")
    pack_dir = write_pack(tmp_path, yaml_text)
    with pytest.raises(PackError, match="set sources.list_file or sources.folder"):
        load_pack(pack_dir)


def test_parsing_section_is_optional() -> None:
    assert load_pack(FIXTURE_PACK).parsing.skip_headings == []


def test_skip_headings_are_read(tmp_path: Path) -> None:
    yaml_text = VALID_YAML + "parsing:\n  skip_headings: [References]\n"
    pack = load_pack(write_pack(tmp_path, yaml_text))
    assert pack.parsing.skip_headings == ["References"]


def test_chunking_section_is_optional() -> None:
    chunking = load_pack(FIXTURE_PACK).chunking
    assert (chunking.max_words, chunking.overlap_words) == (200, 40)


def test_chunking_values_are_read(tmp_path: Path) -> None:
    yaml_text = VALID_YAML + "chunking:\n  max_words: 100\n  overlap_words: 0\n"
    chunking = load_pack(write_pack(tmp_path, yaml_text)).chunking
    assert (chunking.max_words, chunking.overlap_words) == (100, 0)


@pytest.mark.parametrize(
    ("chunking_yaml", "message"),
    [
        ("max_words: 0", "max_words"),
        ("overlap_words: -1", "overlap_words"),
        ("max_words: 50\n  overlap_words: 50", "smaller than max_words"),
    ],
)
def test_invalid_chunking_rejected(
    tmp_path: Path, chunking_yaml: str, message: str
) -> None:
    yaml_text = VALID_YAML + f"chunking:\n  {chunking_yaml}\n"
    with pytest.raises(PackError, match=message):
        load_pack(write_pack(tmp_path, yaml_text))


def test_missing_pack_yaml(tmp_path: Path) -> None:
    with pytest.raises(PackError, match="pack.yaml"):
        load_pack(tmp_path)


def test_invalid_yaml(tmp_path: Path) -> None:
    pack_dir = write_pack(tmp_path, "name: [not closed\n")
    with pytest.raises(PackError):
        load_pack(pack_dir)


def test_missing_required_key(tmp_path: Path) -> None:
    pack_dir = write_pack(
        tmp_path, VALID_YAML.replace("description: A test pack\n", "")
    )
    with pytest.raises(PackError, match="description"):
        load_pack(pack_dir)


def test_unknown_key_rejected(tmp_path: Path) -> None:
    pack_dir = write_pack(tmp_path, VALID_YAML + "chunkng:\n  max_words: 200\n")
    with pytest.raises(PackError, match="chunkng"):
        load_pack(pack_dir)


def test_missing_sources_file(tmp_path: Path) -> None:
    pack_dir = write_pack(tmp_path, VALID_YAML, with_sources=False)
    with pytest.raises(PackError, match="sources.txt"):
        load_pack(pack_dir)


def test_name_must_match_folder(tmp_path: Path) -> None:
    pack_dir = write_pack(tmp_path, VALID_YAML, folder="other")
    with pytest.raises(PackError, match="folder name"):
        load_pack(pack_dir)


def test_name_with_spaces_or_capitals_rejected(tmp_path: Path) -> None:
    yaml_text = VALID_YAML.replace("name: demo", "name: Health Pack")
    pack_dir = write_pack(tmp_path, yaml_text, folder="Health Pack")
    with pytest.raises(PackError, match="name"):
        load_pack(pack_dir)


def test_error_message_names_the_file(tmp_path: Path) -> None:
    pack_dir = write_pack(tmp_path, VALID_YAML.replace("version", "versoin"))
    with pytest.raises(PackError) as error:
        load_pack(pack_dir)
    assert str(pack_dir / "pack.yaml") in str(error.value)
