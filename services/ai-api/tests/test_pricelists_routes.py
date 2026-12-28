"""The price-list import routes with a fake data layer and the REAL pinned parser: who may use them, what a preview shows, that a commit parses again and sends only validated items with the caller's
token, replay, the closed issue codes (never a cell), and what a hostile file does."""

# ruff: noqa: E501

from __future__ import annotations

import json
import uuid
from typing import Any

import pytest

from app.crm.repository import ConflictError, InvalidReferenceError, InvalidValueError
from app.pricelists.repository import Product
from app.tenancy.repository import MfaRequired
from app.units import SALE_UNITS
from tests.fakes import TENANT_A, auth, make_client
from tests.pricelists_fakes import CATALOG, P_BLUE, P_RED, P_SET, FakePriceLists

VID = "55555555-5555-4555-8555-555555555555"
GOOD = 'sku,name,unit_price,moq,tax_bps,min_qty_1,price_1\nSYN-KJ-RED-01,"SYNTHETIC Kanjivaram silk saree, red",4200,4,500,10,4000\nSYN-KJ-BLUE-01,Blue,4200,4,500,,\nSYN-PT-SET-01,Set,"2,800.50",1,500,,\n'
CANARY = "CANARY-77c1"


class World:
    def __init__(self) -> None:
        self.p = FakePriceLists()
        self.client, _ = make_client(pricelists=self.p)

    def call(
        self, path: str, body: Any, user: str | None, tenant: uuid.UUID = TENANT_A.id, **claims: Any
    ) -> Any:
        headers = auth(user, **claims) if user else {}
        return self.client.post(f"/v1/tenants/{tenant}{path}", json=body, headers=headers)


@pytest.fixture
def w() -> World:
    return World()


def preview(w: World, csv: str = GOOD, user: str = "a_owner", **kw: Any) -> Any:
    return w.call(
        "/price-lists/import/preview", {"csv": csv, "effective_from": "2026-10-06"}, user, **kw
    )


def commit(w: World, csv: str = GOOD, user: str = "a_owner", vid: str = VID, **kw: Any) -> Any:
    return w.call(
        "/price-lists/import", {"id": vid, "csv": csv, "effective_from": "2026-10-06"}, user, **kw
    )


def code(r: Any) -> str:
    return str(r.json()["error"]["code"])


BODIES = [
    ("/price-lists/import/preview", {"csv": GOOD, "effective_from": "2026-10-06"}),
    ("/price-lists/import", {"id": VID, "csv": GOOD, "effective_from": "2026-10-06"}),
]


@pytest.mark.parametrize(("path", "body"), BODIES)
def test_nobody_without_a_token_no_sales_no_viewer_and_no_outsider_reaches_the_data_layer(
    w: World, path: str, body: Any
) -> None:
    assert w.call(path, body, None).status_code == 401
    for user in ("a_sales", "a_viewer"):
        r = w.call(path, body, user)
        assert r.status_code == 403 and code(r) == "forbidden", user
    assert w.call(path, body, "outsider").status_code == 404
    assert w.call(path, body, "b_owner", TENANT_A.id).status_code == 404
    for user in ("a_owner", "a_admin"):
        for claim in ({"aal": "aal1"}, {"aal": None}, {"aal": "AAL2"}):
            r = w.call(path, body, user, **claim)
            assert r.status_code == 403 and code(r) == "mfa_required", (user, claim)
    assert w.p.tokens == [] and w.p.created == []


def test_a_preview_shows_what_the_file_would_become_and_writes_nothing(w: World) -> None:
    r = preview(w, user="a_admin")
    assert r.status_code == 200, r.text
    body = r.json()
    assert (
        body["ok"] is True
        and body["issues"] == []
        and body["row_count"] == 3
        and len(body["canonical_hash"]) == 64
    )
    red = next(i for i in body["items"] if i["sku"] == "SYN-KJ-RED-01")
    assert red == {
        "sku": "SYN-KJ-RED-01", "name": "SYNTHETIC Kanjivaram silk saree, red", "catalog_name": "SYNTHETIC Kanjivaram silk saree, red", "name_matches": True, "sale_unit": "piece",
        "unit_price_paise": 420000, "minimum_order_quantity": 4, "tax_bps": 500, "breaks": [{"min_qty": 10, "unit_price_paise": 400000}],
    }  # fmt: skip
    blue = next(i for i in body["items"] if i["sku"] == "SYN-KJ-BLUE-01")
    assert (
        blue["name_matches"] is False
        and blue["catalog_name"] == "SYNTHETIC Kanjivaram silk saree, blue"
    )
    s = next(i for i in body["items"] if i["sku"] == "SYN-PT-SET-01")
    assert s["unit_price_paise"] == 280050 and s["sale_unit"] == "set"
    assert (
        w.p.created == []
        and set(w.p.tokens)
        and w.p.asked == [["SYN-KJ-BLUE-01", "SYN-KJ-RED-01", "SYN-PT-SET-01"]]
    )


