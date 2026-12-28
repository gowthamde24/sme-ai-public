# ruff: noqa: E501
"""The shop's own categories (28 Dec 2026, docs/contracts/categories.md): the routes, the proposals, a sheet's words, the filters and what the assistant may know. The database's rules are proved in pgTAP 515."""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from app.autoreply.list_facts import facts_from
from app.categories.repository import CategoryRefused
from app.categories.words import proposals, spelling
from app.jobs.sell_read import drafts_from_table
from app.sell_lists import importer
from app.telephony import fact_pack
from tests.catalogue_fakes import FakeCatalogue, item_row
from tests.fakes import TENANT_A, auth, make_client

URL = f"/v1/tenants/{TENANT_A.id}/categories"
K1, I1 = str(uuid.uuid4()), str(uuid.uuid4())
ONE = {"id": K1, "name": "Kanchipuram pattu", "order": 1, "products": 2, "entries": 0, "list_items": 1}


class FakeCategories:
    def __init__(self) -> None:
        self.calls: list[tuple[Any, ...]] = []
        self.refuse: str | None = None
        self.refused_rows: list[dict[str, Any]] = []

    def _did(self, *what: Any) -> None:
        self.calls.append(what)
        if self.refuse:
            raise CategoryRefused(self.refuse)

    def all(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self._did("all")
        return {"items": [ONE], "without_category": {"products": 3, "entries": 0}, "limit": 60}

    def create(self, token: str, tenant_id: uuid.UUID, category_id: uuid.UUID, name: str) -> dict[str, Any]:
        created = ("create", str(category_id), name) not in self.calls
        self._did("create", str(category_id), name)
        return {"item": ONE, "created": created}

    def rename(self, token: str, tenant_id: uuid.UUID, category_id: uuid.UUID, name: str) -> dict[str, Any]:
        self._did("rename", str(category_id), name)
        return {**ONE, "name": name}

    def order(self, token: str, tenant_id: uuid.UUID, ids: list[uuid.UUID]) -> dict[str, Any]:
        self._did("order", [str(i) for i in ids])
        return {"items": [ONE]}

    def remove(self, token: str, tenant_id: uuid.UUID, category_id: uuid.UUID) -> dict[str, Any]:
        self._did("remove", str(category_id))
        return {"removed": True, "products": 2, "entries": 0}

    def assign(self, token: str, tenant_id: uuid.UUID, category_id: Any, name: Any, items: Any) -> dict[str, Any]:
        self._did("assign", category_id and str(category_id), name, items)
        return {"refused": self.refused_rows} if self.refused_rows else {"category": {"id": K1, "name": "Kanchipuram pattu"}, "changed": 1, "unchanged": 0, "created": False}

    def material(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self._did("material")
        return {"yours": [{"id": K1, "name": "Kanchipuram pattu"}], "lists": [], "starters": [], "items": [], "possible_same": []}


@pytest.fixture
def w() -> tuple[Any, FakeCategories]:
    repo = FakeCategories()
    return make_client(categories=repo)[0], repo


ITEMS = [{"kind": "product", "id": I1}]
WRITES: list[tuple[str, str, Any]] = [
    ("post", "", {"id": K1, "name": "Kanchipuram pattu"}), ("put", f"/{K1}", {"name": "New"}), ("put", "/order", {"ids": [K1]}), ("post", f"/{K1}/remove", {}), ("post", "/assign", {"to": None, "items": ITEMS}), ("get", "/proposals", None),
]


def _call(client: Any, method: str, path: str, body: Any, user: str) -> Any:
    return client.request(method.upper(), URL + path, headers=auth(user), **({} if body is None else {"json": body}))


def test_every_member_reads_and_only_owner_and_admin_write(w: tuple[Any, FakeCategories]) -> None:
    client, repo = w
    for user in ("a_owner", "a_admin", "a_sales", "a_viewer"):
        assert client.get(URL, headers=auth(user)).json()["items"] == [ONE]
    assert client.get(URL, headers=auth("b_owner")).status_code == 404
    before = len(repo.calls)
    for method, path, body in WRITES:
        for user, status in (("a_sales", 403), ("a_viewer", 403), ("b_owner", 404)):
            assert _call(client, method, path, body, user).status_code == status, (path, user)
    assert len(repo.calls) == before, "a refused person never reaches the database"
    for method, path, body in WRITES:
        assert _call(client, method, path, body, "a_admin").status_code in (200, 201), path


def test_create_is_201_and_a_retry_200(w: tuple[Any, FakeCategories]) -> None:
    client, _ = w
    body = {"id": K1, "name": "  Kanchipuram pattu "}
    assert [client.post(URL, json=body, headers=auth("a_owner")).status_code for _ in range(2)] == [201, 200]


def test_assign_by_id_by_name_and_out_of_a_category(w: tuple[Any, FakeCategories]) -> None:
    client, repo = w
    for to, sent in (({"id": K1}, (K1, None)), ({"name": " Uppada "}, (None, "Uppada")), (None, (None, None))):
        assert client.post(f"{URL}/assign", json={"to": to, "items": ITEMS}, headers=auth("a_owner")).status_code == 200
        assert repo.calls[-1] == ("assign", *sent, ITEMS)
    calls = len(repo.calls)
    for bad in ({"items": ITEMS}, {"to": {}, "items": ITEMS}, {"to": {"id": K1, "name": "x"}, "items": ITEMS}, {"to": None, "items": []}, {"to": None, "items": [{"kind": "row", "id": I1}]}, {"to": None, "items": ITEMS * 201}, {"to": {"name": "a" * 61}, "items": ITEMS}):
        assert client.post(f"{URL}/assign", json=bad, headers=auth("a_owner")).status_code == 422, bad
    assert len(repo.calls) == calls, "a forgotten `to` never empties a category"


def test_one_wrong_item_refuses_all_and_is_named(w: tuple[Any, FakeCategories]) -> None:
    client, repo = w
    repo.refused_rows = [{"kind": "product", "id": I1, "reason": "not_found"}]
    r = client.post(f"{URL}/assign", json={"to": {"id": K1}, "items": ITEMS}, headers=auth("a_owner"))
    assert r.status_code == 422 and r.json()["error"]["code"] == "items_not_set" and r.json()["error"]["rows"] == repo.refused_rows


@pytest.mark.parametrize(("code", "status", "word"), [("SM965", 409, "name_taken"), ("SM966", 409, "category_limit"), ("SM967", 409, "order_changed"), ("SM968", 422, "name_too_long")])
def test_the_database_refusals_are_plain_words(w: tuple[Any, FakeCategories], code: str, status: int, word: str) -> None:
    client, repo = w
    repo.refuse = code
    r = client.put(f"{URL}/{K1}", json={"name": "X"}, headers=auth("a_owner"))
    assert (r.status_code, r.json()["error"]["code"]) == (status, word)


def _item(name: str, fabric: str | None = None, kind: str = "product") -> dict[str, Any]:
    return {"kind": kind, "id": str(uuid.uuid4()), "name": name, "fabric": fabric}


def test_proposals_use_the_longest_word_in_the_name_and_a_fabric_only_when_none_fits() -> None:
    got = proposals({
        "yours": [{"id": K1, "name": "Pattu"}, {"id": "k2", "name": "Never used"}], "lists": ["Kanchipuram Pattu", "Other", "pattu"], "starters": ["Silk", "Cotton"],
        "items": [_item("Bridal red kanchipuram pattu"), _item("Kanchipurampattu, green"), _item("Pattu half saree"), _item("Silkworm print"), _item("Temple border", "dharmavaram_silk"), _item("Plain", "other"), _item("Cotton falls", kind="entry")],
    })
    words = {w["name"]: (w["from"], w["category_id"], [p["name"] for p in w["products"]]) for w in got["words"]}
    assert words == {
        "Pattu": ("yours", K1, ["Pattu half saree"]), "Kanchipuram Pattu": ("lists", None, ["Bridal red kanchipuram pattu", "Kanchipurampattu, green"]), "Cotton": ("starter", None, ["Cotton falls"]),
        "Dharmavaram silk": ("fabric", None, ["Temple border"]), "Silk": ("starter", None, []),
    }
    assert got["words"][-1]["name"] == "Silk", "words that fit nothing come last"


def test_proposals_work_for_any_business_and_any_script() -> None:
    got = proposals({"yours": [], "lists": ["Root canal", "కాంచీపురం పట్టు", "Class 10"], "starters": [], "items": [_item("Root canal, front tooth", kind="entry"), _item("కాంచీపురం పట్టు ఎరుపు"), _item("Class 10 maths"), _item("Class 100")]})
    assert [[p["name"] for p in w["products"]] for w in got["words"]] == [["Root canal, front tooth"], ["కాంచీపురం పట్టు ఎరుపు"], ["Class 10 maths"]]
    assert spelling("ROOT  canal", ["Cotton"], ["Root canal"]) == "Root canal" and spelling("x", ["Cotton"]) is None


CAT = {"id": "l", "columns": [{"key": "cat", "label": "Category", "type": "choice", "role": "category", "choices": ["Cotton"]}]}


def test_a_sheets_new_word_joins_the_lists_category_column() -> None:
    table = [["Item", "Type"], ["A", "COTTON"], ["B", "kanchipuram  pattu"], ["C", "Kanchipuram Pattu"], ["D", "Uppada"], ["E", ""], ["F", "x" * 41]]
    got = importer.propose(CAT, table, shop_words=["Kanchipuram pattu"])
    assert [r["cells"].get("cat") for r in got.rows] == ["Cotton", "Kanchipuram pattu", "Kanchipuram pattu", "Uppada", None, None]
    assert got.notes == [{"code": "category_added", "row": 2, "column": "cat"}, {"code": "category_added", "row": 4, "column": "cat"}, {"code": "cell_unreadable", "row": 6, "column": "cat"}]


def test_a_list_never_gets_more_than_twenty_words() -> None:
    got = importer.propose(CAT, [["Item", "Category"], *[[f"i{n}", f"w{n}"] for n in range(25)]])
    assert sum(n["code"] == "category_added" for n in got.notes) == 19 and sum(n["code"] == "cell_unreadable" for n in got.notes) == 6


def test_a_draft_carries_the_sheets_category_only_under_a_heading_that_is_the_word() -> None:
    got = drafts_from_table("services", [["Service", "Category", "Price"], ["Root canal", " Dental  care ", "3000"], ["Cleaning", "", "500"]])
    assert [d.get("category") for d in got.drafts] == ["Dental care", None]
    assert all("category" not in d for d in drafts_from_table("properties", [["Property", "Room type", "Price"], ["Lake view", "Double", "3000"]]).drafts)


def test_items_carry_their_category_and_are_filtered_by_it() -> None:
    catalogue = FakeCatalogue()
    catalogue.items[I1] = item_row(I1, category={"id": K1, "name": "Kanchipuram pattu"})
    client, _ = make_client(catalogue=catalogue)
    url = f"/v1/tenants/{TENANT_A.id}/catalogue/items"
    assert client.get(url, headers=auth("a_viewer")).json()["items"][0]["category"] == {"id": K1, "name": "Kanchipuram pattu"}
    assert not {"p_category", "p_no_category"} & set(catalogue.last("catalogue_search")), "an older database is never sent the new words"
    client.get(url, params={"category": K1}, headers=auth("a_viewer"))
    assert catalogue.last("catalogue_search")["p_category"] == K1
    client.get(url, params={"category": "none"}, headers=auth("a_viewer"))
    assert catalogue.last("catalogue_search")["p_no_category"] is True
    assert client.get(url, params={"category": "silk"}, headers=auth("a_viewer")).status_code == 422


RAW: dict[str, Any] = {
    "catalogue": [{"name": "Bridal red", "fabric": "kanchi_pattu", "colours": ["red"], "stock": "in_stock", "category": "Kanchipuram pattu"}, {"name": "Plain", "fabric": "other", "stock": "in_stock"}],
    "categories": [{"name": "Kanchipuram pattu", "names": ["Bridal red", "Temple border"]}, {"name": "Uppada", "names": []}],
}


def test_a_call_and_whatsapp_hear_the_categories_and_never_a_number() -> None:
    pack = fact_pack.build(RAW)
    said = [f["text"] for f in pack.facts if f["kind"] in ("category", "catalogue")]
    assert said == ["Kinds of things the business has: Kanchipuram pattu; Uppada.", "Bridal red (Kanchipuram pattu): kanchi pattu, colours red, in stock. (no price given)", "Plain: in stock. (no price given)", "Kanchipuram pattu: Temple border"]
    assert [f["text"] for f in facts_from(RAW) if f["kind"] in ("category", "catalogue")] == said


def test_a_shop_without_categories_has_the_pack_it_had() -> None:
    old = {"catalogue": [{k: v for k, v in row.items() if k != "category"} for row in RAW["catalogue"]]}
    assert fact_pack.build(old) == fact_pack.build({**old, "categories": []})
    assert not [f for f in fact_pack.build(old).facts if f["kind"] == "category"]


def test_many_categories_stay_inside_their_room_and_none_carries_an_amount() -> None:
    raw = {"categories": [{"name": f"Long category word number {chr(65 + n % 26)}{chr(65 + n // 26)}", "names": ["A thing with a name"] * 6} for n in range(59)] + [{"name": "Rs 500 sarees", "names": []}]}
    lines = [f["text"] for f in fact_pack.build(raw).facts if f["kind"] == "category"]
    assert lines[0].endswith("; and others.") and sum(fact_pack.tokens(t) for t in lines) <= 2 * fact_pack.BUDGET["categories"]
    assert not any(ch.isdigit() for t in lines for ch in t)
    priced = " ".join(f["text"] for f in fact_pack.build({"categories": [{"name": "Rs 500 sarees", "names": ["Red Rs 900"]}]}).facts if f["kind"] == "category")
    assert "sarees" in priced and not any(ch.isdigit() for ch in priced)
