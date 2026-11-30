"""Reading what the Owner uploads (job DR / A1): a brochure, a price list, an FAQ. Only the TEXT is kept; the file is read in memory and dropped.

  * plain text, Markdown, CSV and HTML are decoded;
  * a Word document (.docx) is read with the standard library (a zip of XML; the paragraphs and table cells in order);
  * a PDF with real text is read with the standard library (best effort: the text operators of the page streams); a scanned PDF or a PDF whose fonts hide the text gives too little and is treated as an image;
  * an image (png, jpeg, webp) and a scanned PDF need an OCR/vision reader: a `DocumentReader` that is configured separately (none today: 503 `reader_unavailable`, "type or paste it instead").

The file type is decided by its first bytes, not by the name or the type the browser claimed. A Word file or a PDF bigger than 20 MB once opened is refused. Nothing here reads the network."""

from __future__ import annotations

import html
import io
import re
import zipfile
import zlib
from collections.abc import Iterator
from typing import Protocol

from app.knowledge.models import MAX_FILE_BYTES, MAX_PASTE_CHARS

MIN_PDF_TEXT = 40
MAX_UNZIPPED = 20 * 1024 * 1024


class ReaderError(Exception):
    """A constant `code`; never file content."""

    code = "unreadable_file"


class TooLarge(ReaderError):
    code = "source_too_large"


class Unsupported(ReaderError):
    code = "unsupported_type"


class Unreadable(ReaderError):
    code = "unreadable_file"


class NoText(ReaderError):
    code = "no_text_found"


class ReaderUnavailable(ReaderError):
    code = "reader_unavailable"


class DocumentReader(Protocol):
    """Reads text out of an image or a scanned PDF (OCR or a vision model). Behind an interface: none is configured today."""

    name: str

    def read(self, data: bytes, kind: str) -> str: ...


class FakeDocumentReader:
    """For tests and local runs: 'reads' a fixed text from any image or scanned PDF."""

    name = "fake"

    def __init__(self, text: str = "Sample brochure. Open every day from 10 am to 6 pm. Site visits are free.") -> None:
        self.text, self.calls = text, 0

    def read(self, data: bytes, kind: str) -> str:
        self.calls += 1
        return self.text


def sniff(data: bytes) -> str:
    """text | docx | pdf | image | unknown, from the first bytes."""
    head = data[:8]
    if data.startswith(b"%PDF-"):
        return "pdf"
    if head.startswith(b"PK\x03\x04"):
        return "docx" if _is_docx(data) else "unknown"
    if head.startswith(b"\x89PNG") or head.startswith(b"\xff\xd8\xff") or (head.startswith(b"RIFF") and data[8:12] == b"WEBP"):
        return "image"
    if b"\x00" in data[:2048] and not (data.startswith(b"\xff\xfe") or data.startswith(b"\xfe\xff")):
        return "unknown"
    return "text"


def _is_docx(data: bytes) -> bool:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            return "word/document.xml" in z.namelist()
    except zipfile.BadZipFile:
        return False


def _decode(data: bytes) -> str:
    # UTF-16 only when it says so (a byte-order mark): otherwise Windows text (cp1252) would be misread as UTF-16
    order = ("utf-16",) if data[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "cp1252", "latin-1")
    for encoding in order:
        try:
            return data.decode(encoding)
        except (UnicodeDecodeError, UnicodeError):
            continue
    raise Unreadable


def _strip_html(text: str) -> str:
    text = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", text)
    text = re.sub(r"(?i)</(p|div|li|tr|h[1-6]|br)\s*>|<br\s*/?>", "\n", text)
    return html.unescape(re.sub(r"(?s)<[^<>]*>", " ", text))   # no "<" inside a tag: each "<" scans to the next "<" or ">", never to the end of a 5 MB file (code scanning: py/polynomial-redos)


