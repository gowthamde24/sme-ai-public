"""The invoice as a PDF (30 Nov 2026): the receipt's own sheet, nothing fetched, the same bytes each
time; the receipt carries it when it can be made and goes without it when it cannot."""

from __future__ import annotations

import base64
import io
import json
import zipfile
from typing import Any

import httpx
import pytest

from app.billing.resend_sender import ResendEmailSender
from app.credits import invoice_pdf
from app.credits.receipt_email import compose_receipt
from app.credits.service import invoice_out
from tests.fakes import TENANT_B, auth
from tests.test_admin_console import world as staff_world
from tests.test_credits_topup import CR, URL, make_order, sign, world
from tests.test_invoice_layout_and_receipts import SELLER, TENANT, row


def invoice(**kw: Any) -> Any:
    return invoice_out(row(**{**SELLER, **kw}))


def test_the_sheet_has_the_invoice_and_no_picture_to_fetch_and_no_button() -> None:
    page = invoice_pdf.sheet_html(invoice(buyer_name='<img src="http://x.test/a">Shop'))
    assert "S19-2627-000019" in page and "590" in page and "@page{size:A4" in page
    assert "<img" not in page, "neither our logo nor anything a buyer typed"
    assert "&lt;img" in page, "the buyer's text is text"
    assert "/billing/invoices/" not in page


def test_nothing_is_ever_fetched() -> None:
    with pytest.raises(ValueError):
        invoice_pdf._refuse("file:///etc/hosts")  # noqa: SLF001


def test_the_receipt_carries_the_pdf_or_goes_without_it(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(invoice_pdf, "render", lambda *a, **k: b"%PDF-made")
    mail = compose_receipt(invoice(), "owner@example.test", TENANT, None)
    assert mail.attachments == (("Stack19-S19-2627-000019.pdf", b"%PDF-made"),)

    def unavailable(*a: Any, **k: Any) -> bytes:
        raise invoice_pdf.PdfUnavailableError

    monkeypatch.setattr(invoice_pdf, "render", unavailable)
    bare = compose_receipt(invoice(), "owner@example.test", TENANT, None)
    assert bare.attachments == () and bare.html == mail.html
    assert bare.idempotency_key != mail.idempotency_key, "a different message has its own key"


def test_the_sender_sends_the_file_along() -> None:
    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={"id": "m1"})

    sender = ResendEmailSender("re_test_key", "billing@example.test",
                               client=httpx.Client(transport=httpx.MockTransport(handler)))
    monkey = compose_receipt(invoice(), "owner@example.test", TENANT, None)
    from dataclasses import replace

    assert sender.send(replace(monkey, attachments=(("a.pdf", b"%PDF-1"),)))
    assert seen[0]["attachments"] == [{"filename": "a.pdf",
                                       "content": base64.b64encode(b"%PDF-1").decode()}]


def _paid() -> tuple[Any, str]:
    client, ledger, _ = world()
    order = make_order(client, 1000)
    client.post(f"{CR}/topups/{order['order_id']}/confirm", headers=auth("a_owner"),
                json={"payment_id": "pay_ABC123",
                      "signature": sign(order["order_id"], "pay_ABC123")})
    return client, f"{URL}/gst-invoices/{ledger.invoices[0]}/pdf"


def test_the_owner_and_admin_download_it(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(invoice_pdf, "render", lambda *a, **k: b"%PDF-made")
    client, url = _paid()
    got = client.get(url, headers=auth("a_admin"))
    assert got.status_code == 200 and got.content == b"%PDF-made"
    assert got.headers["content-type"] == "application/pdf"
    assert got.headers["content-disposition"].startswith('attachment; filename="Stack19-S19-')
    assert got.headers["cache-control"] == "no-store"
    assert client.get(url, headers=auth("a_sales")).status_code == 403
    other = url.replace(url.split("/tenants/")[1].split("/")[0], str(TENANT_B.id))
    assert client.get(other, headers=auth("a_owner")).status_code in (403, 404)


def test_when_it_cannot_be_made_the_answer_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    def unavailable(*a: Any, **k: Any) -> bytes:
        raise invoice_pdf.PdfUnavailableError

    monkeypatch.setattr(invoice_pdf, "render", unavailable)
    client, url = _paid()
    got = client.get(url, headers=auth("a_owner"))
    assert (got.status_code, got.json()["error"]["code"]) == (503, "pdf_unavailable")


def test_the_real_renderer_makes_the_same_a4_pdf_twice() -> None:
    try:
        first = invoice_pdf.render(invoice(buyer_name="పద్మ Silks"))
    except invoice_pdf.PdfUnavailableError:
        pytest.skip("the PDF renderer is not installed here")
    assert first.startswith(b"%PDF-") and len(first) > 3000
    assert invoice_pdf.render(invoice(buyer_name="పద్మ Silks")) == first


def _documents(count: int = 2) -> dict[str, Any]:
    items = [{**row(**{**SELLER, "number": f"S19-2627-{n:06d}", "cgst_paise": 4500,
                       "sgst_paise": 4500, "tax_split": "cgst_sgst"}),
              "business_name": "=Lakshmi Silks"} for n in range(1, count + 1)]
    return {"count": count, "max": 200, "too_many": False, "items": items}


def _zip_url() -> str:
    return "/v1/admin/money/invoices.zip?from=2026-11-01&to=2026-11-30"


def test_staff_download_the_register_and_every_pdf(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(invoice_pdf, "render", lambda inv, *a, **k: b"%PDF-" + inv.number.encode())
    client, fake = staff_world()
    fake.invoice_documents = lambda *a: _documents()  # type: ignore[attr-defined]
    got = client.get(_zip_url(), headers=auth("a_owner"))
    assert got.status_code == 200 and got.headers["content-type"] == "application/zip", got.text
    z = zipfile.ZipFile(io.BytesIO(got.content))
    assert sorted(z.namelist()) == [
        "pdf/Stack19-S19-2627-000001.pdf", "pdf/Stack19-S19-2627-000002.pdf",
        "stack19-invoices-2026-11-01-2026-11-30.csv"]
    lines = z.read("stack19-invoices-2026-11-01-2026-11-30.csv").decode().splitlines()
    assert "TEST MODE" in lines[0], "no live payment keys here"
    assert lines[1].split(",")[-6:] == ["buyer_state_code", "sac", "cgst_inr", "sgst_inr",
                                        "igst_inr", "against_invoice"]
    assert '"\'=Lakshmi Silks"' in lines[2] and ',45.00,45.00,0.00,' in lines[2]


def test_a_period_too_large_is_refused_whole(monkeypatch: pytest.MonkeyPatch) -> None:
    client, fake = staff_world()
    fake.invoice_documents = lambda *a: {  # type: ignore[attr-defined]
        "count": 350, "max": 200, "too_many": True, "items": []}
    got = client.get(_zip_url(), headers=auth("a_owner"))
    assert (got.status_code, got.json()["error"]["code"]) == (422, "too_many_invoices")


def test_the_register_says_test_mode_only_without_live_keys() -> None:
    from datetime import date

    from app.admin.service import _register

    day = date(2026, 11, 30)
    assert "TEST MODE" in _register(day, day, [], False).splitlines()[0]
    assert "TEST MODE" not in _register(day, day, [], True).splitlines()[0]
