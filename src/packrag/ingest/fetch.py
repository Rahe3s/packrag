"""Download a pack's source pages once into its snapshot folder.

Every later step reads the snapshot, never the live site, so results stay reproducible.
"""

import hashlib
import json
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from packrag.pack.loader import load_pack

# Generic on purpose: no personal name or email address goes to other sites.
USER_AGENT = "packrag"
DELAY_SECONDS = 2.0


class FetchError(Exception):
    """A page could not be downloaded."""


def make_client() -> httpx.Client:
    return httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=30.0)


def read_source_urls(list_file: Path) -> list[str]:
    """Return the URLs in a sources file, skipping blank lines and # comments."""
    urls = []
    for line in list_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line == "" or line.startswith("#"):
            continue
        urls.append(line)
    return urls


def file_name_for(url: str) -> str:
    """https://site/lab-tests/some-test/ -> some-test.html"""
    path = urlsplit(url).path.rstrip("/")
    last_part = path.split("/")[-1]
    return f"{last_part}.html"


def get(client: httpx.Client, url: str) -> httpx.Response:
    try:
        return client.get(url)
    except httpx.HTTPError as error:
        raise FetchError(f"{url}: {error}") from error


def load_robots(client: httpx.Client, url: str) -> RobotFileParser:
    parts = urlsplit(url)
    robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
    response = get(client, robots_url)
    robots = RobotFileParser()
    if response.status_code == 404:
        # A site without robots.txt allows everything.
        robots.parse([])
    elif response.status_code == 200:
        robots.parse(response.text.splitlines())
    else:
        raise FetchError(f"{robots_url}: HTTP {response.status_code}")
    return robots


def fetch_pack(
    pack_dir: Path,
    client: httpx.Client,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    """Download every source page that is not in the snapshot yet."""
    pack = load_pack(pack_dir)
    if pack.sources.list_file is None:
        raise FetchError(
            f"pack {pack.name} has no sources.list_file: "
            "its documents are local files, nothing to fetch"
        )
    snapshot_dir = pack_dir / "snapshot"
    snapshot_dir.mkdir(exist_ok=True)
    manifest_file = snapshot_dir / "manifest.json"

    manifest: list[dict[str, str]] = []
    if manifest_file.is_file():
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    saved_urls = [entry["url"] for entry in manifest]

    # One robots.txt per site, read only when a page from that site is needed.
    robots_by_site: dict[str, RobotFileParser] = {}

    for url in read_source_urls(pack.sources.list_file):
        if url in saved_urls:
            print(f"already saved  {url}")
            continue

        site = urlsplit(url).netloc
        if site not in robots_by_site:
            robots_by_site[site] = load_robots(client, url)
        if not robots_by_site[site].can_fetch(USER_AGENT, url):
            print(f"robots.txt disallows, skipped  {url}")
            continue

        response = get(client, url)
        if response.status_code != 200:
            raise FetchError(f"{url}: HTTP {response.status_code}")

        file_name = file_name_for(url)
        (snapshot_dir / file_name).write_bytes(response.content)
        manifest.append(
            {
                "url": url,
                "file": file_name,
                "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
                "sha256": hashlib.sha256(response.content).hexdigest(),
            }
        )
        # Written after every page, so a failure halfway keeps what was saved.
        manifest_file.write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
        )
        print(f"saved  {url}")

        sleep(DELAY_SECONDS)
