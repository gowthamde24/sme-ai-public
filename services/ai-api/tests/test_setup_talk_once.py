"""The guided first setup, "talk once, confirm" (app/assistant_context/setup.py), over HTTP with a scripted model and in-memory save paths: the draft keeps only answers whose words the owner said (amounts written in
them, a range the right way up, all seven days of hours), saves nothing, and its id is bound to the person, the workspace and 30 minutes; a confirm saves ONE field through that field's own path with that path's role rule.
All data is invented."""

# ruff: noqa: E501

from __future__ import annotations

import base64
import time
import uuid
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest

from app.assistant_context import previewtoken
from app.assistant_context import setup as setup_mod
from app.assistant_context.amounts import numbers_said, times_said
from app.assistant_context.service import ContextService
from app.assistant_context.setup import FIELDS, amount_said, setup_list_id, verified, words_ok
from app.sell_lists.repository import ListRefused
from app.tenancy.models import Role
from tests.dr_tasks_fakes import FakeDb, Scripted
from tests.eb_fakes import FakeContextRepository
from tests.fakes import TENANT_A, TENANT_B, USERS, auth, make_client
from tests.test_tt_talk_training import FakePacks
from tests.test_tt_talk_training import FakeRepo as FakeTalkTraining
from tests.visits_fakes import FakeVisits

BASE = f"/v1/tenants/{TENANT_A.id}/ai-assistant/setup"
KEY = b"s" * 32
SOURCE = (
    "Hi, this is Sri Lakshmi Silks in Dharmavaram, 12-4 Gandhi Bazaar Road. We are open 10:00 to 20:00 Monday to Saturday, Sunday holiday. "
    "We sell pattu sarees and cotton sarees. Cotton saree Rs.450. Pattu saree from 3,000 to 12000 rupees. Never promise free delivery. Ravi will call customers back."
)
OPEN = {"state": "open", "open": "10:00", "close": "20:00"}
WEEK = {**{d: OPEN for d in ("mon", "tue", "wed", "thu", "fri", "sat")}, "sun": {"state": "closed"}}


def full_answer(**changes: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "name": {"value": "Sri Lakshmi Silks", "words": "this is Sri Lakshmi Silks"},
        "town": {"value": "Dharmavaram", "words": "in Dharmavaram"},
        "address_line": {"value": "12-4 Gandhi Bazaar Road", "words": "12-4 Gandhi Bazaar Road"},
        "hours": {"value": WEEK, "words": "open 10:00 to 20:00 Monday to Saturday, Sunday holiday"},
        "items": [{"name": "Pattu saree", "words": "pattu sarees"}, {"name": "Cotton saree", "words": "cotton sarees"}],
        "prices": [{"name": "Cotton saree", "rupees": 450, "words": "Cotton saree Rs.450"}],
        "price_ranges": [{"name": "Pattu saree", "from_rupees": 3000, "up_to_rupees": 12000, "words": "Pattu saree from 3,000 to 12000 rupees"}],
        "never_promise": [{"text": "free delivery", "words": "Never promise free delivery"}],
        "call_back_person": {"value": "Ravi", "words": "Ravi will call customers back"},
    }
    return {**base, **changes}


