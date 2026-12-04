"""A private Google Sheet, read by sharing it with OUR service-account address (connectors v2): the signed token request, the sheet read as CSV rows, the public-first composite, and the two routes. A fake Google over httpx's mock transport and a throwaway key: no network, no real account."""

# ruff: noqa: E501, S105

from __future__ import annotations

import json
from typing import Any

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.lead_sources.service import LeadSourcesService
from app.lead_sources.sheets import FakeSheetFetcher, SheetError, SheetRef
from app.lead_sources.sheets_private import (
    OAUTH_ENDPOINT,
    SHEETS_API,
    PublicThenPrivate,
    ServiceAccountSheets,
)
from tests.dr_sources_fakes import FakeLeadSourcesRepository, Receiver
from tests.fakes import TENANT_A, auth, make_client

T = f"/v1/tenants/{TENANT_A.id}"
EMAIL = "stack19-sheets@stack19-test.iam.gserviceaccount.com"
SHEET = "1AbCdEfGhIjKlMnOpQrStUvWxYz0123"
URL = f"https://docs.google.com/spreadsheets/d/{SHEET}/edit#gid=0"
_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PEM = _KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
PUBLIC = _KEY.public_key()
KEY_JSON = json.dumps({"type": "service_account", "client_email": EMAIL, "private_key": PEM})


