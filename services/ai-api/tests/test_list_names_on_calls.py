"""The names in the owner's own lists reach a call (24 Dec 2026): a shop with 19 items in "Sarees", 18 of them only a name, had an assistant that never heard of those 18. Their names are said, never a price, a quantity or a stock."""

# ruff: noqa: E501
from __future__ import annotations

import uuid
from typing import Any

import pytest

from app.assistant_context.service import ContextService
from app.autoreply.list_facts import facts_from
from app.telephony import fact_pack as fp
from app.telephony import persona
from tests.test_fact_pack_room import NAMES, NOTES, SHOP, of
from tests.test_notes_call_fit import _Repo


def lists(*names: str, title: str = "Sarees", total: int | None = None) -> dict[str, Any]:
    return {"list": title, "total": len(names) if total is None else total, "names": list(names)}


def test_items_with_only_a_name_are_said_in_one_line_with_the_rule_first() -> None:
    pack = fp.build({"list_names": [lists("Kanchi pattu", "Gadwal", "Uppada")]})
    assert of(pack, "names") == [fp.NAMES_NOTE, "Sarees: Kanchi pattu; Gadwal; Uppada"]
    assert "NOT known" in fp.NAMES_NOTE and 'never a price, a count or "in stock"' in fp.NAMES_NOTE and fp.tokens(fp.NAMES_NOTE) <= 70
    assert pack.list_items == 3 and pack.allowed_paise == frozenset()


def test_a_name_another_line_says_is_not_said_again_and_still_counts() -> None:
    raw = {"prices": [{"name": "Priced", "paise": 50000, "label": "Price", "period": "one_time"}], "price_ranges": [{"name": "Ranged (Silk)", "from_paise": 100, "up_to_paise": 200}],
           "items": [{"name": "Described", "category": "Cotton"}, {"name": "Told", "description": "hand woven"}], "catalogue": [{"name": "Shown", "stock": "out_of_stock"}],
           "list_names": [lists("Priced", "Ranged (Silk)", "Described (Cotton)", "Told", "shown", "Bare")]}
    pack = fp.build(raw)
    assert of(pack, "names")[1:] == ["Sarees: Bare"] and pack.list_items == 6


def test_an_item_whose_own_line_was_cut_is_still_named() -> None:
    many = [{"name": f"Priced item number {i}", "paise": 50000 + i, "label": "Price", "period": "one_time"} for i in range(40)]
    pack = fp.build({"prices": many, "list_names": [lists(*(m["name"] for m in many))]})
    said = len(of(pack, "price"))
    assert said < 40 and of(pack, "names")[1].startswith(f"Sarees: {many[said]['name']}; ")
    assert len(pack.allowed_paise) == said, "a price that was cut is still not allowed"


def test_over_the_room_the_rest_is_counted_and_a_long_list_does_not_push_out_a_short_one() -> None:
    pack = fp.build({"list_names": [lists(*(f"Saree design {i}" for i in range(300)), total=700), lists("Lining", "Falls", title="Blouses")]})
    note, sarees, blouses = of(pack, "names")
    named = sarees.count("Saree design")
    assert 5 < named < 60 and sarees.endswith(f"; and {700 - named} more not named here") and blouses == "Blouses: Lining; Falls"
    assert sum(map(fp.tokens, (note, sarees, blouses))) <= fp.BUDGET["names"] and pack.list_items == named + 2
    assert "Not named here is not \"we don't have it\"" in note


def test_telugu_names_fit_the_same_room() -> None:
    pack = fp.build({"list_names": [lists(*NAMES)]})
    lines = of(pack, "names")
    named = lines[1].count(";") + 1 - lines[1].count("; and ")
    assert lines[1].startswith(f"Sarees: {NAMES[0]}; {NAMES[1]}; ") and sum(map(fp.tokens, lines)) <= fp.BUDGET["names"]
    assert named == len(NAMES) or lines[1].endswith(f"; and {len(NAMES) - named} more not named here")


