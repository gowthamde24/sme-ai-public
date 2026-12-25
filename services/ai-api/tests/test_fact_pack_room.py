"""What a real shop's call lost on 23 Dec 2026: the same price range typed for 18 collections filled the price section, the row "all collections" fell out, and the END of the owner's notes (hand over, never say)
was cut. Rows with one range now share a line, and the owner's rules in the notes have a room of their own. The pack's total size is the same."""

# ruff: noqa: E501
from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from app.assistant_context import rules
from app.assistant_context.service import TITLES, ContextService
from app.assistant_knows import service as knows
from app.autoreply.list_facts import facts_from
from app.telephony import fact_pack as fp
from tests.test_notes_call_fit import _Repo

LOW, HIGH = 150000, 10000000   # Rs 1,500 up to Rs 1,00,000
NAMES = ["ఉప్పాడ పట్టు చీరలు", "ధర్మవరం పట్టు చీరలు", "కంచి పట్టు చీరలు", "గద్వాల్ చీరలు", "పోచంపల్లి ఇక్కత్", "మంగళగిరి కాటన్", "వెంకటగిరి చీరలు", "బనారస్ చీరలు", "సాఫ్ట్ సిల్క్ చీరలు", "టస్సర్ సిల్క్",
         "లినెన్ చీరలు", "జార్జెట్ చీరలు", "షిఫాన్ చీరలు", "ఆర్గంజా చీరలు", "కాటన్ చీరలు", "పెళ్లి చీరలు", "డిజైనర్ చీరలు", "ఫ్యాన్సీ చీరలు"]
SAME: list[dict[str, Any]] = [{"name": n, "from_paise": LOW, "up_to_paise": HIGH} for n in [*NAMES, "చీరలు, అన్ని కలెక్షన్లు"]]   # 19 rows, the one that covers everything typed last
DIFFERENT: list[dict[str, Any]] = [{"name": f"{NAMES[i % 18]} {i + 1}", "from_paise": LOW + i * 10000, "up_to_paise": HIGH} for i in range(40)]
EXACT = {"name": "బ్లౌజ్ కుట్టు", "unit": "piece", "paise": 80000, "moq": 1, "tax_bps": None, "tier": False, "label": None, "period": None, "default": False}
HOURS = {"weekly": {d: {"open": "09:00", "close": "19:00"} for d in ("mon", "tue", "wed", "thu", "fri", "sat")} | {"sun": None}}
PLACE = {"name": "Example Silks", "address_line": "4-5 Example Road", "area": "Market Street", "town": "Exampletown"}
ABOUT = "## మేము ఏమి అమ్ముతాం\n" + "\n".join(f"{i}. మా షాప్ లో పట్టు చీరలు, కాటన్ చీరలు, పెళ్లి చీరలు అన్నీ దొరుకుతాయి అండీ." for i in range(1, 25))
RULES = {"never": ("## ఎప్పుడూ చెప్పకూడదు, మాట ఇవ్వకూడదు", "ఫోన్ లో డిస్కౌంట్ మాట ఇవ్వకండి."), "hand": ("## ఎప్పుడు నాకు అప్పగించాలి", "పెళ్లి ఆర్డర్ అయితే నాకు ఇవ్వండి."),
         "disc": ("## డిస్కౌంట్లు", "తగ్గింపు యజమాని మాత్రమే చెప్తారు."), "order": ("## ఆర్డర్లు", "ఆర్డర్ ఫోన్ లో తీసుకోవద్దు, షాప్ కి రమ్మనండి.")}
