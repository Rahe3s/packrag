from pathlib import Path

import pytest

from packrag.ingest.html import parse_html
from packrag.ingest.loaders import loader_for
from packrag.pack.loader import PackError


@pytest.mark.parametrize("name", ["page.html", "page.htm", "PAGE.HTML"])
def test_html_files_use_the_html_parser(name: str) -> None:
    assert loader_for(Path(name)) is parse_html


def test_unsupported_file_type_names_the_file() -> None:
    with pytest.raises(PackError) as error:
        loader_for(Path("source") / "notes.txt")
    message = str(error.value)
    assert "notes.txt" in message
    assert "'.txt'" in message
    assert ".html" in message