EN_LINE = "We sell silk and cotton sarees for weddings and for every day, please come and see them in the shop."
EN_RULES = ["## Never say or promise", "Never promise a discount or a delivery date on the phone.", "## When to hand over to me", "Wedding orders and complaints come to me.", "## Visit", "Free parking behind the shop.", "The lift is on the left side."]
PLAIN = [f"{i}. {EN_LINE}" for i in range(12)] + ["Never promise a discount on the phone.", "Give wedding orders to me.", "Free parking behind the shop."] + [f"{i}. {EN_LINE}" for i in range(12, 28)]
NOTES_3000 = {
    "English with headings": "\n".join(["## What we sell", *(f"{i}. {EN_LINE}" for i in range(24)), *EN_RULES]),
    "English without headings": "\n".join(PLAIN),
    "mostly Telugu": "\n".join([NOTES, "## షాప్ కి రావడం", *(f"{i}. పార్కింగ్ షాప్ వెనక ఉంది అండీ, లిఫ్ట్ ఎడమ వైపు ఉంటుంది." for i in range(20))]),
    "very long rules": "\n".join(["## Never say or promise", *(f"{i}. Never say that {EN_LINE.lower()}" for i in range(26)), "## Visit", "Free parking behind the shop."]),
}
FAQS_12 = [{"q": f"Question {i}: can I change a saree?", "a": "With the bill, within a week, only when it was not worn."} for i in range(12)]
SHOPS: dict[str, dict[str, Any]] = {
    "only notes": {"hours": SHOP["hours"], "place": SHOP["place"], "price_ranges": [{"name": "Sarees, all collections", "from_paise": 50000, "up_to_paise": 10000000}]},
    "with 12 answers": {"hours": SHOP["hours"], "place": SHOP["place"], "price_ranges": [{"name": "Sarees, all collections", "from_paise": 50000, "up_to_paise": 10000000}], "faqs": FAQS_12},
    "everything full": {**SHOP, "faqs": FAQS_12},
}