RULE_LINES = [x for pair in RULES.values() for x in pair]
TONE = "## మాట తీరు\nమర్యాదగా, అండీ అని మాట్లాడండి."
NOTES = "\n\n".join([ABOUT, *("\n".join(pair) for pair in RULES.values()), TONE])
FAQS = [{"q": f"ప్రశ్న {i}: చీర మార్చుకోవచ్చా?", "a": "బిల్లు ఉంటే వారం లోపు మార్చుకోవచ్చు, వాడని చీర మాత్రమే అండీ."} for i in range(12)]
CATALOGUE = [{"name": f"{n} {i}", "fabric": "silk", "stock": "in_stock", "colours": ["red", "gold"], "occasions": ["wedding"]} for i, n in enumerate(NAMES)]
ITEMS = [{"name": n, "availability": "available", "description": "చేతి నేత, స్వచ్ఛమైన పట్టు"} for n in NAMES]
SHOP: dict[str, Any] = {"hours": HOURS, "place": PLACE, "price_ranges": SAME, "prices": [EXACT], "faqs": FAQS, "catalogue": CATALOGUE, "items": ITEMS, "notes": NOTES}


def of(pack: fp.FactPack, kind: str) -> list[str]:
    return [f["text"] for f in pack.facts if f["kind"] == kind]


# ---------------------------------------------------------------------------- one range, many rows
def test_nineteen_rows_with_one_range_are_all_named_and_the_one_for_everything_is_first() -> None:
    pack = fp.build({"price_ranges": SAME})
    lines = of(pack, "price")
    assert lines[0] == fp.RANGE_NOTE and lines[1].startswith("చీరలు, అన్ని కలెక్షన్లు; ఉప్పాడ పట్టు చీరలు; ")
    assert all(any(r["name"] in x for x in lines) for r in SAME)
    assert len(lines) <= 6 and all(x.endswith("from Rs 1,500 up to Rs 1,00,000") and fp.tokens(x) <= fp.RANGE_LINE_TOKENS for x in lines[1:])
    assert pack.allowed_paise == {LOW, HIGH} and sum(map(fp.tokens, lines)) <= fp.BUDGET["prices"]


def test_one_exact_price_takes_only_the_room_it_needs() -> None:
    pack = fp.build({"price_ranges": SAME, "prices": [EXACT]})
    lines = of(pack, "price")
    assert lines[-1] == "బ్లౌజ్ కుట్టు: Rs 800 per piece" and pack.allowed_paise == {LOW, HIGH, 80000}
    assert all(any(r["name"] in x for x in lines) for r in SAME) and sum(map(fp.tokens, lines)) <= fp.BUDGET["prices"]


def test_many_exact_prices_keep_their_half_and_a_cut_line_loses_names_never_amounts() -> None:
    many = [{**EXACT, "name": f"బ్లౌజ్ కుట్టు {i}", "paise": 80000 + i * 100} for i in range(30)]
    pack = fp.build({"price_ranges": SAME, "prices": many})
    lines = of(pack, "price")
    ranges, exact = [x for x in lines if " up to Rs " in x], [x for x in lines if " per piece" in x]
    assert sum(map(fp.tokens, [fp.RANGE_NOTE, *ranges])) <= fp.BUDGET["prices"] // 2 and "అన్ని కలెక్షన్లు" in ranges[0]
    assert all(x.endswith("from Rs 1,500 up to Rs 1,00,000") for x in ranges) and len(exact) >= 8
    assert pack.allowed_paise == {LOW, HIGH, *(m["paise"] for m in many[: len(exact)])} and sum(map(fp.tokens, lines)) <= fp.BUDGET["prices"]


def test_forty_rows_with_different_ranges_stay_one_line_each_in_the_owners_order() -> None:
    pack = fp.build({"price_ranges": DIFFERENT})
    lines = of(pack, "price")[1:]
    assert len(lines) > 5 and lines == [f"{r['name']}: from {fp.rupees_in(r['from_paise'])} up to Rs 1,00,000" for r in DIFFERENT[: len(lines)]]
    assert pack.allowed_paise == {HIGH, *(r["from_paise"] for r in DIFFERENT[: len(lines)])}, "a range that is not in the pack cannot be said"
    everything = {"name": "All sarees", "from_paise": 100000, "up_to_paise": HIGH}
    assert of(fp.build({"price_ranges": [*DIFFERENT, everything]}), "price")[1] == "All sarees: from Rs 1,000 up to Rs 1,00,000"


