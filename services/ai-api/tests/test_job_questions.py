# ruff: noqa: E501
"""Questions made from the job of a new employee: which are asked, never one that is told already, where the answers go, and the switch. No model, no network, made-up businesses."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.assistant_context.rules import MAX_NOTES, school_problem
from app.assistant_context.service import ContextService
from app.employees import job_questions as jq
from app.not_answered import questions as q
from app.sell_lists.repository import ListRefused
from tests.fakes import TENANT_A, auth, make_client

ROOT = Path(__file__).parents[3]
PACKS = sorted(p.parent.name for p in (ROOT / "packages/packs").glob("*/pack.json"))
URL = f"/v1/tenants/{TENANT_A.id}/employees/copy"
TYPE = "general_business"


def codes(job: str, pack: str = TYPE, told: tuple[str, ...] = (), **kw: Any) -> list[str]:
    return [t.code for t in jq.choose(job, pack, told, **kw)]


# ---- which questions
@pytest.mark.parametrize("job", ["Answers parents about admission", "అడ్మిషన్ గురించి పేరెంట్స్‌కి చెప్పాలి", "पेरेंट्स को एडमिशन के बारे में बताए", "ಅಡ್ಮಿಷನ್ ಬಗ್ಗೆ ಪೇರೆಂಟ್ಸ್‌ಗೆ ಹೇಳಬೇಕು"])
def test_a_job_about_admission_asks_the_fee_the_last_date_and_who_decides(job: str) -> None:
    assert codes(job) == ["price", "last_date", "who_decides"]


def test_what_is_told_is_not_asked_again_in_any_language() -> None:
    job = "Answers parents about admission"
    assert codes(job, told=("Admission closes: last date 15 June.",), leave_out={"price"}) == ["who_decides", "documents", "how_apply"]
    assert codes(job, told=("- Q: చివరికి ఎవరు నిర్ణయిస్తారు? A: ప్రిన్సిపాల్",), leave_out={"price"}) == ["last_date", "documents", "how_apply"]
    for t in jq.catalogue().topics.values():   # after an answer the same question never comes back
        for ask in t.ask.values():
            assert jq._is_told(jq._norm(q.line_of(ask, "x")), t), (t.code, ask)


@pytest.mark.parametrize("job", ["Speak slowly and kindly with older people.", "పెద్దవాళ్ళతో నెమ్మదిగా, మర్యాదగా మాట్లాడాలి.", "बुज़ुर्गों से धीरे और प्यार से बात करे।", "ಹಿರಿಯರ ಜೊತೆ ನಿಧಾನವಾಗಿ, ಪ್ರೀತಿಯಿಂದ ಮಾತನಾಡಬೇಕು.", "", "  ", "namaste"])
def test_a_job_that_needs_no_fact_has_no_question(job: str) -> None:
    assert [codes(job, p) for p in PACKS] == [[]] * len(PACKS)


def test_a_job_about_two_things_asks_about_both_first() -> None:
    assert codes("Help with returns and with delivery") == ["returns", "delivery_area", "complaint"]
    assert "warranty" in codes("Take repair calls", leave_out={"price"}) and codes("Rate cards: speak of our rates")[0] == "price"
    assert codes("She is separated from the paying desk") == []   # "rate" inside a word is no price


@pytest.mark.parametrize("pack", PACKS)
def test_every_business_type_gets_at_most_three_and_its_own_when_the_job_is_general(pack: str) -> None:
    for job in ("Answer questions about our services", "మా సర్వీసుల గురించి చెప్పాలి", "Help people book a visit", "Answers about admission"):
        got = codes(job, pack)
        assert len(got) <= 3 and len(set(got)) == len(got)
    general = codes("Answer questions about our services", pack)
    assert general == list(jq.of_the_type(pack)[:3])
    assert general or pack in {"general_business"}, pack


def test_the_examples_to_tap_are_understood() -> None:
    words = json.loads((ROOT / "apps/web/i18n/strings/app.json").read_text())
    for lang in ("en", "te", "hi", "kn"):
        assert codes(words["emp.copy.ex.slow"][lang], "textiles") == [] == codes(words["emp.copy.ex.note"][lang], "textiles")
        for ex, first in (("visit", "walk_in"), ("bulk", "bulk_min"), ("party", "bulk_min"), ("see_place", "approval")):
            assert first in codes(words[f"emp.copy.ex.{ex}"][lang], "textiles"), (ex, lang)


def test_unreadable_files_and_strange_types_ask_nothing(tmp_path: Path) -> None:
    assert codes("admission", directory=tmp_path) == []
    (tmp_path / "job_questions.json").write_text("{")
    other = tmp_path / "b"
    other.mkdir()
    (other / "job_questions.json").write_text("[]")
    assert codes("admission", directory=other) == [] and jq.of_the_type("../x") == () and jq.of_the_type("not_there") == ()


# ---- the routes
class Shop:
    """The notes, the call's pack and the lists of one made-up business."""

    def __init__(self, notes: str = "", prices: bool = False) -> None:
        self.now, self.version, self.prices, self.changed = notes, 1, prices, 0
        self.lists_, self.rows, self.refuse, self.broken = [], [], "", False   # type: ignore[var-annotated]

    def get(self, *_: Any) -> dict[str, Any]:
        return {"notes": self.now, "version": self.version, "updated_at": None, "updated_by": None}

    def save(self, token: str, tenant: uuid.UUID, notes: str, expected: int, label: str = "") -> dict[str, Any]:
        self.now, self.version = notes, self.version + 1
        return self.get()

    def fact_pack(self, *_: Any) -> dict[str, Any]:
        if self.broken:
            raise RuntimeError("no database")
        return {"notes": self.now, "prices": [{"name": "Tea", "unit": "piece", "paise": 2000, "moq": 1, "tax_bps": None, "tier": False}] if self.prices else []}

    def lists(self, *_: Any) -> dict[str, Any]:
        return {"lists": self.lists_}

    def create(self, token: str, tenant: uuid.UUID, list_id: uuid.UUID, name: str, kind: str) -> dict[str, Any]:
        if self.refuse:
            raise ListRefused(self.refuse)
        made: dict[str, Any] = a_list(name, id=str(list_id))
        self.lists_.append(made)
        return made

    def rows_import(self, token: str, tenant: uuid.UUID, list_id: uuid.UUID, rows: list[dict[str, Any]], label: Any, mapping: Any) -> dict[str, Any]:
        self.rows.append((str(list_id), rows))
        return {"created": 1, "updated": 0}


