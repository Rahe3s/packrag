"""Canonical text plus sections, built the same way for every file format."""

import unicodedata
from dataclasses import dataclass

# Bump when the rules of any loader change: offsets stored by an older version
# no longer match.
NORMALISER_VERSION = 2


@dataclass(frozen=True)
class Section:
    start: int
    end: int
    heading: str
    level: int


@dataclass(frozen=True)
class ParsedDocument:
    title: str
    text: str
    sections: list[Section]


def clean(raw: str) -> str:
    """NFC-normalise, drop invisible characters, collapse whitespace to one space."""
    text = unicodedata.normalize("NFC", raw)
    visible = ""
    for character in text:
        # Control (Cc) and format (Cf) characters, such as soft hyphens and
        # zero-width spaces, are invisible but would split words for search.
        # Whitespace is kept here; the split below collapses it.
        is_invisible = unicodedata.category(character) in ("Cc", "Cf")
        if is_invisible and not character.isspace():
            continue
        visible += character
    return " ".join(visible.split())


def build_document(
    lines: list[tuple[int, str]], skip_headings: list[str]
) -> ParsedDocument:
    """Join (level, raw text) lines into one text; level 0 is body text."""
    title = ""
    text = ""
    section_starts: list[tuple[int, str, int]] = []  # (start, heading, level)
    # While set, lines are dropped until a heading at this level or higher.
    skip_level: int | None = None

    for level, raw in lines:
        line = clean(raw)
        if line == "":
            continue

        if level > 0:
            if skip_level is not None and level <= skip_level:
                skip_level = None
            if skip_level is not None:
                continue
            if line in skip_headings:
                skip_level = level
                continue
            if level == 1 and title == "":
                title = line
            section_starts.append((len(text), line, level))
        else:
            if skip_level is not None:
                continue
            if not section_starts:
                # Text before the first heading still needs a section to belong to.
                section_starts.append((len(text), "", 0))

        text += line + "\n"

    sections = []
    for index, (start, heading, level) in enumerate(section_starts):
        if index + 1 < len(section_starts):
            end = section_starts[index + 1][0]
        else:
            end = len(text)
        sections.append(Section(start=start, end=end, heading=heading, level=level))

    return ParsedDocument(title=title, text=text, sections=sections)