def test_only_exactly_the_same_range_is_joined() -> None:
    rows = [{"name": "A", "from_paise": 100, "up_to_paise": 200}, {"name": "B", "from_paise": 100, "up_to_paise": 300}, {"name": "C", "from_paise": 100, "up_to_paise": None}, {"name": "D", "from_paise": 100, "up_to_paise": 200}, {"name": "E", "from_paise": 100}]
    assert of(fp.build({"price_ranges": rows}), "price")[1:] == ["A; D: each from Rs 1 up to Rs 2", "B: from Rs 1 up to Rs 3", "C; E: each from Rs 1"]


@pytest.mark.parametrize(("name", "expected"), [("All sarees", True), ("Sarees, all collections", True), ("అన్ని చీరలు", True), ("सभी साड़ियाँ", True), ("ಎಲ್ಲಾ ಸೀರೆಗಳು", True), ("Small sarees", False), ("Allover zari", False), ("सब्ज़ी", False), ("కంచి పట్టు", False)])
def test_the_row_for_everything(name: str, expected: bool) -> None:
    rows = [{"name": "X", "from_paise": 100, "up_to_paise": 200}, {"name": name, "from_paise": 300, "up_to_paise": 400}]
    assert of(fp.build({"price_ranges": rows}), "price")[1].startswith(name) is expected


# ---------------------------------------------------------------------------- the owner's rules
def test_the_rules_reach_a_full_shops_call_and_the_total_size_is_the_same() -> None:
    pack = fp.build(SHOP)
    notes = of(pack, "notes")
    assert [x for x in notes if x in RULE_LINES] == RULE_LINES, "all of them, each under its own heading, in the owner's order"
    assert pack.tokens <= fp.MAX_TOKENS
    assert of(pack, "price") == of(fp.build({**SHOP, "notes": ""}), "price"), "prices never give room"
    assert of(pack, "catalogue") and of(pack, "item") and of(pack, "address") and of(pack, "hours")


def test_long_notes_lose_other_lines_first() -> None:
    notes = of(fp.build({"hours": HOURS, "notes": NOTES}), "notes")
    lines = fp.note_lines(NOTES)
    assert len(notes) < len(lines) and set(RULE_LINES) <= set(notes) and notes[0] == lines[0] and notes == [x for x in lines if x in notes]


HEADINGS = {   # the buttons' own words: never say, hand over, discounts; and a typed "orders"
    "en": ("Never say or promise", "When to hand over to me", "Discounts", "Orders", "What we sell"),
    "te": ("ఎప్పుడూ చెప్పకూడదు, మాట ఇవ్వకూడదు", "ఎప్పుడు నాకు అప్పగించాలి", "డిస్కౌంట్లు", "ఆర్డర్లు", "మేము ఏమి అమ్ముతాం"),
    "hi": ("कभी न कहें, न वादा करें", "कब मुझे सौंपना है", "छूट", "ऑर्डर", "हम क्या बेचते हैं"),
    "kn": ("ಎಂದಿಗೂ ಹೇಳಬೇಡಿ, ಭರವಸೆ ನೀಡಬೇಡಿ", "ಯಾವಾಗ ನನಗೆ ಒಪ್ಪಿಸಬೇಕು", "ರಿಯಾಯಿತಿಗಳು", "ಆರ್ಡರ್‌ಗಳು", "ನಾವು ಏನು ಮಾರುತ್ತೇವೆ"),
}


@pytest.mark.parametrize("lang", list(HEADINGS))
def test_every_language_of_the_heading_buttons(lang: str) -> None:
    *wanted, sell = HEADINGS[lang]
    text = f"## {sell}\n" + "\n".join(f"line {i} " + "x" * 90 for i in range(60)) + "".join(f"\n\n## {h}\nrule of {i}" for i, h in enumerate(wanted))
    notes = of(fp.build({"notes": text}), "notes")
    assert notes[-8:] == [x for i, h in enumerate(wanted) for x in (f"## {h}", f"rule of {i}")] and notes[0] == f"## {sell}"