@pytest.mark.parametrize("names", [19, 50, 300])
@pytest.mark.parametrize("shop", list(SHOPS))
@pytest.mark.parametrize("notes", list(NOTES_3000))
def test_no_line_of_today_is_lost_to_a_name(notes: str, shop: str, names: int) -> None:
    """The firm rule: whatever a call gets without the names, it gets with them, word for word; the names give way."""
    assert 2500 <= len(NOTES_3000[notes]) <= 4500
    raw = {**SHOPS[shop], "notes": NOTES_3000[notes]}
    before, after = fp.build(raw), fp.build({**raw, "list_names": [lists(*(f"{n} {i}" for i in range(names // 18 + 1) for n in NAMES), total=names)]})
    assert [f for f in after.facts if f["kind"] != "names"] == list(before.facts), "nothing lost, nothing changed, the same order"
    assert after.allowed_paise == before.allowed_paise
    assert before.tokens + 60 <= after.tokens <= fp.MAX_TOKENS_WITH_NAMES
    assert "more not named here" in of(after, "names")[1] or names == 19


def test_ten_long_lists_stay_inside_the_pack_and_no_room_at_all_is_no_line() -> None:
    raw = {**SHOP, "notes": NOTES, "list_names": [lists(*(f"{n} {i}" for n in NAMES), title=f"{NAMES[i]} జాబితా") for i in range(10)]}
    pack = fp.build(raw)
    assert pack.tokens <= fp.MAX_TOKENS_WITH_NAMES and of(pack, "names")[0] == fp.NAMES_NOTE
    assert fp._name_lines(fp._list_names(raw), set(), {}, 20) == ([], 0)


def test_a_shop_without_names_in_lists_keeps_the_old_limit() -> None:
    assert fp.build({**SHOP, "notes": NOTES}).tokens <= fp.MAX_TOKENS == 1500


def test_the_notes_page_says_what_the_call_gets_with_names_too() -> None:
    raw = {"hours": SHOP["hours"], "notes": "", "list_names": [lists(*NAMES)]}
    repo = _Repo(raw)
    tenant = uuid.UUID(int=9)
    repo.save("tok", tenant, "We sell silk.", 0, "added")
    with_names = ContextService(repo, b"k" * 32).get("tok", tenant).call_fit
    repo.pack = {k: v for k, v in raw.items() if k != "list_names"}
    assert with_names is not None and with_names == ContextService(repo, b"k" * 32).get("tok", tenant).call_fit


# ---------------------------------------------------------------------------- a range for everything
ALL = {"name": "Sarees, all collections", "from_paise": 50000, "up_to_paise": 10000000}


def test_a_range_for_everything_is_the_price_of_the_names_and_does_not_contradict_them() -> None:
    pack = fp.build({"price_ranges": [ALL], "list_names": [lists("Sarees, all collections", "Kanchi", "Gadwal")]})
    note, line = of(pack, "names")
    assert line == "Sarees: Kanchi; Gadwal" and pack.list_items == 3
    assert "only the range above that covers all of the list, with both amounts" in note and "depends on the piece" in note and "never a price" not in note


def test_without_such_a_row_it_stays_never_a_price() -> None:
    for ranges in ([], [{**ALL, "name": "Kanchi pattu"}]):
        pack = fp.build({"price_ranges": ranges, "list_names": [lists("Kanchi pattu", "Gadwal")]})
        assert of(pack, "names")[0] == fp.NAMES_NOTE and "never a price" in fp.NAMES_NOTE


def test_the_range_of_one_list_is_not_the_price_of_another() -> None:
    pack = fp.build({"price_ranges": [ALL], "list_names": [lists("Lining", title="Blouses"), lists("Sarees, all collections", "Kanchi")]})
    first, sarees, second, blouses = of(pack, "names")
    assert "both amounts" in first and sarees == "Sarees: Kanchi" and second == fp.NAMES_NOTE and blouses == "Blouses: Lining"


def test_a_range_with_no_top_never_asks_for_a_second_amount() -> None:
    pack = fp.build({"price_ranges": [{**ALL, "up_to_paise": None}], "list_names": [lists("Sarees, all collections", "Kanchi")]})
    assert "as it is written" in of(pack, "names")[0] and "both amounts" not in of(pack, "names")[0]


@pytest.mark.parametrize("language", ["en", "te", "hi", "kn"])
def test_the_right_answer_for_such_an_item_is_in_the_prompt_only_when_there_is_one(language: str) -> None:
    def rules(raw: dict[str, Any]) -> str:
        return " ".join(persona.unknown_rules(fp.build(raw).facts, language=language, visit_slots=["x"], purpose="inbound"))
    assert persona.NAME_ONLY_SAID[language] in rules({"list_names": [lists("Kanchi")]}) and rules({}) == ""


@pytest.mark.parametrize(("name", "said"), [
    ("Semi silk (about 50 pieces)", "Semi silk"), ("Semi silk about 50 pieces", "Semi silk"), ("Kanchi - 20 pcs", "Kanchi"), ("Kanchi, stock 12", "Kanchi"), ("Kanchi (12 in stock)", "Kanchi"), ("Kanchi (in stock)", "Kanchi"),
    ("కంచి పట్టు (సుమారు 50 పీసులు)", "కంచి పట్టు"), ("कांची (लगभग 50 पीस)", "कांची"), ("ಕಂಚಿ (ಸುಮಾರು 50 ಪೀಸ್‌ಗಳು)", "ಕಂಚಿ"),
    ("Cotton 500/-", "Cotton"), ("Cotton (Rs 500)", "Cotton"),
    ("3 piece suit", "3 piece suit"), ("Set of 6 pieces", "Set of 6 pieces"), ("Saree 5.5 metres", "Saree 5.5 metres"), ("Count 80 cotton", "Count 80 cotton"), ("Falls (out of stock)", "Falls (out of stock)"),
    ("6 pcs set", "6 pcs set"), ("2 pieces suit", "2 pieces suit"), ("Silk 6 pcs set", "Silk 6 pcs set"), ("Kanchi (only 2 left)", "Kanchi"), ("Kanchi only 2 left", "Kanchi"), ("Kanchi 20 sarees left", "Kanchi"), ("కంచి పట్టు 50 చీరలు", "కంచి పట్టు"),
    ("కంచి (స్టాక్ ఉంది)", "కంచి"), ("కంచి 5 మిగిలాయి", "కంచి"), ("Kanchi ready stock", "Kanchi"), ("Kanchi available now", "Kanchi"), ("Kanchi not available", "Kanchi not available"), ("कांची स्टॉक में है", "कांची"), ("ಕಂಚಿ ಸ್ಟಾಕ್ ಇದೆ", "ಕಂಚಿ"),
    ("Kanchi 5k", "Kanchi"), ("Kanchi @ 4500", "Kanchi"), ("Kanchi @900", "Kanchi"), ("Kanchi 4500", "Kanchi"), ("Kanchi 4,500", "Kanchi"), ("Kanchi (12500)", "Kanchi"), ("Kanchi - 125000 only", "Kanchi"),
    ("22k gold ring", "22k gold ring"), ("Design 101", "Design 101"), ("4500", ""), ("20 sarees left", ""), ("Kanchi 9 yards", "Kanchi 9 yards"), ("50 చీరలు", "50 చీరలు"),
])
def test_a_count_or_an_amount_typed_into_a_name_is_not_said(name: str, said: str) -> None:
    assert fp.list_name(name) == said


def test_without_the_key_nothing_changes_and_an_odd_one_is_no_line() -> None:
    assert fp.build(SHOP).facts == fp.build({**SHOP, "list_names": []}).facts
    for odd in ("x", [None], [{"list": "A"}], [{"list": "A", "total": 3, "names": [None, " "]}]):
        assert of(fp.build({"list_names": odd}), "names") == []
    assert fp.build(SHOP).list_items == len(of(fp.build(SHOP), "item"))


def test_a_whatsapp_reply_reads_no_bare_names_yet() -> None:
    assert facts_from({**SHOP, "list_names": [lists("Bare")]}) == facts_from(SHOP)