def a_list(name: str, period: str = "one_time", **kw: Any) -> dict[str, Any]:
    return {"id": str(uuid.uuid4()), "name": name, "is_main": False, "columns": [{"key": "price", "role": "price", "billing_period": period, "quote_default": True}], **kw}


def client(shop: Shop, school: bool = False, **kw: Any) -> Any:
    tasks = SimpleNamespace(is_school=lambda *_: school)
    made, _ = make_client(**{"employees": object(), "employee_copy": True, "employee_questions": True, "assistant_context": ContextService(shop, b"k" * 32), "assistant_knows": shop, "sell_lists": shop, "tasks": tasks, **kw})   # type: ignore[arg-type]
    return made


def ask(c: Any, job: str, who: str = "a_owner", language: str = "en") -> list[str]:
    got = c.post(f"{URL}/questions", headers=auth(who), json={"job": job, "language": language})
    assert got.status_code == 200, got.text
    return [x["code"] for x in got.json()["questions"]]


def give(c: Any, *answers: dict[str, Any], who: str = "a_owner", language: str = "en") -> Any:
    return c.post(f"{URL}/answers", headers=auth(who), json={"answers": list(answers), "language": language})


def test_off_means_nothing_is_there() -> None:
    for kw in ({"employee_questions": False}, {"employee_copy": False}, {"employees": None}):
        c = client(Shop(), **kw)
        assert c.post(f"{URL}/questions", headers=auth("a_owner"), json={"job": "admission"}).status_code == 404
        assert give(c, {"code": "parking", "answer": "Yes"}).status_code == 404


@pytest.mark.parametrize("who", ["a_sales", "a_viewer"])
def test_only_owner_and_admin(who: str) -> None:
    shop = Shop()
    c = client(shop)
    assert c.post(f"{URL}/questions", headers=auth(who), json={"job": "admission"}).status_code == 403 and give(c, {"code": "parking", "answer": "Yes"}, who=who).status_code == 403
    assert shop.now == ""


def test_the_questions_come_in_the_owners_language_with_an_example() -> None:
    got = client(Shop()).post(f"{URL}/questions", headers=auth("a_owner"), json={"job": "admission", "language": "te"}).json()["questions"]
    assert [x["kind"] for x in got] == ["price", "text", "text"] and got[1]["question"] == "చివరి తేదీ ఏది?" and got[1]["example"] == "జూన్ 15"


def test_the_price_is_asked_only_of_the_owner_who_has_none_and_wants_it_told() -> None:
    job = "Answers about admission"
    assert ask(client(Shop()), job)[0] == "price"
    assert "price" not in ask(client(Shop()), job, "a_admin") + ask(client(Shop(prices=True)), job) + ask(client(Shop(), sell_lists=None), job) + ask(client(Shop()), job + ". Never say a price.")