def test_the_labels_are_the_ones_the_app_writes() -> None:
    """The web's strings, the API's own headings and the titles of notes made from a document: a changed label must be changed in fact_pack too."""
    strings = json.loads((Path(__file__).parents[3] / "apps/web/i18n/strings/app.json").read_text(encoding="utf-8"))
    kinds = {"never_say": 0, "handover": 1, "discounts": 2, "delivery": 3, "payment": 3, "tone": 5}
    labels = [(k.removeprefix("ctx.sec."), v[lang]) for k, v in strings.items() if k.startswith("ctx.sec.") for lang in ("en", "te", "hi", "kn")]
    labels += [(k, label) for k, label, _ in rules.PROMPTS] + list(TITLES.items())
    assert len(labels) > 60
    for key, label in labels:
        assert fp._heading(f"## {label}") == (kinds.get(key, fp.OTHER), fp.HASH) and fp._heading(label) == (kinds.get(key, fp.OTHER), fp.BARE), (key, label)


def test_notes_without_a_rules_heading_are_cut_as_before() -> None:
    now = datetime(2026, 12, 24, 11, 0, tzinfo=UTC)   # one moment for both packs: "Right now it is ..." must not change between them
    for text in (ABOUT, ABOUT.replace("## మేము ఏమి అమ్ముతాం\n", ""), "Never promise a discount.\n" + "We sell sarees and take orders.\n" * 300):
        pack = fp.build({**SHOP, "notes": text}, now=now)
        lines = fp.note_lines(text)
        others = fp.build({**SHOP, "notes": ""}, now=now)
        assert [f for f in pack.facts if f["kind"] != "notes"] == list(others.facts), "the other facts give nothing"
        assert of(pack, "notes") == fp._take(lines, max(0, fp.MAX_TOKENS - others.tokens))


def test_a_rule_never_stays_without_its_own_heading() -> None:
    lines = ["## Never say or promise", "Never promise a date.", "## Discounts " + "y" * 400, "Ten percent for weddings.", "## Tone", "Friendly."]
    room = sum(map(fp.tokens, (lines[0], lines[1], lines[3], lines[4], lines[5]))) + 2
    assert fp._take_notes(lines, room) == [lines[0], lines[1], lines[4], lines[5]], "'Ten percent' under 'Never say' would mean the opposite"
    long = ["## Discounts", "z" * 600, "The owner decides."]
    assert fp._take_notes(long, 40) == [long[0], long[2]], "a line that is too long does not take the next rule with it"


def test_amounts_and_the_guard_are_as_strict_as_before() -> None:
    pack = fp.build({**SHOP, "notes": NOTES + "\n## Discounts\nSay Rs 777 off."})
    assert pack.allowed_paise == {LOW, HIGH, 80000} and "777" not in " ".join(f["text"] for f in pack.facts)
    assert any(a not in pack.allowed_paise for a in fp.all_amounts_paise("This one is Rs 2,000.", price_context=True))


# ---------------------------------------------------------------------------- what the screens say stays true
@pytest.mark.parametrize("notes", ["\n".join(RULE_LINES), NOTES, "We sell silk.", ""])
@pytest.mark.parametrize("full", [True, False])
def test_both_fit_answers_are_what_the_call_gets(notes: str, full: bool) -> None:
    raw = {**(SHOP if full else {"hours": HOURS}), "notes": notes}
    whole = of(fp.build(raw), "notes") == fp.note_lines(notes)
    assert knows.derive(raw, None, None).notes_fit is whole
    repo = _Repo({**raw, "notes": "an older text"})
    tenant = uuid.UUID(int=9)
    repo.save("tok", tenant, notes, 0, "added")
    fit = ContextService(repo, b"k" * 32).get("tok", tenant).call_fit
    assert fit is not None and fit.fits is whole


def test_the_setup_list_counts_rows_not_lines_and_shows_the_first_range_of_the_call() -> None:
    out = {i.key: i for i in knows.derive({"price_ranges": [DIFFERENT[3], *SAME]}, None, None).items}
    assert out["sells"].summary == "20 items" and out["prices"].summary == "from Rs 1,500 up to Rs 1,00,000"
    assert out["prices"].data is not None and out["prices"].data.model_dump() == {"from_rupees": 1500, "up_to_rupees": 100000}


