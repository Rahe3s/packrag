"""Choose the parser for a file from its extension, so one pack can mix formats."""

from collections.abc import Callable
from pathlib import Path

from packrag.ingest.document import ParsedDocument
from packrag.ingest.docx import parse_docx
from packrag.ingest.html import parse_html
from packrag.ingest.pdf import parse_pdf
from packrag.pack.loader import PackError

# Every loader gets the file's bytes and the pack's skip_headings.
Loader = Callable[[bytes, list[str]], ParsedDocument]

LOADERS: dict[str, Loader] = {
    ".html": parse_html,
    ".htm": parse_html,
    ".docx": parse_docx,
    ".pdf": parse_pdf,
}


def loader_for(path: Path) -> Loader:
    # lower(): files saved on Windows are often named like "Leave Policy.DOCX".
    extension = path.suffix.lower()
    if extension not in LOADERS:
        supported = ", ".join(sorted(LOADERS))
        raise PackError(
            f"{path}: unsupported file type {extension!r}, expected one of: {supported}"
        )
    return LOADERS[extension]