def test_a_preview_names_a_row_a_column_and_a_closed_code_and_never_a_cell(w: World) -> None:
    bad = f"sku,name,unit_price,moq,tax_bps\n=CMD|{CANARY},Zeta Plant,100,1,500\nA-1,{CANARY} name,{CANARY},1,500\n"
    r = preview(w, bad)
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is False and body["items"] == [] and body["canonical_hash"] is None
    assert body["issues"] == [
        {"row": 1, "column": "sku", "code": "INVALID_SKU"},
        {"row": 2, "column": "unit_price", "code": "INVALID_MONEY"},
    ]
    assert CANARY not in r.text and "Zeta" not in r.text and "CMD" not in r.text
    assert w.p.asked == [], "a file the parser refuses never reaches the catalog"


def test_an_unknown_product_a_hidden_character_and_an_empty_list_are_issues_with_their_rows(
    w: World,
) -> None:
    csv = "sku,name,unit_price,moq,tax_bps\nSYN-KJ-RED-01,ok,100,1,500\nNOPE-1,No such product,100,1,500\nSYN-KJ-BLUE-01,Zero​width,100,1,500\nSYN-PT-SET-01,Two\nlines,100,1,500\n".replace(
        "Two\nlines", '"Two\nlines"'
    )
    body = preview(w, csv).json()
    assert body["ok"] is False and body["canonical_hash"] is None
    assert body["issues"] == [
        {"row": 2, "column": "sku", "code": "UNKNOWN_SKU"},
        {"row": 3, "column": "name", "code": "HIDDEN_CHARACTERS"},
        {"row": 4, "column": "name", "code": "HIDDEN_CHARACTERS"},
    ]
    assert [i["sku"] for i in body["items"]] == [
        "NOPE-1",
        "SYN-KJ-BLUE-01",
        "SYN-KJ-RED-01",
        "SYN-PT-SET-01",
    ], "the items are still shown for the person to see"
    empty = preview(w, "sku,name,unit_price,moq,tax_bps\n").json()
    assert empty["issues"] == [{"row": 0, "column": None, "code": "NO_ITEMS"}]


@pytest.mark.parametrize(
    ("words", "unit"),
    [*((u, u) for u in SALE_UNITS), ("Bags", "bag"), ("sq. ft.", "sq_ft"), ("pcs", "piece"), ("Saree", "piece")],
)
def test_a_product_keeps_its_own_unit_in_the_preview_and_in_what_is_saved(
    w: World, monkeypatch: pytest.MonkeyPatch, words: str, unit: str
) -> None:
    """A price per bag must never be told as a price per piece (23 Dec 2026)."""
    monkeypatch.setitem(CATALOG, "CEM-1", Product(uuid.UUID(int=0xA009), "CEM-1", "Cement", words))
    csv = "sku,name,unit_price,moq,tax_bps\nCEM-1,Cement,380,1,1800\n"
    body = preview(w, csv).json()
    assert body["ok"] is True and body["items"][0]["sale_unit"] == unit
    assert commit(w, csv).status_code in (200, 201)
    assert w.p.created[-1]["p_items"][0]["sale_unit"] == unit


@pytest.mark.parametrize("words", ["metre", "mtr", "kg", "pair", "dozen", "per bag or box"])
def test_a_unit_a_price_list_cannot_hold_is_an_issue_and_never_a_piece(
    w: World, monkeypatch: pytest.MonkeyPatch, words: str
) -> None:
    monkeypatch.setitem(CATALOG, "FAB-1", Product(uuid.UUID(int=0xA009), "FAB-1", "Fabric", words))
    body = preview(w, "sku,name,unit_price,moq,tax_bps\nFAB-1,Fabric,120,1,500\n").json()
    assert body["ok"] is False and body["items"][0]["sale_unit"] is None
    assert body["issues"] == [{"row": 1, "column": None, "code": "UNIT_NOT_SUPPORTED"}]


@pytest.mark.parametrize("name", ["హైదరా‌బాద్ శ్రీ‍సిల్క్", "ಮೈಸೂರು‌ ರೇಷ್ಮೆ", "कृष्ण‍ साड़ी"])
def test_indic_names_with_joiners_are_accepted(w: World, name: str) -> None:
    body = preview(w, f'sku,name,unit_price,moq,tax_bps\nSYN-KJ-RED-01,"{name}",100,1,500\n').json()
    assert body["ok"] is True and body["items"][0]["name"] == name