class FakeGoogle:
    """The token endpoint and the Sheets API. `answers` maps a path suffix to (status, body)."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, str | None]] = []
        self.assertions: list[str] = []
        self.answers: dict[str, tuple[int, Any]] = {}
        self.sheet = [["Name", "Phone", "Note"], ["Asha", "90000 00001", "saree"]]

    def handle(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.calls.append((request.method, url, request.headers.get("authorization")))
        if url == OAUTH_ENDPOINT:
            form = dict(p.split("=", 1) for p in request.content.decode().split("&"))
            self.assertions.append(form["assertion"].replace("%2E", "."))
            return httpx.Response(200, json={"access_token": "ya29.fake", "expires_in": 3599})
        for suffix, (status, body) in self.answers.items():
            if url.endswith(suffix) or suffix in url:
                return httpx.Response(status, json=body) if isinstance(body, dict) else httpx.Response(status, text=str(body))
        if "fields=sheets.properties" in url:
            return httpx.Response(200, json={"sheets": [{"properties": {"sheetId": 0, "title": "Leads"}}, {"properties": {"sheetId": 77, "title": "It's other"}}]})
        if "/values/" in url:
            title = "Leads" if "Leads" in url else "It%27s%20other"
            return httpx.Response(200, json={"values": self.sheet if title == "Leads" else [["X"], ["y"]]})
        return httpx.Response(599)


def reader(g: FakeGoogle) -> ServiceAccountSheets:
    r = ServiceAccountSheets.from_key(KEY_JSON, client=httpx.Client(transport=httpx.MockTransport(g.handle)))
    assert r is not None
    return r


def test_only_a_real_service_account_key_turns_the_feature_on() -> None:
    assert ServiceAccountSheets.from_key(None) is None and ServiceAccountSheets.from_key("") is None and ServiceAccountSheets.from_key("not json") is None
    assert ServiceAccountSheets.from_key(json.dumps({"type": "authorized_user", "client_email": EMAIL, "private_key": PEM})) is None
    assert ServiceAccountSheets.from_key(json.dumps({"type": "service_account", "client_email": "x@evil.test", "private_key": PEM})) is None
    r = reader(FakeGoogle())
    assert r.address == EMAIL and "PRIVATE" not in repr(r) and PEM not in repr(r)


def test_the_sheet_is_read_with_a_signed_token_and_comes_back_as_csv() -> None:
    g = FakeGoogle()
    data = reader(g).fetch(SheetRef(SHEET, None)).decode()
    assert data.splitlines() == ["Name,Phone,Note", "Asha,90000 00001,saree"]
    claims = jwt.decode(g.assertions[0], PUBLIC, algorithms=["RS256"], audience=OAUTH_ENDPOINT)
    assert claims["iss"] == EMAIL and claims["scope"].endswith("spreadsheets.readonly")
    assert all(call[1].startswith((OAUTH_ENDPOINT, SHEETS_API)) for call in g.calls), "only Google's own addresses are contacted"
    assert [c[2] for c in g.calls if c[1].startswith(SHEETS_API)] == ["Bearer ya29.fake"] * 2


def test_a_gid_picks_that_tab_and_a_second_read_reuses_the_token() -> None:
    g = FakeGoogle()
    r = reader(g)
    assert r.fetch(SheetRef(SHEET, "77")).decode().splitlines() == ["X", "y"]
    r.fetch(SheetRef(SHEET, "0"))
    assert len(g.assertions) == 1
    with pytest.raises(SheetError) as err:
        r.fetch(SheetRef(SHEET, "999"))
    assert err.value.code == "sheet_not_found"


@pytest.mark.parametrize(("status", "body", "code"), [(403, {"error": {}}, "sheet_not_public"), (404, {"error": {}}, "sheet_not_found"), (400, "This operation is not supported for this document", "not_a_sheet"), (500, {}, "unreachable")])
def test_google_refusals_become_closed_words(status: int, body: Any, code: str) -> None:
    g = FakeGoogle()
    g.answers["fields=sheets.properties(sheetId,title)"] = (status, body)
    with pytest.raises(SheetError) as err:
        reader(g).fetch(SheetRef(SHEET, None))
    assert err.value.code == code


def test_a_published_link_cannot_be_shared_and_is_not_tried() -> None:
    g = FakeGoogle()
    with pytest.raises(SheetError) as err:
        reader(g).fetch(SheetRef("2PACX-1vAbCdEfGhIjKlMnOpQrStUvWxYz", None))
    assert err.value.code == "sheet_not_public" and g.calls == []


def test_an_open_sheet_never_uses_the_key_and_a_closed_one_does() -> None:
    g = FakeGoogle()
    both = PublicThenPrivate(FakeSheetFetcher({SHEET: "A,B\n1,2\n"}), reader(g))
    assert both.fetch(SheetRef(SHEET, None)) == b"A,B\n1,2\n" and g.calls == []
    closed = PublicThenPrivate(FakeSheetFetcher({}), reader(g))
    assert closed.fetch(SheetRef(SHEET, None)).startswith(b"Name,Phone")
    with pytest.raises(SheetError):
        PublicThenPrivate(FakeSheetFetcher({}), None).fetch(SheetRef(SHEET, None))
    with pytest.raises(SheetError) as err:
        PublicThenPrivate(FakeSheetFetcher({SHEET: SheetError("unreachable")}), reader(g)).fetch(SheetRef(SHEET, None))
    assert err.value.code == "unreachable", "only 'not public' falls through to the key"


# ---------------------------------------------------------------------------------------------------------- the routes
def world(*, key: bool, sheets: Any, google: FakeGoogle | None = None) -> Any:
    g = google or FakeGoogle()
    private = reader(g) if key else None
    service = LeadSourcesService(FakeLeadSourcesRepository(), receiver=Receiver(), inbound_domain="leads.example.test", public_base_url="https://api.example.test",
                                 sheets=PublicThenPrivate(sheets, private), service_account_email=private.address if private else None, private_sheets=private is not None)
    client, _ = make_client(lead_sources=service)
    return client


def test_the_share_address_is_only_offered_once_the_key_exists() -> None:
    off = world(key=False, sheets=FakeSheetFetcher())
    assert off.get(f"{T}/lead-sources/sheets/share-address", headers=auth("a_owner")).json() == {"address": None, "available": False}
    on = world(key=True, sheets=FakeSheetFetcher())
    assert on.get(f"{T}/lead-sources/sheets/share-address", headers=auth("a_owner")).json() == {"address": EMAIL, "available": True}
    modes = {m["mode"]: m for m in on.get(f"{T}/lead-sheet-links/access", headers=auth("a_owner")).json()["modes"]}
    assert modes["service_account"]["available"] is True
    assert on.get(f"{T}/lead-sources/sheets/share-address", headers=auth("a_viewer")).status_code == 403


def test_check_says_readable_with_the_column_names_only() -> None:
    c = world(key=True, sheets=FakeSheetFetcher({SHEET: "Name,Mob. No.,Note\nAsha,90000 00001,x\n"}))
    r = c.post(f"{T}/lead-sources/sheets/check", json={"url": URL}, headers=auth("a_owner"))
    assert r.status_code == 200 and r.json() == {"readable": True, "columns": ["Name", "Mob. No.", "Note"], "reason": None, "share_with": None}
    assert "Asha" not in r.text, "no row is ever shown"


def test_check_names_why_a_sheet_cannot_be_read() -> None:
    cases: list[tuple[dict[str, bytes | str | SheetError], str]] = [({}, "not_shared"), ({SHEET: SheetError("sheet_not_found")}, "not_found"), ({SHEET: SheetError("not_a_sheet")}, "not_a_sheet")]
    for sheets, reason in cases:
        c = world(key=False, sheets=FakeSheetFetcher(sheets))
        assert c.post(f"{T}/lead-sources/sheets/check", json={"url": URL}, headers=auth("a_owner")).json() == {"readable": False, "columns": [], "reason": reason, "share_with": None}
    c = world(key=False, sheets=FakeSheetFetcher())
    assert c.post(f"{T}/lead-sources/sheets/check", json={"url": "https://evil.test/x"}, headers=auth("a_owner")).json()["reason"] == "not_a_sheet"
    down = world(key=False, sheets=FakeSheetFetcher({SHEET: SheetError("unreachable")}))
    assert down.post(f"{T}/lead-sources/sheets/check", json={"url": URL}, headers=auth("a_owner")).status_code == 502


def test_a_private_sheet_shared_with_the_address_is_readable_and_checks_are_limited() -> None:
    from app.lead_sources import routes

    routes.SHEET_CHECKS = routes.SlidingWindow(20, 60)  # type: ignore[attr-defined]
    c = world(key=True, sheets=FakeSheetFetcher({}))
    r = c.post(f"{T}/lead-sources/sheets/check", json={"url": URL}, headers=auth("a_owner"))
    assert r.json() == {"readable": True, "columns": ["Name", "Phone", "Note"], "reason": None, "share_with": None}
    codes = [c.post(f"{T}/lead-sources/sheets/check", json={"url": URL}, headers=auth("a_owner")).status_code for _ in range(21)]
    assert 429 in codes


@pytest.fixture(autouse=False)
def fresh_check_window() -> None:
    from app.lead_sources import routes

    routes.SHEET_CHECKS = routes.SlidingWindow(20, 60)  # type: ignore[attr-defined]


def test_the_fix_for_a_sheet_that_is_not_shared_is_the_address_to_share_with_and_then_it_reads(fresh_check_window: None) -> None:
    """The path a shop walks: check says not shared and names OUR address; the shop shares it; the SAME check now reads the columns. Without our key there is no address to name (the sheet must be open to anyone with the link)."""
    google = FakeGoogle()
    google.answers[SHEET] = (403, {"error": {"status": "PERMISSION_DENIED"}})   # Google: not shared with our account
    keyed = world(key=True, sheets=FakeSheetFetcher({SHEET: SheetError("sheet_not_public")}), google=google)
    first = keyed.post(f"{T}/lead-sources/sheets/check", json={"url": URL}, headers=auth("a_owner")).json()
    assert first == {"readable": False, "columns": [], "reason": "not_shared", "share_with": EMAIL}
    google.answers.clear()   # the shop shares the sheet with the address
    again = keyed.post(f"{T}/lead-sources/sheets/check", json={"url": URL}, headers=auth("a_owner")).json()
    assert again == {"readable": True, "columns": ["Name", "Phone", "Note"], "reason": None, "share_with": None}
    unkeyed = world(key=False, sheets=FakeSheetFetcher({SHEET: SheetError("sheet_not_public")}))
    assert unkeyed.post(f"{T}/lead-sources/sheets/check", json={"url": URL}, headers=auth("a_owner")).json()["share_with"] is None


def test_a_published_to_the_web_link_gets_its_own_reason_because_there_is_nothing_to_share(fresh_check_window: None) -> None:
    published = "https://docs.google.com/spreadsheets/d/e/2PACX-1vAbCdEfGhIjKlMnOpQrStUv/pub?output=csv"
    c = world(key=True, sheets=FakeSheetFetcher({"2PACX-1vAbCdEfGhIjKlMnOpQrStUv": SheetError("sheet_not_public")}))
    got = c.post(f"{T}/lead-sources/sheets/check", json={"url": published}, headers=auth("a_owner")).json()
    assert got == {"readable": False, "columns": [], "reason": "published_link", "share_with": None}
