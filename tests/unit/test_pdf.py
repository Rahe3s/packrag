from io import BytesIO
from pathlib import Path

import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from packrag.ingest.loaders import loader_for
from packrag.ingest.pdf import parse_pdf, repeated_edge_lines

# One list per page of (text, level); level 0 is body text, 1+ gets a bookmark.
SAMPLE_PAGES = [
    [
        ("Staff Handbook", 1),
        ("This handbook is for all staff and is", 0),
        ("updated every year by the employ-", 0),
        ("ees of HR.", 0),
        ("Annual leave", 1),
        ("Full-time staff get 25 days.", 0),
    ],
    [
        ("Carry-over", 2),
        ("Up to 5 days carry", 0),
    ],
    [
        ("over to next year.", 0),
        ("References", 1),
        ("REFERENCE TEXT", 0),
        ("Contact HR", 1),
        ("Email the HR team.", 0),
    ],
]

EXPECTED_TEXT = (
    "Staff Handbook\n"
    "This handbook is for all staff and is updated every year by the employees of HR.\n"
    "Annual leave\n"
    "Full-time staff get 25 days.\n"
    "Carry-over\n"
    "Up to 5 days carry over to next year.\n"
    "Contact HR\n"
    "Email the HR team.\n"
)


def make_pdf(
    pages: list[list[tuple[str, int]]],
    bookmarks: bool = True,
    header_and_footer: bool = True,
) -> bytes:
    """A small made-up PDF, built in code so no binary file goes into git."""
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    for page_number, lines in enumerate(pages, start=1):
        if header_and_footer:
            # The footer is drawn before the body on purpose: real PDFs often do
            # this, and the loader must still find it at the bottom of the page.
            pdf.drawString(72, 800, "Acme Handbook")
            pdf.drawString(72, 40, f"Page {page_number} of {len(pages)}")
        y = 760
        for index, (text, level) in enumerate(lines):
            if level > 0 and bookmarks:
                key = f"p{page_number}-{index}"
                pdf.bookmarkPage(key)
                # reportlab counts outline levels from 0.
                pdf.addOutlineEntry(text, key, level=level - 1)
            pdf.drawString(72, y, text)
            y -= 20
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def test_exact_text_with_skipped_heading() -> None:
    parsed = parse_pdf(make_pdf(SAMPLE_PAGES), ["References"])
    assert parsed.text == EXPECTED_TEXT


def test_bookmarks_become_sections() -> None:
    parsed = parse_pdf(make_pdf(SAMPLE_PAGES), ["References"])
    assert parsed.title == "Staff Handbook"
    assert [(s.heading, s.level) for s in parsed.sections] == [
        ("Staff Handbook", 1),
        ("Annual leave", 1),
        ("Carry-over", 2),
        ("Contact HR", 1),
    ]


def test_header_and_footer_are_removed() -> None:
    parsed = parse_pdf(make_pdf(SAMPLE_PAGES), [])
    assert "Acme Handbook" not in parsed.text
    assert "Page " not in parsed.text
    assert "References\nREFERENCE TEXT\n" in parsed.text


def test_single_page_keeps_its_first_and_last_line() -> None:
    parsed = parse_pdf(make_pdf([[("Only page.", 0)]]), [])
    assert parsed.text == "Acme Handbook Only page. Page 1 of 1\n"


def test_only_edge_lines_count_as_repeated() -> None:
    pages = [
        ["Acme", "Same sentence.", "Page 1"],
        ["Acme", "Same sentence.", "Page 2"],
        ["Acme", "Other text.", "Page 3"],
    ]
    assert repeated_edge_lines(pages) == {"Acme", "Page #"}


def test_without_bookmarks_everything_is_one_untitled_section() -> None:
    parsed = parse_pdf(make_pdf(SAMPLE_PAGES, bookmarks=False), [])
    assert parsed.title == ""
    assert [(s.heading, s.level) for s in parsed.sections] == [("", 0)]
    assert parsed.text.startswith("Staff Handbook This handbook is for all staff")


def test_pdf_without_text_is_an_error() -> None:
    blank = make_pdf([[]], header_and_footer=False)
    with pytest.raises(ValueError, match="no text layer"):
        parse_pdf(blank, [])


def test_section_invariants() -> None:
    parsed = parse_pdf(make_pdf(SAMPLE_PAGES), ["References"])
    assert parsed.sections[0].start == 0
    assert parsed.sections[-1].end == len(parsed.text)
    for section, next_section in zip(
        parsed.sections, parsed.sections[1:], strict=False
    ):
        assert section.end == next_section.start
    for section in parsed.sections:
        assert parsed.text[section.start : section.end].startswith(section.heading)


def test_same_input_gives_same_output() -> None:
    data = make_pdf(SAMPLE_PAGES)
    assert parse_pdf(data, []) == parse_pdf(data, [])


def test_pdf_files_use_the_pdf_loader() -> None:
    assert loader_for(Path("Handbook.PDF")) is parse_pdf
