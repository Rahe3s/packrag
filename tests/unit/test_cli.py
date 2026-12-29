from pathlib import Path

import pytest

from packrag.cli import main

FIXTURE_PACKS = Path(__file__).resolve().parents[1] / "fixtures" / "packs"


def test_list_packs_prints_each_pack(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--packs-dir", str(FIXTURE_PACKS), "list-packs"]) == 0
    assert capsys.readouterr().out == "minimal  0.1.0  Smallest valid pack, for tests\n"


def test_broken_pack_reported_without_traceback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "broken").mkdir()
    assert main(["--packs-dir", str(tmp_path), "list-packs"]) == 1
    error_output = capsys.readouterr().err
    assert error_output.startswith("error: ")
    assert "pack.yaml" in error_output
    assert "Traceback" not in error_output


def test_missing_packs_dir_reported(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = tmp_path / "no-such-folder"
    assert main(["--packs-dir", str(missing), "list-packs"]) == 1
    assert "packs folder not found" in capsys.readouterr().err


@pytest.mark.parametrize("argv", [[], ["unknown"], ["ingest"]])
def test_wrong_usage_exits_with_code_2(argv: list[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(argv)
    assert exit_info.value.code == 2


def test_help_exits_with_code_0(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--help"])
    assert exit_info.value.code == 0
    assert "list-packs" in capsys.readouterr().out
