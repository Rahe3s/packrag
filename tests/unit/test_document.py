import pytest

from packrag.ingest.document import clean


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("  two   spaces\tand\na newline ", "two spaces and a newline"),
        ("employ\xadees", "employees"),  # soft hyphen
        ("pass\u200bword", "password"),  # zero-width space
        ("\x7f Use a password", "Use a password"),  # control character
        ("a \x00 b", "a b"),
        ("Cafe\u0301", "Café"),  # NFC joins e + accent into one character
    ],
)
def test_clean(raw: str, expected: str) -> None:
    assert clean(raw) == expected


def test_clean_only_invisible_gives_empty_line() -> None:
    assert clean("\u200b\xad\x7f") == ""
