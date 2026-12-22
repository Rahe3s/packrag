"""Turn a saved HTML page into canonical text plus sections (character ranges into it)."""

from bs4 import BeautifulSoup, Comment, Tag

from packrag.ingest.document import ParsedDocument, build_document

HEADING_TAGS = ["h1", "h2", "h3", "h4", "h5", "h6"]
# Each of these starts a new line of text. Containers like div are included so that
# loose text in two different divs never runs together.
LINE_TAGS = HEADING_TAGS + [
    "p",
    "li",
    "td",
    "th",
    "dt",
    "dd",
    "blockquote",
    "pre",
    "caption",
    "figcaption",
    "div",
    "section",
    "article",
    "main",
    "body",
]
# Page furniture, not content. "header" is not here: some sites put the h1 inside one.
NOISE_TAGS = [
    "script",
    "style",
    "noscript",
    "template",
    "nav",
    "footer",
    "aside",
    "form",
]


def collect_lines(content: Tag) -> list[tuple[str, str]]:
    """Return (tag name, raw text) per line, in page order."""
    line_tags: list[str] = []
    line_texts: list[str] = []
    previous_owner = None
    # Walk every piece of text in order; pieces with the same nearest line tag
    # (the same paragraph, heading, list item...) are joined into one line.
    for piece in content.find_all(string=True):
        if isinstance(piece, Comment):
            continue
        owner = piece.find_parent(LINE_TAGS)
        # Never None: content itself is an article, main or body.
        assert owner is not None
        if owner is previous_owner:
            line_texts[-1] += piece
        else:
            line_tags.append(owner.name)
            line_texts.append(str(piece))
            previous_owner = owner
    return list(zip(line_tags, line_texts, strict=True))


def parse_html(html: bytes, skip_headings: list[str]) -> ParsedDocument:
    # Bytes, not str: BeautifulSoup reads the page's own charset declaration.
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.find_all(NOISE_TAGS):
        tag.decompose()
    for line_break in soup.find_all("br"):
        line_break.replace_with(" ")

    content = soup.find("article") or soup.find("main") or soup.find("body")
    if not isinstance(content, Tag):
        raise ValueError("page has no <article>, <main> or <body>")

    lines = []
    for tag_name, raw in collect_lines(content):
        level = 0
        if tag_name in HEADING_TAGS:
            level = int(tag_name[1])
        lines.append((level, raw))
    return build_document(lines, skip_headings)