def test_the_automatic_reply_gives_no_room_to_rules_it_does_not_read() -> None:
    assert facts_from(SHOP) == facts_from({**SHOP, "notes": ""})


# ---------------------------------------------------------------------------- headings as owners type them: capitals, a colon, or a bare label
PLAIN = """WHERE IS THE SHOP
Example Silks is on Example Road in Exampletown, opposite the old bus stand. Look for the green board on the first floor.
Two wheelers can park in front, cars can park behind the temple tank.
TIMINGS
Open every day from ten in the morning to eight in the evening. On festival days we close early, please call before you come.
WHAT WE SELL
Pure silk sarees woven on our own looms, soft silk, cotton, half sarees and blouse pieces. Wedding sarees are our main work.
We also do falls, tassels and blouse stitching. Stitching takes about a week, and longer in the wedding season.
Every silk saree has a silk mark label. We show the back side of the weave to every customer who asks for it.
We have new designs every month and keep some pieces only for wedding families who book a visit.
PRICES
Each saree has its own price because the zari and the weight are different. Say the range and invite the customer to the shop.
Do not compare our prices with online shops. If they send a photo, the owner can tell the price of that piece.
Blouse stitching and falls are charged separately, and the team tells the charge in the shop.
DISCOUNTS
Only the owner decides a discount, and only in the shop. Do not give any percentage on the phone.
ORDERS, DELIVERY, PAYMENT
Take the name, the town and what they want, and say the team will call back to confirm. Never confirm an order on the call.
We send by courier all over India after full payment. UPI and bank transfer are fine, there is no cash on delivery.
WHOLESALE
Shops can buy from ten sarees. Ask for the shop name and the town and pass it to the owner.
HAND OVER TO THE OWNER
A wedding order, a complaint, a damaged saree, a wholesale customer, or anyone who asks for the owner by name. Say that the owner will call back.
NEVER SAY OR PROMISE
Never promise a delivery date, a discount or a stock of one colour. Never say a saree is pure silk if the list does not say it.
Never speak about other shops in the town, and never guess when you do not know.
TONE
Warm and respectful, short answers. Speak Telugu with the usual English words, and say andi."""
PLAIN_RULES = PLAIN[PLAIN.index("DISCOUNTS\n"):].splitlines()


def test_notes_with_headings_in_capitals_keep_every_rule_in_a_full_call() -> None:
    assert 2100 < len(PLAIN) < 2300
    for raw in ({"hours": HOURS, "place": PLACE, "price_ranges": SAME}, {"hours": HOURS, "place": PLACE, "price_ranges": SAME, "faqs": FAQS[:3], "items": ITEMS[:4]}):
        pack = fp.build({**raw, "notes": PLAIN})
        notes = of(pack, "notes")
        assert [x for x in notes if x in PLAIN_RULES] == PLAIN_RULES and pack.tokens <= fp.MAX_TOKENS
        assert all(any(r["name"] in x for x in of(pack, "price")) for r in SAME)


def test_a_shop_with_everything_full_keeps_them_too_and_longer_rules_go_by_weight() -> None:
    pack = fp.build({**SHOP, "notes": PLAIN})
    assert [x for x in of(pack, "notes") if x in PLAIN_RULES] == PLAIN_RULES and pack.tokens <= fp.MAX_TOKENS
    assert len(of(pack, "catalogue")) >= 5
    longer = PLAIN.replace("WHOLESALE\n", "WHOLESALE\n" + "Ask what they sell in their own shop today, and how many pieces a month.\n" * 12)
    notes = of(fp.build({**SHOP, "notes": longer}), "notes")
    for head, line in (("NEVER SAY OR PROMISE", "Never promise a delivery date"), ("HAND OVER TO THE OWNER", "A wedding order"), ("DISCOUNTS", "Only the owner decides")):
        assert notes[notes.index(head) + 1].startswith(line)


def sections(text: str) -> list[str]:
    lines = fp.note_lines(text)
    return [" | ".join(lines[i] for i in s) for s in fp._rule_sections(lines)]


