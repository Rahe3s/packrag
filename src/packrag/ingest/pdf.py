"""Turn a PDF into canonical text plus sections, using its bookmarks as headings."""

import re
from io import BytesIO
from typing import Any

from pypdf import PdfReader
from pypdf.generic import Destination

from packrag.ingest.document import ParsedDocument, build_document, clean


def add_bookmarks(
    reader: PdfReader,
    # A list of bookmarks; a nested list holds the children of the bookmark before it.
    outline: list[Destination | list[Any]],
    level: int,
    headings_by_page: dict[int, list[tuple[str, int]]],
) -> None:
    """Collect (title, level) per page index; nested bookmarks are one level deeper."""
    for item in outline:
        if isinstance(item, list):
            add_bookmarks(reader, item, level + 1, headings_by_page)
            continue
        page_index = reader.get_destination_page_number(item)
        # A broken bookmark (no page, no title) cannot mark a heading; skip it.
        if page_index is None or item.title is None:
            continue
        headings_by_page.setdefault(page_index, []).append((clean(item.title), level))


def without_digits(line: str) -> str:
    # "Page 3 of 12" and "Page 4 of 12" must count as the same footer.
    return re.sub(r"\d+", "#", line)


def repeated_edge_lines(pages: list[list[str]]) -> set[str]:
    """Headers and footers: a first or last line that repeats on most pages."""
    counts: dict[str, int] = {}
    for lines in pages:
        if not lines:
            continue
        # A set, so a one-line page is not counted twice.
        for key in {without_digits(lines[0]), without_digits(lines[-1])}:
            counts[key] = counts.get(key, 0) + 1

    repeated = set()
    for key, count in counts.items():
        if count >= 2 and count > len(pages) / 2:
            repeated.add(key)
    return repeated


def join_body_line(lines: list[tuple[int, str]], line: str) -> None:
    """Add a body line, joining it to the paragraph before it."""
    if not lines or lines[-1][0] != 0:
        lines.append((0, line))
        return
    previous = lines[-1][1]
    # "employ-" + "ees" is one word split at the line end.
    if previous.endswith("-") and line[0].islower():
        lines[-1] = (0, previous[:-1] + line)
    else:
        lines[-1] = (0, previous + " " + line)


def parse_pdf(data: bytes, skip_headings: list[str]) -> ParsedDocument:
    reader = PdfReader(BytesIO(data))
    headings_by_page: dict[int, list[tuple[str, int]]] = {}
    add_bookmarks(reader, reader.outline, 1, headings_by_page)

    pages = []
    for page in reader.pages:
        page_lines = []
        # Layout mode: lines come top to bottom as printed, not in the order they
        # were drawn, so the header is always first and the footer always last.
        for raw in page.extract_text(extraction_mode="layout").split("\n"):
            line = clean(raw)
            if line != "":
                page_lines.append(line)
        pages.append(page_lines)
    if not any(pages):
        raise ValueError("PDF has no text layer (is it scanned?); OCR is not supported")

    repeated = repeated_edge_lines(pages)
    lines: list[tuple[int, str]] = []
    for page_index, page_lines in enumerate(pages):
        if page_lines and without_digits(page_lines[0]) in repeated:
            page_lines = page_lines[1:]
        if page_lines and without_digits(page_lines[-1]) in repeated:
            page_lines = page_lines[:-1]

        page_headings = headings_by_page.get(page_index, [])
        for line in page_lines:
            level = 0
            for title, heading_level in page_headings:
                if title == line:
                    level = heading_level
                    # Used once: the same words later on the page are body text.
                    page_headings.remove((title, heading_level))
                    break
            if level > 0:
                lines.append((level, line))
            else:
                join_body_line(lines, line)

    return build_document(lines, skip_headings)