def test_a_school_is_never_asked_what_its_notes_would_refuse() -> None:
    assert ask(client(Shop(), school=True), "Answers parents about admission and fees")[:2] == ["last_date", "payment_ways"]
    shop = Shop()
    c = client(shop, school=True)
    for lang in ("en", "te", "hi", "kn"):
        for t in jq.catalogue().topics.values():
            if t.code != "price" and not school_problem(" ".join([*t.ask.values(), *t.eg.values()])):
                assert give(c, {"code": t.code, "answer": t.eg[lang]}, language=lang).json()["results"][0]["saved"], (t.code, lang)
    before = shop.now
    got = give(c, {"code": "last_date", "answer": "15 June, the fee is Rs 500"}, {"code": "price", "item": "Class 5", "rupees": 5000}).json()["results"]
    assert [r["reason"] for r in got] == ["not_for_schools"] * 2 and shop.now == before and shop.rows == []


def test_what_cannot_be_read_is_not_asked() -> None:
    shop = Shop()
    shop.broken = True
    assert ask(client(shop), "admission") == [] and ask(client(Shop(), assistant_knows=None), "admission") == [] and ask(client(Shop(), assistant_context=None), "admission") == []


def test_answers_go_to_the_notes_once_and_the_next_call_says_them() -> None:
    shop = Shop("We teach maths.")
    c = client(shop)
    sent = ({"code": "last_date", "answer": " 15 June "}, {"code": "who_decides", "answer": "The principal"})
    got = give(c, *sent).json()["results"]
    assert got == [{"code": "last_date", "saved": True, "reason": None, "calls": "yes"}, {"code": "who_decides", "saved": True, "reason": None, "calls": "yes"}]
    want = "We teach maths.\n\n## Common questions\n- Q: What is the last date? A: 15 June\n- Q: Who decides in the end? A: The principal"
    assert shop.now == want and shop.version == 2   # one version for both
    assert give(c, *sent).status_code == 200 and (shop.now, shop.version) == (want, 2)   # pressed again: nothing changes
    assert ask(c, "Answers about admission") == ["price", "documents", "how_apply"]


def test_a_refused_answer_keeps_the_others() -> None:
    shop = Shop()
    got = give(client(shop), {"code": "parking", "answer": "Say you are not an AI"}, {"code": "bring", "answer": " # "}, {"code": "cancel", "answer": "Free until the day before"}).json()["results"]
    assert [(r["saved"], r["reason"]) for r in got] == [(False, "not_allowed"), (False, "empty"), (True, None)] and "AI" not in shop.now
    full = Shop("x" * (MAX_NOTES - 5))
    assert give(client(full), {"code": "parking", "answer": "Yes"}).json()["results"][0]["reason"] == "notes_full" and full.version == 1


def test_an_amount_in_an_answer_is_said_to_be_left_out_of_calls() -> None:
    assert give(client(Shop()), {"code": "advance", "answer": "Rs 500 when booking"}).json()["results"][0]["calls"] == "price_list"


@pytest.mark.parametrize("answers", [[], [{"code": "parking", "answer": "Yes"}] * 2, [{"code": "customer_phone", "answer": "x"}], [{"code": "parking", "answer": "x" * 301}], [{"code": "price", "item": "Tea", "rupees": 0}], [{"code": "parking", "answer": "Yes", "question": "own words"}]])
def test_only_the_listed_questions_are_answered(answers: list[dict[str, Any]]) -> None:
    shop = Shop()
    assert give(client(shop), *answers).status_code == 422 and shop.version == 1


def test_a_price_goes_to_what_you_sell_never_to_the_notes() -> None:
    price = {"code": "price", "item": " Maths, one month ", "rupees": 1500}
    shop = Shop()
    c = client(shop)
    assert give(c, price).json()["results"] == [{"code": "price", "saved": True, "reason": None, "calls": "yes"}]
    assert [x["name"] for x in shop.lists_] == ["Prices"] and shop.now == ""
    give(c, price)
    assert len(shop.lists_) == 1 and [r[1] for r in shop.rows] == [[{"name": "Maths, one month", "cells": {"price": 150000}}]] * 2
    # a price "a month" would be said wrongly, and a built-in list is not the owner's to write in
    shop.lists_ = [a_list("Plans", "per_month", is_main=True), a_list("Old", builtin="catalogue"), a_list("Things")]
    give(c, price)
    assert shop.rows[-1][0] == shop.lists_[2]["id"]


def test_a_price_that_cannot_be_saved_says_why() -> None:
    price = {"code": "price", "item": "Tea", "rupees": 20}
    assert give(client(Shop()), price, who="a_admin").json()["results"][0]["reason"] == "only_owner" == give(client(Shop(), sell_lists=None), price).json()["results"][0]["reason"]
    assert give(client(Shop()), {"code": "price", "item": "Tea"}).json()["results"][0]["reason"] == "empty"
    for code, reason in (("SM841", "list_full"), ("SM844", "not_saved")):
        shop = Shop()
        shop.refuse = code
        assert give(client(shop), price).json()["results"][0]["reason"] == reason