def test_the_order_in_which_the_rules_are_chosen() -> None:
    assert [s.split(" | ")[0] for s in sections(PLAIN)] == ["NEVER SAY OR PROMISE", "HAND OVER TO THE OWNER", "DISCOUNTS", "ORDERS, DELIVERY, PAYMENT", "WHOLESALE", "TONE"]


@pytest.mark.parametrize(("line", "kind"), [
    ("DON'T SAY", 0), ("Don’t promise:", 0), ("WHAT NOT TO SAY", 0), ("Call the owner:", 1), ("HANDOVER", 1), ("Discount", 2), ("Orders and payment", 3), ("DELIVERY", 3), ("Wholesale", 4), ("Tone:", 5), ("TIMINGS", fp.OTHER), ("Our address:", fp.OTHER), ("OUR STORY", fp.OTHER),
    ("ఏం చెప్పకూడదు:", 0), ("ఓనర్‌కి కాల్:", 1), ("డిస్కౌంట్", 2), ("ఆర్డర్లు, డెలివరీ, పేమెంట్", 3), ("హోల్‌సేల్", 4), ("మాట తీరు:", 5),
    ("क्या न कहें:", 0), ("मालिक को कॉल", 1), ("डिस्काउंट:", 2), ("ऑर्डर, डिलीवरी, पेमेंट", 3), ("थोक", 4), ("टोन", 5),
    ("ಏನು ಹೇಳಬಾರದು:", 0), ("ಮಾಲೀಕರಿಗೆ ಕಾಲ್", 1), ("ಡಿಸ್ಕೌಂಟ್", 2), ("ಆರ್ಡರ್, ಡೆಲಿವರಿ, ಪಾವತಿ", 3), ("ಹೋಲ್‌ಸೇಲ್", 4), ("ಟೋನ್", 5),
])
def test_a_heading_is_known_by_its_meaning(line: str, kind: int) -> None:
    found = fp._heading(line)
    assert found is not None and found[0] == kind


@pytest.mark.parametrize("line", [
    "We never close on Sundays", "Discounts only for weddings", "Discount is decided by the owner.", "Orders above ten sarees go by lorry", "NEVER GIVE CREDIT.", "- Discounts", "- NEVER ON CREDIT", "UPI, GPAY", "10 AM TO 8 PM", "GST",
    "If a customer asks for a big discount on the phone, say this:", "Payment by UPI or cash", "Tone down the colours", "Wholesale customers get a separate list",
    "డిస్కౌంట్ యజమాని మాత్రమే చెప్తారు", "ఆర్డర్ ఫోన్‌లో తీసుకోవద్దు", "छूट सिर्फ़ मालिक देते हैं", "स्टोन", "ऑर्डर फ़ोन पर न लें", "ಡಿಸ್ಕೌಂಟ್ ಮಾಲೀಕರು ಮಾತ್ರ ಕೊಡುತ್ತಾರೆ", "ಆರ್ಡರ್ ಫೋನ್‌ನಲ್ಲಿ ಬೇಡ",
])
def test_a_sentence_with_such_a_word_is_not_a_heading(line: str) -> None:
    assert fp._heading(line) is None


def test_an_item_of_a_list_does_not_become_a_heading() -> None:
    for never in ("NEVER SAY", "Never say:", "Never say", "## Never say"):
        text = f"{never}\nDiscounts\nFree delivery\nThe owner's number"
        assert sections(text) == [" | ".join(text.splitlines())], "'Discounts' alone would lose the 'never'"
    assert sections("NEVER SAY\nAny date\nDiscounts:\nTen percent\nTIMINGS\nTen to eight") == ["NEVER SAY | Any date | Discounts: | Ten percent"]
    assert sections("PAYMENT\nUPI, GPAY\nAdvance is half\nTONE") == ["PAYMENT | UPI, GPAY | Advance is half | TONE"], "a last line has nothing under it"
    assert sections("WE SELL SAREES\nNEVER CLOSE EARLY\nCALL US ANY DAY\nopen") == [], "notes in capitals throughout"
