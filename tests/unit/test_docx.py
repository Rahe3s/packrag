from io import BytesIO
from pathlib import Path

import docx
import pytest

from packrag.ingest.docx import heading_level, parse_docx
from packrag.ingest.loaders import loader_for

EXPECTED_TEXT = (
    "Staff Handbook\n"
    "This handbook is for all staff.\n"
    "Annual leave\n"
    "Full-time staff get 25 days.\n"
    "Ask your manager first.\n"
    "Send the request in writing.\n"
    "Carry-over\n"
    "Up to 5 days carry over.\n"
    "Leave type | Days\n"
    "Annual | 25\n"
    "Contact HR\n"
    "Email the HR team.\n"
)


def sample_docx() -> bytes:
    """A small made-up handbook, built in code so no binary file goes into git."""
    document = docx.Document()
    document.add_paragraph("Staff Handbook", style="Title")
    document.add_paragraph("This handbook is for   all staff.")
    document.add_paragraph("Annual leave", style="Heading 1")
    document.add_paragraph("Full-time staff get 25 days.")
    document.add_paragraph("Ask your manager first.", style="List Bullet")
    document.add_paragraph("Send the request in writing.", style="List Bullet")
    document.add_paragraph("Carry-over", style="Heading 2")
    document.add_paragraph("Up to 5 days carry over.")
    table = document.add_table(rows=3, cols=2)
    table.cell(0, 0).text = "Leave type"
    table.cell(0, 1).text = "Days"
    table.cell(1, 0).text = "Annual"
    table.cell(1, 1).text = "25"
    table.cell(2, 0).merge(table.cell(2, 1)).text = ""
    document.add_paragraph("References", style="Heading 1")
    document.add_paragraph("REFERENCE TEXT")
    document.add_paragraph("Contact HR", style="Heading 1")
    document.add_paragraph("Email the HR team.")
    document.add_paragraph("")
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


@pytest.mark.parametrize(
    ("style_name", "level"),
    [
        ("Title", 1),
        ("Heading 1", 1),
        ("Heading 3", 3),
        ("Normal", 0),
        ("List Bullet", 0),
        ("Heading Extra", 0),
    ],
)
def test_heading_level(style_name: str, level: int) -> None:
    assert heading_level(style_name) == level


def test_exact_text_with_skipped_heading() -> None:
    parsed = parse_docx(sample_docx(), ["References"])
    assert parsed.text == EXPECTED_TEXT
    assert "REFERENCE TEXT" not in parsed.text


def test_title_and_sections() -> None:
    parsed = parse_docx(sample_docx(), ["References"])
    assert parsed.title == "Staff Handbook"
    assert [(s.heading, s.level) for s in parsed.sections] == [
        ("Staff Handbook", 1),
        ("Annual leave", 1),
        ("Carry-over", 2),
        ("Contact HR", 1),
    ]


def test_references_kept_when_not_configured() -> None:
    parsed = parse_docx(sample_docx(), [])
    assert "References\nREFERENCE TEXT\n" in parsed.text


def test_merged_cell_is_written_once() -> None:
    document = docx.Document()
    table = document.add_table(rows=1, cols=3)
    table.cell(0, 0).merge(table.cell(0, 1)).text = "Merged"
    table.cell(0, 2).text = "Merged"
    buffer = BytesIO()
    document.save(buffer)
    # The spanned cell once, then a separate cell that happens to say the same.
    assert parse_docx(buffer.getvalue(), []).text == "Merged | Merged\n"


def test_section_invariants() -> None:
    parsed = parse_docx(sample_docx(), ["References"])
    assert parsed.sections[0].start == 0
    assert parsed.sections[-1].end == len(parsed.text)
    for section, next_section in zip(
        parsed.sections, parsed.sections[1:], strict=False
    ):
        assert section.end == next_section.start
    for section in parsed.sections:
        assert parsed.text[section.start : section.end].startswith(section.heading)


def test_same_input_gives_same_output() -> None:
    data = sample_docx()
    assert parse_docx(data, []) == parse_docx(data, [])


def test_text_before_first_heading_gets_untitled_section() -> None:
    document = docx.Document()
    document.add_paragraph("Intro without a heading.")
    document.add_paragraph("Rules", style="Heading 1")
    document.add_paragraph("Rule one.")
    buffer = BytesIO()
    document.save(buffer)
    parsed = parse_docx(buffer.getvalue(), [])
    assert [(s.heading, s.level) for s in parsed.sections] == [("", 0), ("Rules", 1)]


def test_docx_files_use_the_docx_loader() -> None:
    assert loader_for(Path("Leave Policy.DOCX")) is parse_docx
