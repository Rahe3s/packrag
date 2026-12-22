import unicodedata
from pathlib import Path

import pytest

from packrag.ingest.document import ParsedDocument
from packrag.ingest.html import parse_html

SAMPLE = Path(__file__).resolve().parents[1] / "fixtures" / "html" / "sample.html"

EXPECTED_TEXT = (
    "Sample Test\n"
    "What is a sample test?\n"
    "A sample test measures the amount of something in your blood.\n"
    "First item\n"
    "Second item\n"
    "nested item\n"
    "What do the results mean?\n"
    "Line one line two with a non-breaking space.\n"
    "Café results\n"
    "Ask your provider.\n"
)


def parse_sample(skip_headings: list[str]) -> ParsedDocument:
    return parse_html(SAMPLE.read_bytes(), skip_headings)


def test_text_is_exactly_the_content() -> None:
    parsed = parse_sample(["References"])
    assert parsed.title == "Sample Test"
    assert parsed.text == EXPECTED_TEXT


def test_headings_and_levels() -> None:
    parsed = parse_sample(["References"])
    assert [(section.heading, section.level) for section in parsed.sections] == [
        ("Sample Test", 1),
        ("What is a sample test?", 2),
        ("What do the results mean?", 2),
        ("Café results", 3),
    ]


@pytest.mark.parametrize(
    "marker",
    ["SCRIPT", "NAV", "COMMENT", "ASIDE", "FOOTER", "REFERENCE", "More references"],
)
def test_page_furniture_and_skipped_sections_are_left_out(marker: str) -> None:
    assert marker not in parse_sample(["References"]).text


def test_skipped_section_is_kept_when_not_configured() -> None:
    parsed = parse_sample([])
    headings = [section.heading for section in parsed.sections]
    assert "References" in headings
    assert "More references" in headings
    assert "REFERENCE TEXT again." in parsed.text


def test_each_section_starts_with_its_heading() -> None:
    parsed = parse_sample(["References"])
    for section in parsed.sections:
        section_text = parsed.text[section.start : section.end]
        assert section_text.startswith(section.heading + "\n")


def test_sections_are_in_order_and_cover_the_whole_text() -> None:
    parsed = parse_sample(["References"])
    sections = parsed.sections
    assert sections[0].start == 0
    for current, following in zip(sections, sections[1:], strict=False):
        assert current.end == following.start
    assert sections[-1].end == len(parsed.text)


def test_text_is_normalised() -> None:
    text = parse_sample([]).text
    assert "\r" not in text
    assert "  " not in text
    assert "\n\n" not in text
    assert unicodedata.is_normalized("NFC", text)


def test_same_input_gives_same_output() -> None:
    assert parse_sample(["References"]) == parse_sample(["References"])


def test_text_before_first_heading_gets_an_untitled_section() -> None:
    html = b"<html><body><p>Intro</p><h2>Part</h2><p>Body</p></body></html>"
    parsed = parse_html(html, [])
    assert parsed.text == "Intro\nPart\nBody\n"
    assert parsed.title == ""
    assert [(section.heading, section.level) for section in parsed.sections] == [
        ("", 0),
        ("Part", 2),
    ]


def test_page_without_body_is_rejected() -> None:
    with pytest.raises(ValueError, match="body"):
        parse_html(b"<p>just a fragment</p>", [])
