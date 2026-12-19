import hashlib
import json
from pathlib import Path

import httpx
import pytest

from packrag.cli import main
from packrag.ingest.fetch import (
    FetchError,
    fetch_pack,
    file_name_for,
    make_client,
    read_source_urls,
)

ROBOTS_URL = "https://site.test/robots.txt"
PAGE_1 = "https://site.test/pages/page-one/"
PAGE_2 = "https://site.test/pages/page-two/"


def make_pack(tmp_path: Path, urls: list[str]) -> Path:
    pack_dir = tmp_path / "demo"
    pack_dir.mkdir()
    (pack_dir / "pack.yaml").write_text(
        "name: demo\n"
        "version: '0.1.0'\n"
        "description: Test pack\n"
        "sources:\n"
        "  list_file: sources.txt\n",
        encoding="utf-8",
    )
    (pack_dir / "sources.txt").write_text("\n".join(urls) + "\n", encoding="utf-8")
    return pack_dir


class FakeSite:
    """Answers requests from a fixed table and remembers which URLs were asked for."""

    def __init__(self, pages: dict[str, tuple[int, str]]) -> None:
        self.pages = pages
        self.requested: list[str] = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.requested.append(url)
        status, body = self.pages.get(url, (404, "not found"))
        return httpx.Response(status, text=body)

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self.handle))


def no_sleep(seconds: float) -> None:
    pass


def test_read_source_urls_skips_blank_and_comment_lines(tmp_path: Path) -> None:
    list_file = tmp_path / "sources.txt"
    list_file.write_text(f"# a comment\n\n{PAGE_1}\n  {PAGE_2}  \n", encoding="utf-8")
    assert read_source_urls(list_file) == [PAGE_1, PAGE_2]


def test_file_name_for_uses_last_part_of_path() -> None:
    assert file_name_for(PAGE_1) == "page-one.html"


def test_saves_page_and_manifest(tmp_path: Path) -> None:
    pack_dir = make_pack(tmp_path, [PAGE_1])
    site = FakeSite({ROBOTS_URL: (404, ""), PAGE_1: (200, "<p>one</p>")})

    fetch_pack(pack_dir, site.client(), sleep=no_sleep)

    snapshot_dir = pack_dir / "snapshot"
    assert (snapshot_dir / "page-one.html").read_text(encoding="utf-8") == "<p>one</p>"
    manifest = json.loads((snapshot_dir / "manifest.json").read_text(encoding="utf-8"))
    assert len(manifest) == 1
    assert manifest[0]["url"] == PAGE_1
    assert manifest[0]["file"] == "page-one.html"
    assert manifest[0]["sha256"] == hashlib.sha256(b"<p>one</p>").hexdigest()


def test_second_run_makes_no_requests(tmp_path: Path) -> None:
    pack_dir = make_pack(tmp_path, [PAGE_1])
    site = FakeSite({ROBOTS_URL: (404, ""), PAGE_1: (200, "<p>one</p>")})
    fetch_pack(pack_dir, site.client(), sleep=no_sleep)

    site.requested.clear()
    fetch_pack(pack_dir, site.client(), sleep=no_sleep)

    assert site.requested == []


def test_page_not_found_raises_and_saves_nothing(tmp_path: Path) -> None:
    pack_dir = make_pack(tmp_path, [PAGE_1])
    site = FakeSite({ROBOTS_URL: (404, "")})

    with pytest.raises(FetchError, match="HTTP 404"):
        fetch_pack(pack_dir, site.client(), sleep=no_sleep)

    assert not (pack_dir / "snapshot" / "page-one.html").exists()
    assert not (pack_dir / "snapshot" / "manifest.json").exists()


def test_robots_disallowed_page_is_skipped(tmp_path: Path) -> None:
    pack_dir = make_pack(tmp_path, [PAGE_1])
    robots = "User-agent: *\nDisallow: /pages/\n"
    site = FakeSite({ROBOTS_URL: (200, robots), PAGE_1: (200, "<p>one</p>")})

    fetch_pack(pack_dir, site.client(), sleep=no_sleep)

    assert site.requested == [ROBOTS_URL]
    assert not (pack_dir / "snapshot" / "page-one.html").exists()


def test_waits_after_each_download(tmp_path: Path) -> None:
    pack_dir = make_pack(tmp_path, [PAGE_1, PAGE_2])
    site = FakeSite({ROBOTS_URL: (404, ""), PAGE_1: (200, "one"), PAGE_2: (200, "two")})
    waits: list[float] = []

    fetch_pack(pack_dir, site.client(), sleep=waits.append)

    assert waits == [2.0, 2.0]


def test_client_sends_generic_user_agent() -> None:
    with make_client() as client:
        assert client.headers["User-Agent"] == "packrag"


def test_fetch_command_reports_unknown_pack(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--packs-dir", str(tmp_path), "fetch", "--pack", "nope"]) == 1
    assert capsys.readouterr().err.startswith("error: ")


def test_folder_pack_has_nothing_to_fetch(tmp_path: Path) -> None:
    pack_dir = make_pack(tmp_path, [])
    yaml_file = pack_dir / "pack.yaml"
    yaml_file.write_text(
        yaml_file.read_text(encoding="utf-8").replace(
            "list_file: sources.txt", "folder: source"
        ),
        encoding="utf-8",
    )
    (pack_dir / "source").mkdir()
    site = FakeSite({})

    with pytest.raises(FetchError, match="nothing to fetch"):
        fetch_pack(pack_dir, site.client(), sleep=no_sleep)
    assert site.requested == []