def _docx_text(data: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED:
                raise TooLarge
            xml = z.read("word/document.xml").decode("utf-8", errors="replace")
    except (zipfile.BadZipFile, KeyError):
        raise Unreadable from None
    xml = re.sub(r"</w:p>", "\n", xml)
    xml = re.sub(r"</w:tc>", " | ", xml)
    xml = re.sub(r"<w:tab/>", "\t", xml)
    xml = re.sub(r"<w:br\s*/?>", "\n", xml)
    pieces = re.sub(r"<(?!/?w:t[ >/])[^>]*>", "", xml)   # drop every tag except the text runs
    return html.unescape(re.sub(r"</?w:t[^>]*>", "", pieces))


_STREAM_START = re.compile(rb"stream\r?\n")
_STREAM_END = b"\nendstream"


def _streams(data: bytes) -> Iterator[bytes]:
    """The bodies between `stream` and `endstream`, found in ONE pass: a start with no end after it means no later start has one either, so the scan stops (a regex with a lazy middle rescans to the end of the file from every start: code scanning py/polynomial-redos)."""
    pos = 0
    while (start := _STREAM_START.search(data, pos)) is not None:
        end = data.find(_STREAM_END, start.end())
        if end < 0:
            return
        body = data[start.end() : end]
        yield body[:-1] if body.endswith(b"\r") else body
        pos = end + len(_STREAM_END)
# every scan below reads its input ONCE: an uploaded file must never make the work grow faster than its size (a pattern with an open middle starts again from every opening mark)
_LITERAL_MARK = re.compile(rb"\\.|[()]")   # an escaped byte, or an opening or closing mark of a literal string
_PDF_SPACE = frozenset(b" \t\n\r\f\v")


def _is_shown(body: bytes, end: int) -> bool:
    """Does a text-showing operator (Tj, ' or ") follow the string that ended at `end`? Plain steps over the blanks: each is looked at once."""
    while end < len(body) and body[end] in _PDF_SPACE:
        end += 1
    return body.startswith((b"Tj", b"'", b'"'), end)
_ARRAY_END = re.compile(rb"\]\s*TJ")


def _text_blocks(raw: bytes) -> Iterator[bytes]:
    """The bodies between `BT` and `ET`, in order."""
    pos = 0
    while (start := raw.find(b"BT", pos)) >= 0:
        end = raw.find(b"ET", start + 2)
        if end < 0:
            return
        yield raw[start + 2 : end]
        pos = end + 2


def _literals(body: bytes) -> Iterator[tuple[bytes, int]]:
    """Each literal string `( … )` without an unescaped mark inside, with where it ends."""
    start: int | None = None
    for mark in _LITERAL_MARK.finditer(body):
        token = mark.group()
        if token == b"(":
            start = mark.end()
        elif token == b")" and start is not None:
            yield body[start : mark.start()], mark.end()
            start = None


def _arrays(body: bytes) -> Iterator[bytes]:
    """The inside of each `[ … ] TJ`."""
    pos = 0
    for end in _ARRAY_END.finditer(body):
        start = body.find(b"[", pos, end.start())
        if start >= 0:
            yield body[start + 1 : end.start()]
            pos = end.end()


def _inflate(raw: bytes, room: int) -> bytes:
    """A compressed page stream, opened up to `room` bytes (more than that is refused); a stream that is not compressed comes back as it is."""
    opener = zlib.decompressobj()
    try:
        out = opener.decompress(raw, room + 1)
    except zlib.error:
        out = raw
    else:
        if not opener.eof and len(out) <= room:   # cut short: treated as not compressed, as before
            out = raw
    if len(out) > room:
        raise TooLarge
    return out
_ESCAPES = {ord("n"): b"\n", ord("r"): b"\n", ord("t"): b"\t", ord("b"): b"", ord("f"): b"", ord("("): b"(", ord(")"): b")", ord("\\"): b"\\"}


def _unescape(raw: bytes) -> bytes:
    out, i = bytearray(), 0
    while i < len(raw):
        c = raw[i]
        if c == 0x5C and i + 1 < len(raw):
            n = raw[i + 1]
            if n in _ESCAPES:
                out += _ESCAPES[n]
                i += 2
                continue
            if 0x30 <= n <= 0x37:
                j = i + 1
                octal = b""
                while j < len(raw) and len(octal) < 3 and 0x30 <= raw[j] <= 0x37:
                    octal += raw[j : j + 1]
                    j += 1
                out.append(int(octal, 8) & 0xFF)
                i = j
                continue
            i += 1
            continue
        out.append(c)
        i += 1
    return bytes(out)


def _pdf_text(data: bytes) -> str:
    """Best effort with the standard library: inflate the page streams and read the text-showing operators. A PDF whose fonts do not map characters plainly (most Indian-language PDFs) yields little: the caller then treats it as a scan."""
    chunks: list[str] = []
    room = MAX_UNZIPPED
    for packed in _streams(data):
        raw = _inflate(packed, room)
        room -= len(raw)
        for body in _text_blocks(raw):
            line: list[bytes] = [_unescape(shown) for shown, end in _literals(body) if _is_shown(body, end)]
            for inside in _arrays(body):
                line.append(b"".join(_unescape(piece) for piece, _ in _literals(inside)))
            if line:
                chunks.append(b" ".join(line).decode("latin-1"))
    text = "\n".join(chunks)
    return re.sub(r"[^\S\n]+", " ", text)


def _readable(text: str) -> bool:
    letters = sum(ch.isalpha() for ch in text)
    return len(text.strip()) >= MIN_PDF_TEXT and letters / max(1, len(text.replace(" ", "").replace("\n", ""))) > 0.6


def clean(text: str) -> str:
    """The text as it is kept: no zero-width or control characters the database refuses, blank lines folded, at most 60,000 characters."""
    text = re.sub(r"[\u0001-\u0008\u000b\u000c\u000e-\u001f\u007f-\u009f​  ‪-‮⁠-⁤⁦-⁩﻿]", "", text)
    *lines, last = text.split("\n")
    text = "\n".join([*(line.rstrip(" \t") for line in lines), last])   # blanks at the ends of lines go
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text[:MAX_PASTE_CHARS]


def read_document(data: bytes, ocr: DocumentReader | None = None) -> str:
    """The text of an uploaded file. Raises a ReaderError with a constant code."""
    if len(data) > MAX_FILE_BYTES:
        raise TooLarge
    if not data:
        raise Unreadable
    kind = sniff(data)
    if kind == "unknown":
        raise Unsupported
    if kind == "text":
        text = _decode(data)
        if "<html" in text[:2000].lower() or "</p>" in text.lower()[:20000]:
            text = _strip_html(text)
    elif kind == "docx":
        text = _docx_text(data)
    elif kind == "pdf":
        text = _pdf_text(data)
        if not _readable(text):
            if ocr is None:
                raise ReaderUnavailable
            text = ocr.read(data, "pdf")
    else:
        if ocr is None:
            raise ReaderUnavailable
        text = ocr.read(data, "image")
    text = clean(text)
    if not text:
        raise NoText
    return text
