"""One issued invoice (or credit note) as a PDF (30 Nov 2026): the receipt e-mail's sheet, on A4.

* Nothing is fetched while rendering: every URL is refused (some of the sheet's text comes from a
  customer's billing details), so the logo is left out and the name stands in text.
* The same invoice gives the same bytes: a retried e-mail is the same message to the sender.
* The renderer (WeasyPrint) needs system libraries; where they are missing `render` raises
  `PdfUnavailableError` and everything else keeps working (a receipt goes without the attachment,
  the download answers 503)."""

from __future__ import annotations

import logging
import re
import uuid
from typing import Any

from app.credits.models import InvoiceDetailOut

logger = logging.getLogger("app.credits.invoice_pdf")

_IMG = re.compile(r"<img\b[^>]*>")
_PRINT = (
    "<style>@page{size:A4;margin:12mm}html,body{background:#ffffff!important}"
    "table[width='600'],table[width=\"600\"]{width:100%!important;max-width:100%!important}"
    "body table{font-family:'DejaVu Sans','Noto Sans','Noto Sans Telugu','Noto Sans Devanagari',"
    "'Noto Sans Kannada',Arial,sans-serif!important}</style></head>"
)


class PdfUnavailableError(Exception):
    """The PDF could not be made here."""


def sheet_html(inv: InvoiceDetailOut, support_email: str | None = None) -> str:
    from app.credits.receipt_email import sheet

    return _IMG.sub("", sheet(inv, support_email)).replace("</head>", _PRINT, 1)


def _refuse(url: str, *_: Any, **__: Any) -> Any:
    raise ValueError("an invoice is rendered without fetching anything")


def render(inv: InvoiceDetailOut, support_email: str | None = None) -> bytes:
    try:
        import weasyprint  # type: ignore[import-not-found, unused-ignore]
    except (ImportError, OSError) as exc:   # not installed, or its system libraries are not there
        raise PdfUnavailableError from exc
    try:
        page = weasyprint.HTML(string=sheet_html(inv, support_email), url_fetcher=_refuse)
        out = page.write_pdf(pdf_identifier=uuid.uuid5(uuid.NAMESPACE_URL, inv.number).bytes)
    except Exception as exc:  # noqa: BLE001 - a rendering fault never breaks a payment or a receipt
        logger.error("invoice pdf failed %s", exc.__class__.__name__)
        raise PdfUnavailableError from exc
    return bytes(out or b"")


def file_name(number: str) -> str:
    return f"Stack19-{number}.pdf"