def test_a_file_over_a_thousand_items_is_refused_as_too_many(w: World) -> None:
    csv = "sku,name,unit_price,moq,tax_bps\n" + "".join(f"S{i},n,100,1,500\n" for i in range(1001))
    body = preview(w, csv).json()
    assert (
        body["issues"] == [{"row": 0, "column": None, "code": "TOO_MANY_ITEMS"}]
        and body["items"] == []
    )


def test_the_body_is_strict(w: World) -> None:
    for bad in (
        {"csv": GOOD},
        {"effective_from": "2026-10-06"},
        {"csv": "", "effective_from": "2026-10-06"},
        {"csv": GOOD, "effective_from": "soon"},
        {"csv": GOOD, "effective_from": "2026-10-06", "items": []},
    ):
        assert w.call("/price-lists/import/preview", bad, "a_owner").status_code == 422, bad
    assert (
        w.call(
            "/price-lists/import",
            {"id": "x", "csv": GOOD, "effective_from": "2026-10-06"},
            "a_owner",
        ).status_code
        == 422
    )
    assert (
        w.call(
            "/price-lists/import", {"csv": GOOD, "effective_from": "2026-10-06"}, "a_owner"
        ).status_code
        == 422
    )
    assert (
        w.call(
            "/price-lists/import/preview",
            {"csv": "x" * (2 * 1024 * 1024 + 1), "effective_from": "2026-10-06"},
            "a_owner",
        ).status_code
        == 422
    )


def test_a_commit_parses_again_and_sends_only_validated_items_with_the_callers_token(
    w: World,
) -> None:
    r = commit(w, user="a_admin")
    assert r.status_code == 201, r.text
    assert r.json() == {
        "version_id": VID,
        "version_no": 1,
        "effective_from": "2026-10-06",
        "item_count": 3,
        "content_sha256": "0" * 64,
        "replayed": False,
        "kept_from_items": [],  # 998870: no file row was replaced by an item's own price
    }
    (args,) = w.p.created
    assert (
        args["p_version_id"] == VID
        and args["p_tenant_id"] == str(TENANT_A.id)
        and args["p_effective_from"] == "2026-10-06"
    )
    assert args["p_items"] == [
        {
            "product_id": str(P_BLUE),
            "sale_unit": "piece",
            "unit_price_paise": 420000,
            "minimum_order_quantity": 4,
            "tax_bps": 500,
            "breaks": [],
        },
        {
            "product_id": str(P_RED),
            "sale_unit": "piece",
            "unit_price_paise": 420000,
            "minimum_order_quantity": 4,
            "tax_bps": 500,
            "breaks": [{"min_qty": 10, "unit_price_paise": 400000}],
        },
        {
            "product_id": str(P_SET),
            "sale_unit": "set",
            "unit_price_paise": 280050,
            "minimum_order_quantity": 1,
            "tax_bps": 500,
            "breaks": [],
        },
    ]
    assert len(set(w.p.tokens)) == 1, "one caller's token for every call"


def test_a_retry_replays_with_a_200(w: World) -> None:
    assert commit(w).status_code == 201
    again = commit(w)
    assert again.status_code == 200 and again.json()["replayed"] is True


def test_a_file_with_issues_is_refused_with_them_and_nothing_is_sent(w: World) -> None:
    r = commit(w, f"sku,name,unit_price,moq,tax_bps\nNOPE-1,{CANARY},100,1,500\n")
    assert r.status_code == 422
    assert r.json() == {
        "error": {
            "code": "price_list_invalid",
            "message": "The file has problems. Nothing was saved.",
            "retry_after": None,
            "request_id": "test-request-0001",
        },
        "issues": [{"row": 1, "column": "sku", "code": "UNKNOWN_SKU"}],
    }
    assert CANARY not in r.text and w.p.created == []


@pytest.mark.parametrize(
    ("error", "status", "name"),
    [
        (ConflictError("23505"), 409, "conflict"),
        (InvalidValueError("23514"), 422, "invalid_value"),
        (InvalidReferenceError("23503"), 422, "invalid_reference"),
        (MfaRequired("SM306"), 403, "mfa_required"),
    ],
)
def test_the_databases_refusals_are_fixed_answers_without_its_text(
    w: World, error: Exception, status: int, name: str
) -> None:
    w.p.raise_next = error
    r = commit(w)
    assert r.status_code == status and code(r) == name
    assert CANARY not in r.text


