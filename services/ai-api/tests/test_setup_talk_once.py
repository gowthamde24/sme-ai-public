"""The guided first setup, "talk once, confirm" (app/assistant_context/setup.py), over HTTP with a scripted model and in-memory save paths: the draft keeps only answers whose words the owner said (amounts written in
them, a range the right way up, all seven days of hours), saves nothing, and its id is bound to the person, the workspace and 30 minutes; a confirm saves ONE field through that field's own path with that path's role rule.
All data is invented."""

# ruff: noqa: E501

from __future__ import annotations

import base64
import time
import uuid
from types import SimpleNamespace
from typing import Any

from app.assistant_context import previewtoken
from app.assistant_context.service import ContextService
from app.assistant_context.setup import FIELDS, amount_said, setup_list_id, verified, words_ok
from app.sell_lists.repository import ListRefused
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
    """The lists' database door as far as the setup uses it; `refuse_up_to` is the database before migration 998670."""

    def __init__(self, refuse_up_to: bool = False) -> None:
        self.lists_: dict[str, dict[str, Any]] = {}
        self.calls: list[tuple[str, Any]] = []
        self.refuse_up_to = refuse_up_to

    def lists(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return {"lists": list(self.lists_.values())}

    def get(self, token: str, tenant_id: uuid.UUID, list_id: uuid.UUID) -> dict[str, Any]:
        return self.lists_[str(list_id)]

    def create(self, token: str, tenant_id: uuid.UUID, list_id: uuid.UUID, name: str, kind: str) -> dict[str, Any]:
        self.calls.append(("create", (name, kind)))
        self.lists_.setdefault(str(list_id), {"id": str(list_id), "name": name, "kind": kind, "columns": [
            {"key": "price", "label": "Price", "type": "rupees", "choices": [], "role": "price", "billing_period": "one_time", "quote_default": True},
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

    def rows_import(self, token: str, tenant_id: uuid.UUID, list_id: uuid.UUID, rows: list[dict[str, Any]], label: str | None, mapping: dict[str, Any] | None) -> dict[str, Any]:
        self.calls.append(("rows_import", rows))
        return {"created": len(rows), "updated": 0}


class Seeing(Scripted):
    supports_attachments = True


def world(*answers: Any, llm: Any = None, second_factor_on: bool = False, refuse_up_to: bool = False) -> SimpleNamespace:
    llm = llm or Scripted(*answers)
    db = FakeDb()
    agents = SimpleNamespace(assistant_db=lambda token, run_id: db, assistant_llm=lambda: llm, llm_for=lambda job: (lambda: llm), unavailable=None)
    w = SimpleNamespace(llm=llm, workspace=FakeWorkspace(second_factor_on), visits=FakeVisits(), lists=FakeLists(refuse_up_to), talk=FakeTalkTraining(), notes=FakeContextRepository())
    w.client, _ = make_client(agents=agents, assistant_context=ContextService(w.notes, KEY), workspace=w.workspace, visits=w.visits, sell_lists=w.lists, talk_training=w.talk, packs=FakePacks())  # type: ignore[arg-type]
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
    answers, missing = verified({"items": [{"name": "x" * 121, "words": "a"}], "never_promise": "not a list"}, "a")
    assert answers == [] and missing == list(FIELDS)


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
    assert w.lists.calls[0] == ("create", ("What we sell", "products")) and w.lists.calls[-1] == ("rows_import", [{"name": "Pattu saree", "cells": {}}, {"name": "Cotton saree", "cells": {}}])
    assert confirm(w, "prices", [{"name": "Cotton saree", "paise": 45000}]).status_code == 200
    assert w.lists.calls[-1] == ("rows_import", [{"name": "Cotton saree", "cells": {"price": 45000}}])
    assert sum(1 for c in w.lists.calls if c[0] == "create") == 1, "the same list every time"
    assert confirm(w, "price_ranges", [{"name": "Pattu saree", "from_paise": 300000, "up_to_paise": 1200000}], user="a_admin").status_code == 200
    columns = next(c[1] for c in w.lists.calls if c[0] == "columns")
    assert [(c.get("billing_period"), c.get("quote_default")) for c in columns if c.get("role") == "price"] == [("one_time", True), ("from", False), ("up_to", False)]
    assert w.lists.calls[-1] == ("rows_import", [{"name": "Pattu saree", "cells": {"from": 300000, "up_to": 1200000}}])
    assert str(setup_list_id(TENANT_A.id)) in w.lists.lists_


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
