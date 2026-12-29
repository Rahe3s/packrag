import re
from pathlib import Path

import pytest

from packrag.ingest.chunking import ChunkSpan, chunk_document
from packrag.ingest.document import ParsedDocument, build_document
from packrag.ingest.loaders import loader_for

ROOT = Path(__file__).resolve().parents[2]
SAMPLE_FILES = [
    ROOT / "tests" / "fixtures" / "html" / "sample.html",
    ROOT / "packs" / "policy" / "source" / "handbook-leave-expenses.docx",
    ROOT / "packs" / "policy" / "source" / "handbook-remote-security.pdf",
]
# (max_words, overlap_words): from extreme to the planned default.
SIZES = [(1, 0), (3, 1), (8, 3), (20, 5), (200, 40)]


def texts(parsed: ParsedDocument, chunks: list[ChunkSpan]) -> list[str]:
    return [parsed.text[chunk.start : chunk.end] for chunk in chunks]


def check_invariants(
    parsed: ParsedDocument,
    chunks: list[ChunkSpan],
    max_words: int,
    overlap_words: int,
) -> None:
    text = parsed.text
    for chunk in chunks:
        piece = text[chunk.start : chunk.end]
        assert piece != ""
        assert piece == piece.strip()
        assert len(piece.split()) <= max_words
        section = parsed.sections[chunk.section_ordinal]
        assert section.start <= chunk.start < chunk.end <= section.end

    for previous, chunk in zip(chunks, chunks[1:], strict=False):
        if previous.section_ordinal != chunk.section_ordinal:
            continue
        # Each chunk moves forward and adds text the previous one did not have.
        assert previous.start < chunk.start
        assert previous.end < chunk.end
        if chunk.start < previous.end:
            overlap = text[chunk.start : previous.end]
            assert len(overlap.split()) <= overlap_words

    for ordinal, section in enumerate(parsed.sections):
        section_text = text[section.start : section.end]
        if section_text.strip() == section.heading:
            assert all(chunk.section_ordinal != ordinal for chunk in chunks)
            continue
        # Every word of the section is inside at least one of its chunks.
        own_chunks = [chunk for chunk in chunks if chunk.section_ordinal == ordinal]
        for word in re.finditer(r"\S+", text[: section.end]):
            if word.start() < section.start:
                continue
            assert any(
                chunk.start <= word.start() and word.end() <= chunk.end
                for chunk in own_chunks
            ), f"word {word.group()!r} is in no chunk"


@pytest.mark.parametrize("path", SAMPLE_FILES, ids=lambda path: path.name)
@pytest.mark.parametrize(("max_words", "overlap_words"), SIZES)
def test_invariants_on_real_documents(
    path: Path, max_words: int, overlap_words: int
) -> None:
    parsed = loader_for(path)(path.read_bytes(), [])
    chunks = chunk_document(parsed.text, parsed.sections, max_words, overlap_words)
    assert chunks
    check_invariants(parsed, chunks, max_words, overlap_words)


def test_whole_sentences_are_packed_and_overlap() -> None:
    parsed = build_document(
        [(1, "Leave"), (0, "One two three. Four five six. Seven eight nine.")], []
    )
    chunks = chunk_document(parsed.text, parsed.sections, 7, 3)
    assert texts(parsed, chunks) == [
        "Leave\nOne two three. Four five six.",
        # Starts with the last sentence of the chunk before: the overlap.
        "Four five six. Seven eight nine.",
    ]
    check_invariants(parsed, chunks, 7, 3)


def test_no_overlap_when_overlap_is_zero() -> None:
    parsed = build_document(
        [(1, "Leave"), (0, "One two three. Four five six. Seven eight nine.")], []
    )
    chunks = chunk_document(parsed.text, parsed.sections, 7, 0)
    assert texts(parsed, chunks) == [
        "Leave\nOne two three. Four five six.",
        "Seven eight nine.",
    ]


def test_sentence_longer_than_overlap_is_not_repeated() -> None:
    parsed = build_document([(0, "Alpha. One two three. Four five.")], [])
    chunks = chunk_document(parsed.text, parsed.sections, 5, 2)
    # "One two three." would be the overlap, but 3 words is more than 2.
    assert texts(parsed, chunks) == ["Alpha. One two three.", "Four five."]


def test_very_long_sentence_is_split_at_words() -> None:
    long_sentence = " ".join(f"w{number}" for number in range(25))
    parsed = build_document([(1, "Heading"), (0, long_sentence)], [])
    chunks = chunk_document(parsed.text, parsed.sections, 10, 0)
    pieces = texts(parsed, chunks)
    assert pieces[0] == "Heading\n" + " ".join(f"w{number}" for number in range(9))
    assert [len(piece.split()) for piece in pieces] == [10, 10, 6]
    check_invariants(parsed, chunks, 10, 0)


def test_heading_only_section_gets_no_chunk() -> None:
    parsed = build_document([(1, "Page title"), (2, "Part"), (0, "Body text.")], [])
    chunks = chunk_document(parsed.text, parsed.sections, 200, 40)
    assert texts(parsed, chunks) == ["Part\nBody text."]
    assert chunks[0].section_ordinal == 1


def test_chunks_never_cross_sections() -> None:
    parsed = build_document(
        [(1, "First"), (0, "Short one."), (1, "Second"), (0, "Short two.")], []
    )
    chunks = chunk_document(parsed.text, parsed.sections, 200, 40)
    assert texts(parsed, chunks) == ["First\nShort one.", "Second\nShort two."]
    assert [chunk.section_ordinal for chunk in chunks] == [0, 1]


def test_same_input_gives_same_output() -> None:
    path = SAMPLE_FILES[1]
    parsed = loader_for(path)(path.read_bytes(), [])
    first = chunk_document(parsed.text, parsed.sections, 20, 5)
    second = chunk_document(parsed.text, parsed.sections, 20, 5)
    assert first == second