def test_the_price_lists_are_unavailable_without_their_repository() -> None:
    client, _ = make_client()
    for path, body in BODIES:
        r = client.post(f"/v1/tenants/{TENANT_A.id}{path}", json=body, headers=auth("a_owner"))
        assert r.status_code == 503 and r.json()["error"]["code"] == "price_lists_unavailable"


def test_the_path_in_a_log_line_is_words_not_data() -> None:
    from app.logging_safety import redact_path

    assert (
        redact_path(f"/v1/tenants/{TENANT_A.id}/price-lists/import/preview")
        == f"/v1/tenants/{TENANT_A.id}/price-lists/import/preview"
    )
    assert (
        redact_path("/v1/tenants/x/price-lists/import")
        == "/v1/tenants/<redacted>/price-lists/import"
    )
    assert json.dumps(redact_path("/v1/tenants/x/price-lists/SECRET")).count("SECRET") == 0


def test_issues_come_in_row_order_not_in_sku_order(w: World) -> None:
    csv = "sku,name,unit_price,moq,tax_bps\nZZZ-LAST,Unknown at row one,100,1,500\nAAA-FIRST,Unknown at row two,100,1,500\nSYN-KJ-RED-01,Zero\u200bwidth at row three,100,1,500\n"
    issues = preview(w, csv).json()["issues"]
    assert [(i["row"], i["code"]) for i in issues] == [
        (1, "UNKNOWN_SKU"),
        (2, "UNKNOWN_SKU"),
        (3, "HIDDEN_CHARACTERS"),
    ]


# ----------------------------------------------------------------------------- step F2: the commit reads the catalog once
def test_a_commit_reads_the_catalog_once_not_twice(w: World) -> None:
    assert commit(w).status_code == 201
    assert len(w.p.asked) == 1, "the preview's read is the commit's read"
    assert len(w.p.created) == 1


def test_a_product_that_disappears_after_the_read_is_the_databases_refusal_not_a_500(
    w: World,
) -> None:
    w.p.raise_next = InvalidReferenceError(
        "23503"
    )  # the database function refuses a product that is gone by then
    r = commit(w)
    assert r.status_code == 422 and code(r) == "invalid_reference"
    assert CANARY not in r.text


