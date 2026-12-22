"""Turn a Word (.docx) file into canonical text plus sections, using heading styles."""

from io import BytesIO

import docx
from docx.table import Table
from docx.text.paragraph import Paragraph

from packrag.ingest.document import ParsedDocument, build_document


def heading_level(style_name: str) -> int:
    """Title and "Heading 1".."Heading 9" are headings; every other style is body (0)."""
    if style_name == "Title":
        return 1
    if style_name.startswith("Heading "):
        number = style_name.removeprefix("Heading ")
        if number.isdigit():
            return int(number)
    return 0


def table_lines(table: Table) -> list[tuple[int, str]]:
    """One body line per row, so a value stays next to the label in its row."""
    lines = []
    for row in table.rows:
        texts = []
        previous_cell = None
        for cell in row.cells:
            # A merged cell is returned once for every column it spans.
            if cell is previous_cell:
                continue
            texts.append(cell.text)
            previous_cell = cell
        lines.append((0, " | ".join(texts)))
    return lines


def parse_docx(data: bytes, skip_headings: list[str]) -> ParsedDocument:
    document = docx.Document(BytesIO(data))
    lines: list[tuple[int, str]] = []
    # In document order; headers, footers, footnotes and comments are not included.
    for block in document.iter_inner_content():
        if isinstance(block, Paragraph):
            level = 0
            if block.style is not None:
                level = heading_level(block.style.name)
            lines.append((level, block.text))
        if isinstance(block, Table):
            lines.extend(table_lines(block))
    return build_document(lines, skip_headings)
