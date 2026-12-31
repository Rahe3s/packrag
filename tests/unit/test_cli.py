from pathlib import Path

import pytest

from packrag.cli import main
from packrag.config.settings import get_settings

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


def test_unreachable_database_reported_in_one_line(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # An empty folder, so no .env is read; port 1 has nothing listening.
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv(
        "PACKRAG_DATABASE_URL", "postgresql+asyncpg://packrag:s3cret@127.0.0.1:1/x"
    )
    get_settings.cache_clear()
    try:
        argv = ["--packs-dir", str(FIXTURE_PACKS), "ingest", "--pack", "minimal"]
        assert main(argv) == 1
    finally:
        get_settings.cache_clear()

    error_output = capsys.readouterr().err
    assert error_output == (
        "error: cannot reach the database at 127.0.0.1:1; "
        "is it running? Try `docker compose up -d`\n"
    )
    assert "s3cret" not in error_output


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