def test_a_product_missing_from_the_catalog_at_commit_time_is_an_unknown_sku_refusal_never_a_keyerror(
    w: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.pricelists import service

    real = service._analyse

    def vanished(*args: Any, **kw: Any) -> Any:
        checked, catalog = real(*args, **kw)
        return checked, {sku: p for sku, p in catalog.items() if sku != "SYN-KJ-BLUE-01"}

    monkeypatch.setattr(service, "_analyse", vanished)
    r = commit(w)
    assert r.status_code == 422 and code(r) == "price_list_invalid"
    assert {(i["code"], i["column"]) for i in r.json()["issues"]} == {("UNKNOWN_SKU", "sku")}
    assert r.json()["issues"][0]["row"] == 2
    assert w.p.created == []


# ----------------------------------------------------------------------------- step F3: the limit is 900,000 BYTES, not characters
TELUGU = "\u0c05"  # one character, three bytes in UTF-8


@pytest.mark.parametrize("path", ["/price-lists/import/preview", "/price-lists/import"])
def test_the_file_limit_counts_bytes_not_characters(w: World, path: str) -> None:
    def post(csv: str) -> Any:
        body: dict[str, Any] = {"csv": csv, "effective_from": "2026-10-06"}
        if path.endswith("import"):
            body["id"] = VID
        return w.call(path, body, "a_owner")

    assert len((TELUGU * 300_000).encode()) == 900_000
    for too_big in (TELUGU * 300_001, "x" * 900_001, "a" + TELUGU * 300_000):
        over = post(too_big)  # the first is under 900,000 CHARACTERS but 900,003 bytes
        assert over.status_code == 422 and code(over) == "validation_error", len(too_big)
    for at_limit in (TELUGU * 300_000, "x" * 900_000, "a" + TELUGU * 299_999 + "bb"):
        ok = post(
            at_limit
        )  # accepted by the model: whatever happens next is the parser's verdict on the file
        assert not (ok.status_code == 422 and code(ok) == "validation_error"), len(
            at_limit.encode()
        )


# ----------------------------------------------------------------------------- step F7: a malformed parser result is a fixed 502
def _fake_parse(result: dict[str, Any]) -> Any:
    return lambda text: result


GOOD_ITEM = {
    "sku": "SYN-KJ-RED-01",
    "name": "x",
    "unit_price": 100,
    "minimum_order_quantity": 1,
    "price_breaks": [],
    "tax_bps": 0,
}


@pytest.mark.parametrize(
    "result",
    [
        {
            "ok": True,
            "items": [{**GOOD_ITEM, "unit_price": "100"}],
            "errors": [],
            "row_count": 1,
            "canonical_hash": "0" * 64,
        },
        {
            "ok": True,
            "items": [{**GOOD_ITEM, "name": None}],
            "errors": [],
            "row_count": 1,
            "canonical_hash": "0" * 64,
        },
        {
            "ok": True,
            "items": [{**GOOD_ITEM, "price_breaks": [{"min_qty": "a", "unit_price": 1}]}],
            "errors": [],
            "row_count": 1,
            "canonical_hash": "0" * 64,
        },
        {
            "ok": True,
            "items": [{**GOOD_ITEM, "price_breaks": [{"min_qty": 2}]}],
            "errors": [],
            "row_count": 1,
            "canonical_hash": "0" * 64,
        },
        {
            "ok": False,
            "items": [],
            "errors": [{"row": 1, "column": "sku", "code": "NOT_A_CODE"}],
            "row_count": 1,
            "canonical_hash": None,
        },
        {
            "ok": False,
            "items": [],
            "errors": [{"row": "one", "column": None, "code": "ROW_WIDTH"}],
            "row_count": 1,
            "canonical_hash": None,
        },
    ],
)
@pytest.mark.parametrize("which", ["preview", "commit"])
def test_a_malformed_parser_result_is_a_fixed_502_and_nothing_is_saved(
    w: World, monkeypatch: pytest.MonkeyPatch, result: dict[str, Any], which: str
) -> None:
    from app.pricelists import csv_port

    monkeypatch.setattr(csv_port, "parse", _fake_parse(result))
    r = preview(w) if which == "preview" else commit(w)
    assert r.status_code == 502 and code(r) == "price_csv_failed"
    assert r.json()["error"]["message"] == "The file could not be checked. Nothing was saved."
    assert (
        set(r.json()["error"]) == {"code", "message", "retry_after", "request_id"}
        and "pydantic" not in r.text.lower()
        and "input_value" not in r.text
    )
    assert w.p.created == []


def test_the_loaded_price_list_is_the_version_in_force_today_with_its_first_rows_and_a_later_one_is_upcoming(w: World) -> None:
    import datetime

    today = datetime.datetime.now(datetime.UTC).date()
    w.p.stored_versions = [  # type: ignore[attr-defined]
        {"id": str(uuid.UUID(int=3)), "version_no": 3, "effective_from": (today + datetime.timedelta(days=9)).isoformat(), "item_count": 3, "created_at": "2026-11-15T10:00:00+00:00"},
        {"id": str(uuid.UUID(int=2)), "version_no": 2, "effective_from": (today - datetime.timedelta(days=2)).isoformat(), "item_count": 7, "created_at": "2026-11-10T10:00:00+00:00"},
        {"id": str(uuid.UUID(int=1)), "version_no": 1, "effective_from": (today - datetime.timedelta(days=40)).isoformat(), "item_count": 5, "created_at": "2026-10-01T10:00:00+00:00"},
    ]
    w.p.stored_rows = [{"sku": f"SYN-{i}", "name": f"Saree {i}", "sale_unit": "piece", "unit_price_paise": 420000 + i, "minimum_order_quantity": 1, "tax_bps": 500} for i in range(8)]  # type: ignore[attr-defined]
    got = w.client.get(f"/v1/tenants/{TENANT_A.id}/price-lists/current", headers=auth("a_sales"))
    assert got.status_code == 200, got.text
    body = got.json()
    assert body["current"]["version_no"] == 2 and body["current"]["item_count"] == 7 and len(body["current"]["sample"]) == 5 and body["current"]["sample"][0]["sku"] == "SYN-0"
    assert body["upcoming"]["version_no"] == 3
    for user, status in (("a_owner", 200), ("a_admin", 200), ("a_sales", 200), ("a_viewer", 403)):
        assert w.client.get(f"/v1/tenants/{TENANT_A.id}/price-lists/current", headers=auth(user)).status_code == status, user
    assert w.client.get(f"/v1/tenants/{TENANT_A.id}/price-lists/current").status_code == 401
    assert w.client.get(f"/v1/tenants/{TENANT_A.id}/price-lists/current", headers=auth("b_owner")).status_code == 404


def test_before_a_first_list_is_loaded_nothing_is_current(w: World) -> None:
    got = w.client.get(f"/v1/tenants/{TENANT_A.id}/price-lists/current", headers=auth("a_owner"))
    assert got.status_code == 200 and got.json() == {"current": None, "upcoming": None, "later": []}
