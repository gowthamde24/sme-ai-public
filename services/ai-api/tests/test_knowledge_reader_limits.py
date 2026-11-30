"""The readers of uploaded files: the same text as before, work that grows with the size of the
file, and a limit on what a compressed file may open to."""

from __future__ import annotations

import random
import re
import time
import zlib

import pytest

from app.knowledge import readers

# the patterns the scans replace, kept here to compare with
_OLD_BLOCK = re.compile(rb"BT(.*?)ET", re.DOTALL)
_OLD_LITERAL = re.compile(rb"\(((?:\\.|[^\\()])*)\)")
_OLD_ARRAY = re.compile(rb"\[(.*?)\]\s*TJ", re.DOTALL)
_OLD_SHOW = re.compile(rb"\(((?:\\.|[^\\()])*)\)\s*(?:Tj|'|\")")
_MARKS = [b"BT", b"ET", b"(", b")", b"[", b"]", b"TJ", b"Tj", b"'", b" ", b"\n"]
_PARTS = [*_MARKS, b"abc", b"12", b"\\)", b"\\(", b"\\n"]
# text as a PDF writes it
_WRITTEN = [b"(Saree 500) Tj ", b"[(Kan) -2 (chi)] TJ ", b"(a \\(b\\) c) ' "]


def test_the_scans_find_what_the_patterns_found() -> None:
    rng = random.Random(7)  # noqa: S311 - repeatable test input
    for _ in range(3000):
        # well-formed pieces mixed with loose marks
        pieces = [rng.choice([*_WRITTEN, rng.choice(_PARTS)]) for _ in range(rng.randint(0, 14))]
        body = b"".join(pieces)
        assert list(readers._text_blocks(body)) == _OLD_BLOCK.findall(body), body  # noqa: SLF001
        assert list(readers._arrays(body)) == _OLD_ARRAY.findall(body), body  # noqa: SLF001
        # a backslash outside a literal is where a pattern search and a reader differ
        if b"\\" not in body:
            found = list(readers._literals(body))  # noqa: SLF001
            assert [t for t, _ in found] == _OLD_LITERAL.findall(body), body
            shown = [t for t, end in found if readers._AFTER_SHOW.match(body, end)]  # noqa: SLF001
            assert shown == _OLD_SHOW.findall(body), body


def _old_clean(text: str) -> str:
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+\n", "\n", text)).strip()


def test_the_clean_up_of_text_is_unchanged() -> None:
    rng = random.Random(11)  # noqa: S311 - repeatable test input
    for _ in range(2000):
        pieces = ["a", " ", "\t", "\n", "  \n", "సీర"]
        text = "".join(rng.choice(pieces) for _ in range(rng.randint(0, 30)))
        assert readers.clean(text) == _old_clean(text), repr(text)


_AWKWARD = [
    b"BT" * 200_000,
    b"BT " + b"[" * 400_000 + b" ET",
    b"BT " + b"(" * 400_000 + b" ET",
    b"BT " + b"(\\" * 200_000 + b" ET",
]


def _page(body: bytes) -> bytes:
    return b"stream\n" + body + b"\nendstream\n"


@pytest.mark.parametrize("body", _AWKWARD, ids=["blocks", "arrays", "marks", "escapes"])
def test_a_large_awkward_page_is_read_quickly(body: bytes) -> None:
    started = time.perf_counter()
    readers._pdf_text(_page(body))  # noqa: SLF001
    assert time.perf_counter() - started < 5.0


def test_long_runs_of_spaces_are_cleaned_quickly() -> None:
    started = time.perf_counter()
    readers.clean(" " * 300_000 + "x")
    assert time.perf_counter() - started < 2.0


def test_a_compressed_page_may_open_only_so_far(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(readers, "MAX_UNZIPPED", 1000)
    small = zlib.compress(b"BT (Silk saree 500 rupees) Tj ET")
    assert "Silk saree" in readers._pdf_text(_page(small))  # noqa: SLF001
    with pytest.raises(readers.TooLarge):
        readers._pdf_text(_page(zlib.compress(b"x" * 5000)))  # noqa: SLF001
    two = _page(zlib.compress(b"y" * 600)) * 2
    with pytest.raises(readers.TooLarge):  # the limit is for the whole file
        readers._pdf_text(two)  # noqa: SLF001