class FakeWorkspace:
    def __init__(self, second_factor_on: bool = False) -> None:
        self.saved: list[dict[str, Any]] = []
        self.second_factor_on = second_factor_on

    def business(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return {"name": "Tenant A", "type": "textiles", "type_name": None, "type_label": None, "city": None, "phone": None, "address_line": None, "area": None, "pincode": None, "languages": ["en"], "logo_path": None, "name_used_in": [], "updated_at": None}

    def save_business(self, token: str, tenant_id: uuid.UUID, patch: dict[str, Any]) -> dict[str, Any]:
        self.saved.append(patch)
        return {**self.business(token, tenant_id), **patch}

    def account_security(self, token: str) -> dict[str, Any]:
        return {"second_factor_on": self.second_factor_on}


class FakeLists:
    """The lists' database door as far as the setup uses it, with the database's rules that matter here: a removed list keeps its id (create with it again is 'invalid'), a name is used once among the lists
    that are not removed, the import merges a known name's cells; `refuse_up_to` is the database before migration 998670."""

    def __init__(self, refuse_up_to: bool = False) -> None:
        self.lists_: dict[str, dict[str, Any]] = {}
        self.removed: set[str] = set()
        self.rows_: dict[str, dict[str, dict[str, Any]]] = {}
        self.calls: list[tuple[str, Any]] = []
        self.refuse_up_to = refuse_up_to
        self.refuse_rows: str | None = None

    def lists(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return {"lists": [x for i, x in self.lists_.items() if i not in self.removed]}

    def get(self, token: str, tenant_id: uuid.UUID, list_id: uuid.UUID) -> dict[str, Any]:
        return self.lists_[str(list_id)]

    def create(self, token: str, tenant_id: uuid.UUID, list_id: uuid.UUID, name: str, kind: str) -> dict[str, Any]:
        self.calls.append(("create", (name, kind)))
        if str(list_id) in self.removed:
            raise ListRefused("22023")
        if str(list_id) not in self.lists_ and any(x["name"].casefold() == name.casefold() for x in self.lists(token, tenant_id)["lists"]):
            raise ListRefused("SM844")
        self.lists_.setdefault(str(list_id), {"id": str(list_id), "name": name, "kind": kind, "columns": [
            {"key": "price", "label": "Price", "type": "rupees", "choices": [], "role": "price", "billing_period": "one_time", "quote_default": True},
            {"key": "availability", "label": "Availability", "type": "choice", "choices": ["In stock", "Few left", "Made to order", "Out of stock"], "role": "availability", "billing_period": None, "quote_default": False},
            {"key": "quantity", "label": "Quantity", "type": "number", "choices": [], "role": "quantity", "billing_period": None, "quote_default": False},
        ]})
        return self.lists_[str(list_id)]

    def columns_put(self, token: str, tenant_id: uuid.UUID, list_id: uuid.UUID, columns: list[dict[str, Any]], confirm: bool) -> dict[str, Any]:
        self.calls.append(("columns", columns))
        if self.refuse_up_to and any(c.get("billing_period") == "up_to" for c in columns):
            raise ListRefused("22023")
        out = [{**c, "key": c.get("key") or c["label"].lower().replace(" ", "_")} for c in columns]
        self.lists_[str(list_id)]["columns"] = out
        return self.lists_[str(list_id)]

    def remove(self, token: str, tenant_id: uuid.UUID, list_id: uuid.UUID) -> dict[str, Any]:
        self.calls.append(("remove", str(list_id)))
        self.removed.add(str(list_id))
        return {"removed": True}

    def rows(self, token: str, tenant_id: uuid.UUID, list_id: uuid.UUID, limit: int, cursor: str | None, q: str | None) -> dict[str, Any]:
        items = sorted(self.rows_.get(str(list_id), {}).values(), key=lambda r: r["name"])
        start = int(cursor or 0)
        page = items[start:start + limit]
        return {"items": page, "next_cursor": str(start + limit) if start + limit < len(items) else None}

    def rows_import(self, token: str, tenant_id: uuid.UUID, list_id: uuid.UUID, rows: list[dict[str, Any]], label: str | None, mapping: dict[str, Any] | None) -> dict[str, Any]:
        self.calls.append(("rows_import", rows))
        if self.refuse_rows:
            raise ListRefused(self.refuse_rows)
        held = self.rows_.setdefault(str(list_id), {})
        for row in rows:
            old = held.get(row["name"].casefold())
            held[row["name"].casefold()] = {"name": old["name"] if old else row["name"], "cells": {**(old["cells"] if old else {}), **row["cells"]}, "active": True}
        return {"created": len(rows), "updated": 0}


def call_items(lists: FakeLists) -> list[dict[str, Any]]:
    """public.phone_fact_pack's items, as its SQL reads them: a row of a list that is not removed, active, with a cell in a column whose role is availability, description or category (nothing else of a row)."""
    out = []
    for list_id, rows in lists.rows_.items():
        if list_id in lists.removed:
            continue
        cols = {c.get("role"): c["key"] for c in lists.lists_[list_id]["columns"] if c.get("role") in ("availability", "description", "category")}
        for row in rows.values():
            cells = row["cells"]
            if row["active"] and any(cells.get(k) is not None for k in cols.values()):
                out.append({"name": row["name"], "category": cells.get(cols.get("category", "")), "availability": cells.get(cols.get("availability", "")), "description": cells.get(cols.get("description", ""))})
    return out


class FakeAccess:
    """BillingService.ensure as the gate uses it: `read_only` holds every change and spend; `waiting` (a plan chosen, WhatsApp not connected) holds only a spend."""

    def __init__(self, state: str) -> None:
        self.state = state
        self.kinds: list[str] = []

    def ensure(self, token: str, tenant_id: uuid.UUID, kind: str) -> None:
        from app.billing.errors import WorkspaceReadOnlyError, WorkspaceWaitingForWhatsAppError

        self.kinds.append(kind)
        if self.state == "read_only":
            raise WorkspaceReadOnlyError(str(tenant_id))
        if self.state == "waiting" and kind == "spend":
            raise WorkspaceWaitingForWhatsAppError(str(tenant_id))


@pytest.fixture(autouse=True)
def _fresh_draft_limit() -> Any:
    setup_mod._drafts.clear()
    yield
    setup_mod._drafts.clear()


class Seeing(Scripted):
    supports_attachments = True


def world(*answers: Any, llm: Any = None, second_factor_on: bool = False, refuse_up_to: bool = False, billing: Any = None) -> SimpleNamespace:
    llm = llm or Scripted(*answers)
    db = FakeDb()
    agents = SimpleNamespace(assistant_db=lambda token, run_id: db, assistant_llm=lambda: llm, llm_for=lambda job: (lambda: llm), unavailable=None)
    w = SimpleNamespace(llm=llm, workspace=FakeWorkspace(second_factor_on), visits=FakeVisits(), lists=FakeLists(refuse_up_to), talk=FakeTalkTraining(), notes=FakeContextRepository())
    w.client, _ = make_client(agents=agents, assistant_context=ContextService(w.notes, KEY), workspace=w.workspace, visits=w.visits, sell_lists=w.lists, talk_training=w.talk, packs=FakePacks(), billing=billing)  # type: ignore[arg-type]
    return w


def draft(w: SimpleNamespace, text: str = SOURCE, user: str = "a_owner", **extra: Any) -> Any:
    return w.client.post(f"{BASE}/draft", json={"kind": "text", "text": text, "language": "en", **extra}, headers=auth(user))


def a_draft_id(user: str = "a_owner", tenant: uuid.UUID = TENANT_A.id, now: float | None = None) -> str:
    return previewtoken.make(KEY, tenant, USERS[user], now=now, purpose=previewtoken.SETUP_DRAFT)[0]


def confirm(w: SimpleNamespace, field: str, value: Any, user: str = "a_owner", draft_id: str | None = None, **headers: Any) -> Any:
    return w.client.post(f"{BASE}/confirm", json={"draft_id": draft_id or a_draft_id(user), "field": field, "value": value}, headers=auth(user, **headers))


def nothing_saved(w: SimpleNamespace) -> bool:
    return not w.workspace.saved and not w.lists.calls and not w.talk.rows and not any(c[0] == "visit_settings_set" for c in getattr(w.visits, "calls", [])) and not w.notes.rows


# ============================================================================ draft
def test_a_description_gives_every_answer_with_the_owners_words_and_saves_nothing() -> None:
    w = world(full_answer())
    r = draft(w)
    assert r.status_code == 200, r.text
    body = r.json()
    got = {a["field"]: a for a in body["answers"]}
    assert [a["field"] for a in body["answers"]] == list(FIELDS) and body["missing"] == []
    assert got["name"] == {"field": "name", "value": "Sri Lakshmi Silks", "words": "this is Sri Lakshmi Silks"}
    assert got["hours"]["value"]["mon"] == {"open": "10:00", "close": "20:00"} and got["hours"]["value"]["sun"] is None and set(got["hours"]["value"]) == {"mon", "tue", "wed", "thu", "fri", "sat", "sun"}
    assert got["items"]["value"] == [{"name": "Pattu saree"}, {"name": "Cotton saree"}] and got["items"]["words"] == "pattu sarees; cotton sarees"
    assert got["prices"]["value"] == [{"name": "Cotton saree", "paise": 45000}]
    assert got["price_ranges"]["value"] == [{"name": "Pattu saree", "from_paise": 300000, "up_to_paise": 1200000}]
    assert got["never_promise"]["value"] == ["free delivery"] and got["call_back_person"]["value"] == "Ravi"
    assert all(len(a["words"]) <= 200 for a in body["answers"])
    assert nothing_saved(w), "a draft saves nothing"
    request = w.llm.requests[0]
    assert request.final_result.name == "setup_answers" and SOURCE in " ".join(b.text for b in request.blocks), "the words go to the model as data"
    assert previewtoken.check(KEY, body["draft_id"], TENANT_A.id, USERS["a_owner"], purpose=previewtoken.SETUP_DRAFT) == "ok"


def test_words_the_owner_did_not_say_an_invented_amount_an_upside_down_range_and_bad_hours_go_to_missing() -> None:
    w = world(full_answer(
        name={"value": "Lakshmi Textiles", "words": "this is Lakshmi Textiles"},                 # not in the input
        town={"value": "Dharmavaram", "words": ""},                                              # no words
        prices=[{"name": "Cotton saree", "rupees": 400, "words": "Cotton saree Rs.450"}, {"name": "Silk", "rupees": 450, "words": "Silk 450"}],   # 400 not written; "Silk 450" not said
        price_ranges=[{"name": "Pattu saree", "from_rupees": 12000, "up_to_rupees": 3000, "words": "Pattu saree from 3,000 to 12000 rupees"}],   # upside down
        hours={"value": {**WEEK, "mon": {"state": "open", "open": "20:00", "close": "10:00"}}, "words": "open 10:00 to 20:00 Monday to Saturday"},   # closes before it opens
    ))
    body = draft(w).json()
    fields = [a["field"] for a in body["answers"]]
    assert set(body["missing"]) == {"name", "town", "prices", "price_ranges", "hours"} and not set(fields) & set(body["missing"])
    assert set(fields) == {"address_line", "items", "never_promise", "call_back_person"}


def test_hours_with_a_day_not_said_are_never_guessed() -> None:
    w = world({"hours": {"value": {**WEEK, "sun": {"state": "not_said"}}, "words": "open 10:00 to 20:00 Monday to Saturday"}})
    r = draft(w)
    assert r.status_code == 422 and r.json()["error"]["code"] == "nothing_found", "hours with a day not said go to missing; with nothing else read, the draft says nothing_found"


def test_the_checks_themselves() -> None:
    from decimal import Decimal

    assert words_ok("COTTON  saree, rs.450", "Cotton saree Rs.450 only") and not words_ok("  ", "x") and words_ok("anything", None) and not words_ok("", None)
    assert amount_said(Decimal(450), "Cotton saree Rs.450") and amount_said(Decimal(150000), "1.5 lakh") and amount_said(Decimal(400), "four hundred rupees") and amount_said(Decimal(450), "౪౫౦ రూపాయలు")
    assert not amount_said(Decimal(400), "Cotton saree Rs.450")
    answers, missing, cut = verified({"items": [{"name": "x" * 121, "words": "a"}], "never_promise": "not a list"}, "a")
    assert answers == [] and missing == list(FIELDS) and cut == 0


def test_a_photo_needs_words_but_its_amounts_must_still_be_written_in_them() -> None:
    llm = Seeing({"prices": [{"name": "Cotton saree", "rupees": 450, "words": "Cotton saree 450"}, {"name": "Silk", "rupees": 999, "words": "Silk"}], "name": {"value": "Sri Lakshmi Silks", "words": ""}})
    w = world(llm=llm)
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    r = w.client.post(f"{BASE}/draft", json={"kind": "file", "filename": "list.png", "content_base64": base64.b64encode(png).decode(), "language": "te"}, headers=auth("a_owner"))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["answers"] == [{"field": "prices", "value": [{"name": "Cotton saree", "paise": 45000}], "words": "Cotton saree 450"}]
    assert llm.requests[0].attachments and "name" in body["missing"]


def test_a_text_file_is_checked_against_its_own_text() -> None:
    w = world({"town": {"value": "Dharmavaram", "words": "Dharmavaram"}, "name": {"value": "Elsewhere", "words": "Elsewhere"}})
    r = w.client.post(f"{BASE}/draft", json={"kind": "file", "filename": "card.txt", "content_base64": base64.b64encode(b"Shop in Dharmavaram").decode(), "language": "en"}, headers=auth("a_admin"))
    assert r.status_code == 200, r.text
    assert [a["field"] for a in r.json()["answers"]] == ["town"]


def test_empty_text_and_an_unknown_language_are_refused_before_the_model() -> None:
    w = world()
    assert draft(w, text="   ").json()["error"]["code"] == "validation_error"
    assert draft(w, language="ta").status_code == 422
    assert w.llm.requests == []


def test_a_sales_member_or_a_viewer_cannot_draft_or_confirm() -> None:
    w = world()
    for user in ("a_sales", "a_viewer"):
        assert draft(w, user=user).status_code == 403
        assert confirm(w, "town", "Dharmavaram", user=user, draft_id=a_draft_id("a_owner")).status_code == 403
    assert w.llm.requests == [] and nothing_saved(w)


# ============================================================================ the draft id
def test_the_draft_id_is_bound_to_this_person_this_workspace_and_thirty_minutes() -> None:
    w = world()
    owners = a_draft_id("a_owner")
    assert confirm(w, "hours", {}, user="a_admin", draft_id=owners).status_code == 404, "another person's draft"
    other = w.client.post(f"/v1/tenants/{TENANT_B.id}/ai-assistant/setup/confirm", json={"draft_id": owners, "field": "town", "value": "X town"}, headers=auth("b_owner"))
    assert other.status_code == 404, "another workspace"
    old = a_draft_id("a_owner", now=time.time() - 31 * 60)
    expired = confirm(w, "town", "Dharmavaram", draft_id=old)
    assert expired.status_code == 410 and expired.json()["error"]["code"] == "draft_expired"
    notes_preview = previewtoken.make(KEY, TENANT_A.id, USERS["a_owner"])[0]
    assert confirm(w, "town", "Dharmavaram", draft_id=notes_preview).status_code == 404, "a notes preview id is not a setup draft id"
    forged = owners[:-2] + ("AA" if not owners.endswith("AA") else "BB")
    assert confirm(w, "town", "Dharmavaram", draft_id=forged).status_code == 404
    assert nothing_saved(w)


# ============================================================================ confirm, per field
def test_name_town_and_address_go_to_the_business_profile_and_only_the_owner_saves_them() -> None:
    w = world()
    for field, value, key in (("name", "Sri Lakshmi Silks", "name"), ("town", "Dharmavaram", "city"), ("address_line", "12-4 Gandhi Bazaar Road", "address_line")):
        r = confirm(w, field, value)
        assert r.status_code == 200, r.text
        assert r.json() == {"field": field, "saved": True, "where": "profile"}
        assert w.workspace.saved[-1] == {key: value}
        r = confirm(w, field, value, user="a_admin")
        assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden_field", field
    assert len(w.workspace.saved) == 3
    assert confirm(w, "town", "X").json()["error"]["code"] == "validation_error", "the profile's own rule: a town of 2 to 80 characters"


def test_hours_go_to_the_visit_settings_and_keep_the_rest_of_them() -> None:
    w = world()
    before = dict(w.visits.settings)
    week = {d: {"open": "09:30", "close": "21:00"} for d in ("mon", "tue", "wed", "thu", "fri", "sat")} | {"sun": None}
    r = confirm(w, "hours", week, user="a_admin")
    assert r.status_code == 200, r.text
    assert r.json()["where"] == "visit_hours"
    assert w.visits.settings["weekly_hours"] == week and w.visits.settings["slot_minutes"] == before["slot_minutes"] and w.visits.settings["max_parallel"] == before["max_parallel"]
    bad = confirm(w, "hours", {**week, "mon": {"open": "21:00", "close": "09:00"}})
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "validation_error"
    assert confirm(w, "hours", {"mon": {"open": "09:00", "close": "18:00"}}).status_code == 422, "all seven days"


def test_items_prices_and_ranges_go_to_the_setup_list() -> None:
    w = world()
    r = confirm(w, "items", [{"name": "Pattu saree"}, {"name": "Cotton saree"}])
    assert r.status_code == 200 and r.json()["where"] == "sell_list", r.text
    assert w.lists.calls[0] == ("create", ("What we sell", "products"))
    added = next(c[1] for c in w.lists.calls if c[0] == "columns")
    assert {"label": "Description", "type": "text", "role": "description"} in added and [c["key"] for c in added if c.get("key")] == ["price", "availability", "quantity"], "the old columns are sent back as they were"
    assert w.lists.calls[-1] == ("rows_import", [{"name": "Pattu saree", "cells": {"description": "We sell this."}}, {"name": "Cotton saree", "cells": {"description": "We sell this."}}])
    assert confirm(w, "prices", [{"name": "Cotton saree", "paise": 45000}]).status_code == 200
    assert w.lists.calls[-1] == ("rows_import", [{"name": "Cotton saree", "cells": {"price": 45000}}])
    assert sum(1 for c in w.lists.calls if c[0] == "create") == 1, "the same list every time"
    assert confirm(w, "price_ranges", [{"name": "Pattu saree", "from_paise": 300000, "up_to_paise": 1200000}]).status_code == 200
    columns = [c[1] for c in w.lists.calls if c[0] == "columns"][-1]
    assert [(c.get("billing_period"), c.get("quote_default")) for c in columns if c.get("role") == "price"] == [("one_time", True), ("from", False), ("up_to", False)]
    assert w.lists.calls[-1] == ("rows_import", [{"name": "Pattu saree", "cells": {"from": 300000, "up_to": 1200000, "price": None}}])
    assert str(setup_list_id(TENANT_A.id)) in w.lists.lists_


def test_a_confirmed_item_reaches_the_calls_fact_pack() -> None:
    """The call's pack (public.phone_fact_pack) reads a list item only through an availability, description or category cell; the setup writes the Description cell, and the pack's text says the item."""
    from app.telephony.fact_pack import build

    w = world()
    assert confirm(w, "items", [{"name": "Pattu saree"}]).status_code == 200
    items = call_items(w.lists)
    assert items == [{"name": "Pattu saree", "category": None, "availability": None, "description": "We sell this."}]
    facts = [f["text"] for f in build({"items": items}).facts if f["kind"] == "item"]
    assert facts == ["Pattu saree. We sell this."]
    # an item whose description the owner already wrote keeps it; a price confirmed later keeps the description
    w.lists.rows_[str(setup_list_id(TENANT_A.id))]["pattu saree"]["cells"]["description"] = "Handwoven, from Dharmavaram"
    assert confirm(w, "items", [{"name": "Pattu saree"}, {"name": "Cotton saree"}]).status_code == 200
    assert confirm(w, "prices", [{"name": "Cotton saree", "paise": 45000}]).status_code == 200
    by_name = {i["name"]: i["description"] for i in call_items(w.lists)}
    assert by_name == {"Pattu saree": "Handwoven, from Dharmavaram", "Cotton saree": "We sell this."}


def test_a_removed_setup_list_or_another_list_with_its_name_never_blocks_a_confirm() -> None:
    w = world()
    w.lists.lists_["other"] = {"id": "other", "name": "What we sell", "kind": "products", "columns": []}   # the owner's own list, not ours
    assert confirm(w, "items", [{"name": "Pattu saree"}]).status_code == 200
    first = setup_list_id(TENANT_A.id)
    assert w.lists.lists_[str(first)]["name"] == "What we sell (setup)" and "pattu saree" not in w.lists.rows_.get("other", {})
    w.lists.removed.add(str(first))   # the owner removes our list
    r = confirm(w, "items", [{"name": "Cotton saree"}])
    assert r.status_code == 200, r.text
    second = setup_list_id(TENANT_A.id, 1)
    assert second != first and "cotton saree" in w.lists.rows_[str(second)] and "cotton saree" not in w.lists.rows_[str(first)]
    assert confirm(w, "items", [{"name": "Silk saree"}]).status_code == 200 and "silk saree" in w.lists.rows_[str(second)], "then that fresh list is ours"


def test_a_range_of_one_amount_is_a_price() -> None:
    w = world(full_answer(prices=[], price_ranges=[{"name": "Blouse", "from_rupees": 500, "up_to_rupees": 500, "words": "Blouse 500"}]))
    got = {a["field"]: a["value"] for a in draft(w, text=SOURCE + " Blouse 500.").json()["answers"]}
    assert got["prices"] == [{"name": "Blouse", "paise": 50000}] and "price_ranges" not in got
    assert confirm(w, "price_ranges", [{"name": "Blouse", "from_paise": 50000, "up_to_paise": 50000}, {"name": "Pattu saree", "from_paise": 300000, "up_to_paise": 1200000}]).status_code == 200
    assert w.lists.calls[-1] == ("rows_import", [{"name": "Blouse", "cells": {"price": 50000, "from": None, "up_to": None}}, {"name": "Pattu saree", "cells": {"from": 300000, "up_to": 1200000, "price": None}}])


def test_an_upside_down_range_at_confirm_and_a_database_without_up_to_are_refused() -> None:
    w = world(refuse_up_to=True)
    flipped = confirm(w, "price_ranges", [{"name": "Pattu saree", "from_paise": 1200000, "up_to_paise": 300000}])
    assert flipped.status_code == 422 and flipped.json()["error"]["code"] == "validation_error"
    refused = confirm(w, "price_ranges", [{"name": "Pattu saree", "from_paise": 300000, "up_to_paise": 1200000}])
    assert refused.status_code == 422 and refused.json()["error"]["code"] == "invalid", "the lists' own refusal, not a fake success"
    assert not any(c[0] == "rows_import" for c in w.lists.calls)


def test_the_list_save_asks_for_the_second_factor_like_the_lists_do() -> None:
    w = world(second_factor_on=True)
    r = confirm(w, "items", [{"name": "Pattu saree"}], aal="aal1")
    assert r.status_code == 403 and r.json()["error"]["code"] == "mfa_required" and not w.lists.calls
    assert confirm(w, "town", "Dharmavaram", aal="aal1").status_code == 200, "the profile asks for no code"
    assert confirm(w, "items", [{"name": "Pattu saree"}], aal="aal2").status_code == 200


def test_never_promise_and_the_call_back_person_go_to_talk_training_for_the_owner_only() -> None:
    w = world()
    r = confirm(w, "never_promise", ["free delivery", "Free Delivery", "same-day stitching"])
    assert r.status_code == 200 and r.json()["where"] == "talk_training", r.text
    saved = w.talk.rows[TENANT_A.id]["doc"]
    assert saved["never_say"][-2:] == ["free delivery", "same-day stitching"] and len(saved["never_say"]) == len({x.casefold() for x in saved["never_say"]})
    assert confirm(w, "call_back_person", "Ravi").status_code == 200
    saved = w.talk.rows[TENANT_A.id]["doc"]
    assert saved["follow_up_with"] == {"value": "name", "name": "Ravi"} and "same-day stitching" in saved["never_say"], "the second save keeps the first"
    assert confirm(w, "call_back_person", "Ravi", user="a_admin").status_code == 403
    assert confirm(w, "never_promise", ["x"]).status_code == 422
    bad = confirm(w, "call_back_person", "R2D2")
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "talk_training_invalid", "the training's own rule for a name"


def test_a_value_of_the_wrong_shape_is_refused_without_echoing_it() -> None:
    w = world()
    r = confirm(w, "prices", [{"name": "Cotton saree", "paise": "lots <script>"}])
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error" and "script" not in r.text and r.json()["error"]["fields"] == ["prices"]
    assert w.client.post(f"{BASE}/confirm", json={"draft_id": a_draft_id(), "field": "phone", "value": "1"}, headers=auth("a_owner")).status_code == 422
    assert nothing_saved(w)


# ============================================================================ review round (22 Dec 2026)
def test_amounts_in_telugu_hindi_and_kannada_and_only_whole_numbers() -> None:
    from decimal import Decimal

    for words in ("500 నుంచి 1 లక్ష వరకు", "ఐదు వందల నుండి లక్ష వరకు", "500 से 1 लाख तक", "पाँच सौ से एक लाख तक", "500 ರಿಂದ 1 ಲಕ್ಷ ವರೆಗೆ", "ಐನೂರು ರಿಂದ ಒಂದು ಲಕ್ಷ", "౫౦౦ నుంచి ౧ లక్ష"):
        assert amount_said(Decimal(500), words) and amount_said(Decimal(100000), words), words
        assert not amount_said(Decimal(1000), words) and not amount_said(Decimal(1), words), words   # strict: an amount not said fails
    assert amount_said(Decimal(150000), "1.5 lakh") and not amount_said(Decimal("1.5"), "1.5 lakh"), "1.5 lakh is not Rs 1.50"
    assert amount_said(Decimal(1500), "Rs 1,500") and not amount_said(Decimal(500), "Rs 1,500"), "500 is not inside 1,500"
    assert numbers_said("ಎರಡು ಸಾವಿರದ ಐನೂರು") == {Decimal(2500)} and numbers_said("రెండు వేల వంద") == {Decimal(2100)} and numbers_said("one lakh fifty thousand") == {Decimal(150000)}
    assert numbers_said("Pattu 2,500-3,000, 5k") == {Decimal(2500), Decimal(3000), Decimal(5000)}


def test_name_and_address_must_be_the_owners_words_and_hours_the_times_said() -> None:
    assert times_said("20:00", "open 10 to 8") and times_said("20:30", "10 to 8:30") and times_said("09:30", "9.30 am") and times_said("10:00", "పది నుంచి")
    assert not times_said("20:30", "open 10 to 8") and not times_said("21:00", "open 10 to 8")
    w = world(full_answer(
        name={"value": "Sri Lakshmi Silk House", "words": "this is Sri Lakshmi Silks"},          # reworded
        address_line={"value": "12-4 Gandhi Bazaar Road, Dharmavaram 515671", "words": "12-4 Gandhi Bazaar Road"},   # more than said
        hours={"value": {**WEEK, "mon": {"state": "open", "open": "10:00", "close": "21:00"}}, "words": "open 10:00 to 20:00 Monday to Saturday, Sunday holiday"},   # 21:00 never said
    ))
    body = draft(w).json()
    assert {"name", "address_line", "hours"} <= set(body["missing"]) and "town" not in body["missing"]


def test_drafts_are_limited_per_workspace_ten_an_hour_and_thirty_a_day() -> None:
    assert all(setup_mod.draft_wait("t", 1000.0 + i) is None for i in range(10))
    wait = setup_mod.draft_wait("t", 1100.0)
    assert wait is not None and 0 < wait <= 3600 and setup_mod.draft_wait("other", 1100.0) is None, "per workspace"
    for hour in range(1, 3):
        assert all(setup_mod.draft_wait("t", 1000.0 + hour * 3600 + i) is None for i in range(10))
    day = setup_mod.draft_wait("t", 1000.0 + 3 * 3600)
    assert day is not None and day > 3600, "30 a day"
    assert setup_mod.draft_wait("t", 1000.0 + 86_400 + 10) is None
    w = world(*[full_answer() for _ in range(10)])
    assert all(draft(w).status_code == 200 for _ in range(10))
    r = draft(w)
    assert r.status_code == 429 and r.json()["error"]["code"] == "rate_limited" and int(r.headers["Retry-After"]) > 0 and len(w.llm.requests) == 10


def test_confirms_are_never_rate_limited() -> None:
    w = world()
    for _ in range(4):
        for field, value in (("name", "Sri Lakshmi Silks"), ("town", "Dharmavaram"), ("address_line", "12-4 Gandhi Bazaar Road"), ("hours", {d: {"open": "10:00", "close": "20:00"} for d in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")}),
                             ("items", [{"name": "Pattu saree"}]), ("prices", [{"name": "Cotton saree", "paise": 45000}]), ("price_ranges", [{"name": "Pattu saree", "from_paise": 300000, "up_to_paise": 1200000}]),
                             ("never_promise", ["free delivery"]), ("call_back_person", "Ravi")):
            assert confirm(w, field, value).status_code == 200, field


def test_a_shop_waiting_for_whatsapp_may_draft_but_a_read_only_workspace_may_not() -> None:
    waiting = FakeAccess("waiting")
    w = world(full_answer(), billing=waiting)
    assert draft(w).status_code == 200 and waiting.kinds == ["change"], "the draft is a change, not a spend: setup is for exactly this shop"
    assert confirm(w, "town", "Dharmavaram").status_code == 200
    locked = world(full_answer(), billing=FakeAccess("read_only"))
    r = draft(locked)
    assert r.status_code == 403 and r.json()["error"]["code"] == "workspace_read_only" and locked.llm.requests == []
    assert confirm(locked, "town", "Dharmavaram").json()["error"]["code"] == "workspace_read_only" and nothing_saved(locked)


def test_never_promise_merges_up_to_twenty_and_refuses_more_saving_nothing() -> None:
    w = world()
    assert confirm(w, "never_promise", [f"phrase number {i}" for i in range(17)]).status_code == 200   # nothing saved before: only these 17, never the business type's defaults
    assert confirm(w, "never_promise", ["guaranteed", "100% sure", "best price"]).status_code == 200
    saved = w.talk.rows[TENANT_A.id]["doc"]["never_say"]
    assert len(saved) == 20 and saved[-3:] == ["guaranteed", "100% sure", "best price"]
    r = confirm(w, "never_promise", ["one more thing"])
    assert r.status_code == 422 and r.json()["error"]["code"] == "too_many_never_promise" and "one more thing" not in r.text
    assert w.talk.rows[TENANT_A.id]["doc"]["never_say"] == saved, "nothing saved"
    assert confirm(w, "never_promise", ["Phrase Number 3"]).status_code == 200, "a phrase already saved is not counted twice"


# ============================================================================ review round 2 (22 Dec 2026)
def test_a_confirmed_training_field_saves_only_that_field_never_the_defaults() -> None:
    w = world()
    assert confirm(w, "call_back_person", "Ravi").status_code == 200
    doc = w.talk.rows[TENANT_A.id]["doc"]
    assert doc["follow_up_with"] == {"value": "name", "name": "Ravi"} and doc["questions"] == [] and doc["never_say"] == [], "the default questions and phrases were never shown: not switched on"
    assert confirm(w, "never_promise", ["free delivery"]).status_code == 200
    doc = w.talk.rows[TENANT_A.id]["doc"]
    assert doc["never_say"] == ["free delivery"] and doc["follow_up_with"]["name"] == "Ravi" and doc["questions"] == []


def test_item_names_town_and_the_call_back_person_must_be_in_the_owners_words() -> None:
    text = "Shirts 450 pants 900. Saree 500 to 1500. Shop in Guntur. Ravi calls back."
    w = world({
        "items": [{"name": "Shirts", "words": "Shirts 450"}, {"name": "Kurtas", "words": "Shirts 450"}],
        "prices": [{"name": "Shirts", "rupees": 900, "words": "Shirts 450 pants 900"}, {"name": "pants", "rupees": 900, "words": "Shirts 450 pants 900"}, {"name": "Saree", "rupees": 500, "words": "Saree 500 to 1500"}],
        "town": {"value": "Vijayawada", "words": "Shop in Guntur"},
        "call_back_person": {"value": "Suresh", "words": "Ravi calls back"},
    })
    body = draft(w, text=text).json()
    got = {a["field"]: a["value"] for a in body["answers"]}
    assert got["items"] == [{"name": "Shirts"}], "Kurtas is not in its words"
    assert got["prices"] == [{"name": "pants", "paise": 90000}], "shirts = 900 is another item's amount"
    assert got["price_ranges"] == [{"name": "Saree", "from_paise": 50000, "up_to_paise": 150000}], "500 to 1500 is a range, never an exact 500"
    assert {"town", "call_back_person"} <= set(body["missing"])


def test_ranges_in_telugu_hindi_and_kannada_are_ranges() -> None:
    from app.assistant_context.amounts import amount_for

    for words in ("చీర 500 నుంచి 1500 వరకు", "साड़ी 500 से 1500 तक", "ಸೀರೆ 500 ರಿಂದ 1500 ವರೆಗೆ"):
        name = words.split()[0]
        assert amount_for(name, words) == ("range", Decimal(500), Decimal(1500)), words
    assert amount_for("pattu", "pants 900 pattu") is None and amount_for("cotton saree", "₹450 cotton saree") == ("exact", Decimal(450), Decimal(450))


def test_spoken_amounts_11_to_99_and_halves() -> None:
    cases = {
        "పన్నెండు వందలు": 1200, "పదిహేను వందలు": 1500, "पंद्रह सौ": 1500, "ढाई सौ": 250, "पच्चीस": 25, "निन्यानवे": 99, "इक्यावन": 51, "अड़तीस": 38, "अडतीस": 38,
        "ఒకటిన్నర లక్ష": 150000, "రెండున్నర వేలు": 2500, "डेढ़ लाख": 150000, "ढाई हज़ार": 2500, "साढ़े तीन सौ": 350, "ಒಂದೂವರೆ ಸಾವಿರ": 1500, "ಎರಡೂವರೆ ಲಕ್ಷ": 250000,
        "ಇಪ್ಪತ್ತೈದು": 25, "ಇಪ್ಪತ್ಮೂರು": 23, "ತೊಂಬತ್ತೊಂಬತ್ತು": 99, "ಹದಿನೈದು ನೂರು": 1500, "ఇరవై ఐదు": 25, "ఇరవైఐదు": 25, "ముప్పై ఐదు వందలు": 3500,
    }
    for words, value in cases.items():
        assert numbers_said(words) == {Decimal(value)}, words


def test_an_unread_word_never_gives_a_smaller_amount() -> None:
    for words in ("सवा सौ", "पौने दो सौ", "ఏదో వందలు", "ಮುಕ್ಕಾಲು ಲಕ್ಷ"):
        assert numbers_said(words) == set(), words
    w = world({"prices": [{"name": "Saree", "rupees": 100, "words": "Saree सवा सौ"}, {"name": "Blouse", "rupees": 200, "words": "Blouse पौने दो सौ"}], "town": {"value": "Guntur", "words": "Guntur"}})
    body = draft(w, text="Saree सवा सौ, Blouse पौने दो सौ, Guntur").json()
    assert "prices" in body["missing"] and [a["field"] for a in body["answers"]] == ["town"]


def test_an_admin_never_sets_an_amount_and_nothing_is_called_first() -> None:
    w = world()
    for field, value in (("prices", [{"name": "Cotton saree", "paise": 45000}]), ("price_ranges", [{"name": "Pattu saree", "from_paise": 300000, "up_to_paise": 1200000}])):
        r = confirm(w, field, value, user="a_admin")
        assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden_field", field
    assert w.lists.calls == [], "no list, no column, no row"
    assert confirm(w, "items", [{"name": "Pattu saree"}], user="a_admin").status_code == 200


def test_a_refused_row_save_takes_back_the_list_and_columns_this_confirm_made() -> None:
    w = world()
    w.lists.refuse_rows = "SM843"
    r = confirm(w, "items", [{"name": "Pattu saree"}])
    assert r.status_code == 409 and r.json()["error"]["code"] == "row_limit"
    first = str(setup_list_id(TENANT_A.id))
    assert ("remove", first) in w.lists.calls and first in w.lists.removed, "the list made by this confirm is removed again"
    w.lists.refuse_rows = None
    assert confirm(w, "items", [{"name": "Pattu saree"}]).status_code == 200   # a fresh list under the next id
    second = str(setup_list_id(TENANT_A.id, 1))
    before = [c["key"] for c in w.lists.lists_[second]["columns"]]
    w.lists.refuse_rows = "SM843"
    assert confirm(w, "price_ranges", [{"name": "Pattu saree", "from_paise": 300000, "up_to_paise": 1200000}]).status_code == 409
    assert [c["key"] for c in w.lists.lists_[second]["columns"]] == before and second not in w.lists.removed, "the columns it added are taken away; the list made earlier stays"


def test_a_later_range_clears_the_old_price_and_a_later_price_clears_the_range() -> None:
    w = world()

    def rows() -> Any:
        return w.lists.rows_[str(setup_list_id(TENANT_A.id))]

    assert confirm(w, "prices", [{"name": "Pattu saree", "paise": 500000}]).status_code == 200
    assert confirm(w, "price_ranges", [{"name": "Pattu saree", "from_paise": 300000, "up_to_paise": 1200000}]).status_code == 200
    assert rows()["pattu saree"]["cells"] == {"price": None, "from": 300000, "up_to": 1200000}
    assert confirm(w, "prices", [{"name": "Pattu saree", "paise": 450000}]).status_code == 200
    assert rows()["pattu saree"]["cells"] == {"price": 450000, "from": None, "up_to": None}


def test_more_than_fifty_items_are_cut_and_the_draft_says_so() -> None:
    names = [f"Item{i:02d}" for i in range(55)]
    w = world({"items": [{"name": n, "words": n} for n in names]})
    body = draft(w, text=" ".join(names)).json()
    items = next(a for a in body["answers"] if a["field"] == "items")
    assert len(items["value"]) == 50 and body["items_cut"] is True
    w2 = world(full_answer())
    assert "items_cut" not in draft(w2).json(), "the key is sent only when items were cut"


def test_a_cut_draft_says_how_many_items_were_named_and_an_uncut_one_does_not() -> None:
    names = [f"Item{i:02d}" for i in range(55)]
    body = draft(world({"items": [{"name": n, "words": n} for n in names]}), text=" ".join(names)).json()
    assert body["items_cut"] is True and body["items_total"] == 55
    sixty = [f"Item{i:02d}" for i in range(60)]   # the model's own cap: 60 is then a lower bound
    body = draft(world({"items": [{"name": n, "words": n} for n in sixty]}), text=" ".join(sixty)).json()
    assert body["items_total"] == 60 and setup_mod.MAX_ITEMS == 50
    fifty = names[:50]
    body = draft(world({"items": [{"name": n, "words": n} for n in fifty]}), text=" ".join(fifty)).json()
    assert "items_cut" not in body and "items_total" not in body, "both keys only when cut"


ADMIN_CANNOT = ["name", "town", "address_line", "price_ranges", "prices", "never_promise", "call_back_person"]   # in FIELDS order


def test_owner_only_lists_the_fields_the_callers_role_cannot_save() -> None:
    w = world(full_answer(), full_answer())
    assert draft(w).json()["owner_only"] == []
    assert draft(w, user="a_admin").json()["owner_only"] == ADMIN_CANNOT
    assert setup_mod.owner_only(None) == list(FIELDS)


def test_owner_only_is_exactly_what_confirm_refuses_an_admin() -> None:
    """One rule (setup.CONFIRM_ROLES) for the draft's owner_only and for /confirm: every field an Admin is told is Owner-only gets 403 forbidden_field, every other field is saved."""
    week = {d: {"open": "09:30", "close": "21:00"} for d in ("mon", "tue", "wed", "thu", "fri", "sat")} | {"sun": None}
    values: dict[str, Any] = {
        "name": "Sri Lakshmi Silks", "town": "Dharmavaram", "address_line": "12-4 Gandhi Bazaar Road", "hours": week, "items": [{"name": "Pattu saree"}],
        "prices": [{"name": "Cotton saree", "paise": 45000}], "price_ranges": [{"name": "Pattu saree", "from_paise": 300000, "up_to_paise": 1200000}],
        "never_promise": ["free delivery"], "call_back_person": "Ravi",
    }
    assert set(values) == set(FIELDS)
    w = world()
    refused = []
    for field in FIELDS:
        r = confirm(w, field, values[field], user="a_admin")
        if r.status_code == 403:
            assert r.json()["error"]["code"] == "forbidden_field", field
            refused.append(field)
        else:
            assert r.status_code == 200, (field, r.text)
    assert refused == ADMIN_CANNOT == setup_mod.owner_only(Role.ADMIN)


# ============================================================================ confirm fixes (23 Dec 2026)
OWNER_FORMS = ("owner", "Owner", "the owner", "shop owner", "The Shop Owner", "me", "Myself", "owner గారు", "ఓనర్", "యజమాని", "మా owner", "मालिक", "owner जी", "मालिक जी", "ಮಾಲೀಕ", "ಮಾಲೀಕರು", "ಓನರ್")
TEAM_FORMS = ("team", "the team", "our team", "Our Team.", "మా team", "టీమ్", "టీమ్\u200c", "మా టీమ్", "हमारी team", "टीम", "हमारी टीम", "ನಮ್ಮ team", "ಟೀಮ್", "ನಮ್ಮ ಟೀಮ್")


def test_the_call_back_person_owner_or_team_in_any_language_is_the_real_choice_not_a_name() -> None:
    w = world()
    for words in OWNER_FORMS:
        r = confirm(w, "call_back_person", words)
        assert r.status_code == 200 and r.json() == {"field": "call_back_person", "saved": True, "where": "talk_training"}, (words, r.text)
        assert w.talk.rows[TENANT_A.id]["doc"]["follow_up_with"] == {"value": "owner", "name": None}, words
    for words in TEAM_FORMS:
        assert confirm(w, "call_back_person", words).status_code == 200, words
        assert w.talk.rows[TENANT_A.id]["doc"]["follow_up_with"] == {"value": "team", "name": None}, words


def test_a_real_name_stays_a_name_even_beside_an_owner_word() -> None:
    from app.talk_training.follow_up import spoken_choice

    w = world()
    for name in ("Ravi", "Ravi garu", "రవి గారు", "Owner Ravi", "Teamlead Suresh", "सुनीता"):
        assert spoken_choice(name) is None, name
        assert confirm(w, "call_back_person", name).status_code == 200, name
        assert w.talk.rows[TENANT_A.id]["doc"]["follow_up_with"] == {"value": "name", "name": name}, name
    bad = confirm(w, "call_back_person", "R2D2")
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "talk_training_invalid", "the name rule still holds"


def test_an_empty_call_back_person_saves_nothing_and_keeps_the_choice_already_saved() -> None:
    w = world()
    for empty in ("", "   ", None, " . "):
        r = confirm(w, "call_back_person", empty)
        assert r.status_code == 200 and r.json() == {"field": "call_back_person", "saved": True, "where": "talk_training", "left_empty": True}, (empty, r.text)
    assert not w.talk.rows, "no training is saved for nothing"
    assert confirm(w, "call_back_person", "Ravi").status_code == 200
    assert confirm(w, "call_back_person", "").json().get("left_empty") is True
    assert w.talk.rows[TENANT_A.id]["doc"]["follow_up_with"] == {"value": "name", "name": "Ravi"}, "follow_up_with is not touched"
    assert confirm(w, "call_back_person", "", user="a_admin").status_code == 403, "still the Owner's field"


OWN = "00000000-0000-4000-8000-0000000000a1"
GONE = "00000000-0000-4000-8000-0000000000a2"
BUILTIN = "00000000-0000-4000-8000-0000000000a3"


def owners_list(w: SimpleNamespace, names: list[str], list_id: str = OWN, list_name: str = "Sarees", removed: bool = False) -> None:
    w.lists.lists_[list_id] = {"id": list_id, "name": list_name, "kind": "products", "columns": []}
    w.lists.rows_[list_id] = {n.casefold(): {"name": n, "cells": {}, "active": True} for n in names}
    if removed:
        w.lists.removed.add(list_id)


def test_items_another_list_already_has_are_left_out_and_counted() -> None:
    w = world()
    owners_list(w, ["Pattu Saree", "Cotton  saree"])
    owners_list(w, ["Old item"], list_id=GONE, list_name="Old", removed=True)
    r = confirm(w, "items", [{"name": "pattu saree"}, {"name": "COTTON SAREE"}, {"name": "Silk dupatta"}, {"name": "Old item"}])
    assert r.status_code == 200 and r.json() == {"field": "items", "saved": True, "where": "sell_list", "items_skipped": 2}, r.text
    mine = w.lists.rows_[str(setup_list_id(TENANT_A.id))]
    assert set(mine) == {"silk dupatta", "old item"}, "only the new names; a removed list holds nothing"
    assert len(w.lists.rows_[OWN]) == 2, "the owner's list is never written"
    # a price for an item of the setup's own list is merged there, not skipped; a price for the owner's item is left out
    r = confirm(w, "prices", [{"name": "Silk dupatta", "paise": 90000}, {"name": "Pattu saree", "paise": 500000}])
    assert r.json() == {"field": "prices", "saved": True, "where": "sell_list", "items_skipped": 1}
    assert mine["silk dupatta"]["cells"]["price"] == 90000 and "pattu saree" not in mine
    assert sum(1 for c in w.lists.calls if c[0] == "create") == 1, "the setup's list is reused, never a second one"


def test_when_every_item_is_already_listed_nothing_is_made() -> None:
    w = world()
    owners_list(w, ["Pattu saree"])
    r = confirm(w, "price_ranges", [{"name": " Pattu   Saree ", "from_paise": 300000, "up_to_paise": 1200000}])
    assert r.status_code == 200 and r.json()["items_skipped"] == 1
    assert w.lists.calls == [], "no list, no column, no row"
    assert str(setup_list_id(TENANT_A.id)) not in w.lists.lists_


def test_a_built_in_list_is_not_read_and_an_owner_list_with_no_match_skips_nothing() -> None:
    w = world()
    owners_list(w, ["Blouse"])
    w.lists.lists_[BUILTIN] = {"id": BUILTIN, "name": "Sarees (catalogue)", "kind": "products", "builtin": "catalogue", "columns": []}
    r = confirm(w, "items", [{"name": "Pattu saree"}])
    assert r.status_code == 200 and "items_skipped" not in r.json(), "the key is sent only when something was left out"
