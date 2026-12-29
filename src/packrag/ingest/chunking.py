"""Cut a document's text into chunks: character ranges that never cross a section."""

import re
from dataclasses import dataclass

from packrag.ingest.document import Section

# Bump when the rules below change: it is part of every chunk id.
CHUNKER_VERSION = 1

WORD = re.compile(r"\S+")


@dataclass(frozen=True)
class ChunkSpan:
    start: int
    end: int
    # Position of the chunk's section in the document's section list.
    section_ordinal: int


@dataclass(frozen=True)
class Unit:
    """A piece a chunk is built from: a line, a sentence or, if needed, one word."""

    start: int
    end: int
    words: int


def sentence_ranges(text: str, start: int, end: int) -> list[tuple[int, int]]:
    """Each line and each sentence in text[start:end], without surrounding spaces."""
    ranges = []
    unit_start = None
    for position in range(start, end):
        character = text[position]
        if unit_start is None:
            if not character.isspace():
                unit_start = position
            continue
        ends_line = character == "\n"
        ends_sentence = character == " " and text[position - 1] in ".!?"
        if ends_line or ends_sentence:
            ranges.append((unit_start, position))
            unit_start = None
    if unit_start is not None:
        ranges.append((unit_start, end))
    return ranges


def section_units(text: str, section: Section, max_words: int) -> list[Unit]:
    units = []
    for start, end in sentence_ranges(text, section.start, section.end):
        words = WORD.findall(text, start, end)
        if len(words) <= max_words:
            units.append(Unit(start, end, len(words)))
            continue
        # A sentence too long for any chunk is split into single words, so the
        # packing below can fill chunks with it like with any other unit.
        for match in WORD.finditer(text, start, end):
            units.append(Unit(match.start(), match.end(), 1))
    return units


def overlap_tail(units: list[Unit], overlap_words: int, room: int) -> list[Unit]:
    """The last whole units of a chunk, to repeat at the start of the next one."""
    limit = min(overlap_words, room)
    tail: list[Unit] = []
    words = 0
    # units[1:]: repeating the whole chunk would make the next one a near copy.
    for unit in reversed(units[1:]):
        if words + unit.words > limit:
            break
        tail.insert(0, unit)
        words += unit.words
    return tail


def pack_units(
    units: list[Unit], max_words: int, overlap_words: int
) -> list[tuple[int, int]]:
    """Fill chunks with whole units, each chunk at most max_words long."""
    chunks = []
    current: list[Unit] = []
    current_words = 0
    for unit in units:
        if current and current_words + unit.words > max_words:
            chunks.append((current[0].start, current[-1].end))
            # The room left for the overlap: the unit that did not fit must fit now.
            current = overlap_tail(current, overlap_words, max_words - unit.words)
            current_words = sum(tail_unit.words for tail_unit in current)
        current.append(unit)
        current_words += unit.words
    if current:
        chunks.append((current[0].start, current[-1].end))
    return chunks


def chunk_document(
    text: str, sections: list[Section], max_words: int, overlap_words: int
) -> list[ChunkSpan]:
    chunks = []
    for ordinal, section in enumerate(sections):
        if text[section.start : section.end].strip() == section.heading:
            # Only a heading, such as a page title: a chunk of it would match
            # title-like questions without containing any answer.
            continue
        units = section_units(text, section, max_words)
        for start, end in pack_units(units, max_words, overlap_words):
            chunks.append(ChunkSpan(start, end, ordinal))
    return chunks
