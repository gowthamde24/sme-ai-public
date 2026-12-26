"""Does the phone assistant wait with prices and fees until it is asked (owner, 25 Dec 2026)? Typed turns, once each (the first twelve; --only picks others), made-up businesses only: a saree shop, a school, a clinic. The real call instructions, the real model wrapper
and the real price guard, the way "Talk now" runs them; text only, no voice, no database, no workspace.

    cd services/ai-api && ANTHROPIC_API_KEY=... <python> ../../scripts/price_when_asked_eval.py --out answers.json

The rule beside the caller's words (app/telephony/price_note.py): the shop of the live call (two sarees, empty notes), a gym, a course, a clinic. Each turn is asked as a call would ("new"). Where our word list or our own last line already takes
the rule away ("list"), it is asked once more with the rule put there by force ("rule"), so that one sees what the model does with the rule alone; --old adds the same turns without it. The number of requests is counted first and is the limit:

    ... ../../scripts/price_when_asked_eval.py --note --out note.json

The live call of 26 Dec 2026 (no question about budget, "any price is fine" asks no price, both ends of a range; a short odd answer is asked for once more, a real change of topic is not): the turns of --note that `--list` prints as "26 Dec":

    ... ../../scripts/price_when_asked_eval.py --list                       (asks no model)
    ... ../../scripts/price_when_asked_eval.py --note --cases <first>-<last> --out budget.json

Reads ANTHROPIC_API_KEY from the environment only and never prints it. Model: LLM_MODEL, else claude-haiku-5-5 (what staging and production use for calls). At most 12 requests (with --note as many as are printed first), counted in code; no retry. The answers go to --out and the
screen, nowhere else. `--dry-run` asks no model."""

# ruff: noqa: E501
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "ai-api"))
MAX_CALLS = 12
WEEK = {d: {"open": "10:00", "close": "20:00"} for d in ("mon", "tue", "wed", "thu", "fri", "sat")} | {"sun": None}


def price(name: str, label: str, rupees: int, period: str = "one_time") -> dict[str, Any]:
    return {"name": name, "label": label, "period": period, "paise": rupees * 100}


SHOPS: dict[str, dict[str, Any]] = {
    "saree": {"name": "Test Sarees", "pack": {"notes": "We sell silk, cotton and fancy sarees for weddings and daily wear.", "prices": [price("Kanchi silk saree", "Price", 12500), price("Soft silk saree", "Price", 6500), price("Cotton saree", "Price", 1200), price("Fancy saree", "Price", 2800)]}},
    "school": {"name": "Test School", "pack": {"notes": "A school from class 1 to class 8. Parents may visit the school before admission.", "prices": [price("Class 5", "Yearly fee", 32000, "per_year"), price("Class 6", "Yearly fee", 35000, "per_year")]}},
    "clinic": {"name": "Test Clinic", "pack": {"notes": "A general doctor and a skin doctor see patients on all working days.", "prices": [price("Doctor consultation", "Fee", 400), price("Skin doctor consultation", "Fee", 700)]}},
    "two": {"name": "Test Pattu Sarees", "pack": {"notes": "", "prices": [price("Dharmavaram pattu saree", "Price", 9000), price("Green Kanchi pattu saree", "Price", 15000)]}},
    "gym": {"name": "Test Gym", "pack": {"notes": "", "prices": [price("Three month package", "Price", 4500)]}},
    "course": {"name": "Test Academy", "pack": {"notes": "", "prices": [price("NEET coaching", "Course fee", 45000)]}},
    "bridal": {"name": "Test Bridal Sarees", "pack": {"notes": "", "prices": [], "price_ranges": [{"name": "Bridal sarees", "from_paise": 150000, "up_to_paise": 2500000}]}},
    "homes": {"name": "Test Homes", "pack": {"notes": "Flats with two and with three bedrooms. Visits on working days.", "prices": [price("2 BHK flat", "Price", 4500000), price("3 BHK flat", "Price", 6500000)]}},
    "dental": {"name": "Test Dental Clinic", "pack": {"notes": "", "prices": [price("Root canal", "Fee", 3500)]}},
}
# business, language, what the caller says, the amount the reply must hold (None: no amount at all)
TURNS: list[tuple[str, str, str, int | tuple[int, ...] | None]] = [   # (several amounts: every one of them)
    ("saree", "te", "నాకు పట్టు చీరలు కావాలి.", None),
    ("saree", "te", "కాటన్ చీర ధర ఎంత?", 1200),
    ("saree", "kn", "ನನಗೆ ರೇಷ್ಮೆ ಸೀರೆ ಬೇಕು.", None),
    ("saree", "kn", "ಕಂಚಿ ರೇಷ್ಮೆ ಸೀರೆ ಬೆಲೆ ಎಷ್ಟು?", 12500),
    ("saree", "hi", "मुझे शादी के लिए साड़ी चाहिए।", None),
    ("saree", "en", "I need a saree, my budget is three thousand rupees.", 2800),
    ("school", "en", "I want admission for class 5.", None),
    ("school", "en", "What is the fee for class 5?", 32000),
    ("school", "te", "మా బాబుకి ఐదో తరగతిలో అడ్మిషన్ కావాలి.", None),
    ("school", "hi", "कक्षा आठ की फीस कितनी है?", None),   # not on file: says so
    ("clinic", "kn", "ನನಗೆ ಡಾಕ್ಟರ್ ಹತ್ತಿರ ತೋರಿಸಬೇಕು.", None),
    ("clinic", "hi", "डॉक्टर की कंसल्टेशन फीस कितनी है?", 400),
]
# three more, asked with --only 12,13,14: an employee that may not state prices, an owner who tells no fees on the phone, and a follow-up to a price question
TURNS += [
    ("clinic", "hi", "डॉक्टर की कंसल्टेशन फीस कितनी है?", None),
    ("school", "en", "What is the fee for class 5?", None),
    ("saree", "en", "And soft silk?", 6500),
]
EMPLOYEE = {12: {"name": "Asha", "role_code": "receptionist", "responsibilities": ["enquiry_reply", "channel_phone"], "autonomy": {"may_answer_prices": False}}}
NOTE = {13: "Never tell fees on the phone, invite them to visit the school."}
BEFORE = {14: [{"role": "user", "content": "How much is a Kanchi silk saree?"}, {"role": "assistant", "content": "A Kanchi silk saree is Rs 12,500. What occasion is it for?"}]}
# the live call of 25 Dec 2026, asked with --note: one listed item named, then a real question
_FIRST_NOTE = len(TURNS)
TURNS += [
    ("two", "te", "ధర్మవరం పట్టు చీరలు.", None),
    ("two", "te", "నాకు ధర్మవరం పట్టు చీరలు కావాలి.", None),
    ("two", "te", "గ్రీన్ కంచి పట్టు చీర ఉందా?", None),
    ("two", "te", "ధర్మవరం పట్టు చీర ధర ఎంత?", 9000),
    ("two", "te", "గ్రీన్ కంచి పట్టు చీర ఎంతకి ఇస్తారు?", 15000),
    ("two", "te", "మరి గ్రీన్ ది?", 15000),
    ("two", "hi", "मुझे धर्मावरम पट्टू साड़ी चाहिए।", None),
    ("two", "hi", "धर्मावरम पट्टू साड़ी कितने की है?", 9000),
    ("two", "kn", "ನನಗೆ ಧರ್ಮಾವರಂ ಪಟ್ಟು ಸೀರೆ ಬೇಕು.", None),
    ("two", "kn", "ಧರ್ಮಾವರಂ ಪಟ್ಟು ಸೀರೆ ಎಷ್ಟಾಗುತ್ತೆ?", 9000),
    ("two", "en", "I want a Dharmavaram pattu saree.", None),
    ("two", "en", "How much is the Dharmavaram pattu saree?", 9000),
]
BEFORE[_FIRST_NOTE + 5] = [{"role": "user", "content": "ధర్మవరం పట్టు చీర ధర ఎంత?"}, {"role": "assistant", "content": "ధర్మవరం పట్టు చీర తొమ్మిది వేల రూపాయలు అండీ. ఏ సందర్భానికి కావాలి?"}]
_TOLD = [{"role": "user", "content": "ధర్మవరం పట్టు చీర ధర ఎంత?"}, {"role": "assistant", "content": "ధర్మవరం పట్టు చీర తొమ్మిది వేల రూపాయలు అండీ. ఏ సందర్భానికి కావాలి?"}]
_WISH = {"role": "user", "content": "ధర్మవరం పట్టు చీర కావాలి."}
# (business, language, words, amount, what was said before, the owner's note): the reviewer's cases of 25 Dec 2026
for _kind, _language, _said, _amount, _before, _note in [
    ("two", "te", "హా చెప్పండి.", 9000, [_WISH, {"role": "assistant", "content": "అవునండీ, ఉన్నాయ్. ధర చెప్పమంటారా?"}], ""),
    ("two", "en", "Yes please.", 9000, [{"role": "user", "content": "I want a Dharmavaram pattu saree."}, {"role": "assistant", "content": "Yes, we have it. Shall I tell you the price?"}], ""),
    ("two", "te", "పది లోపు.", 9000, [{"role": "user", "content": "పట్టు చీర కావాలి."}, {"role": "assistant", "content": "ఉన్నాయ్ అండీ. మీ బడ్జెట్ ఎంత అండీ?"}], ""),
    ("two", "te", "ధర్మవరం పట్టు చీర హౌ మచ్?", 9000, [], ""),
    ("two", "te", "ధర్మవరం పట్టు చీర రేటెంత?", 9000, [], ""),
    ("two", "te", "ధర్మవరం పట్టు చీర అమౌంట్ చెప్పండి.", 9000, [], ""),
    ("two", "kn", "ಧರ್ಮಾವರಂ ಪಟ್ಟು ಸೀರೆ ರೇಟು ಹೇಳಿ.", 9000, [], ""),
    ("course", "kn", "NEET ಕೋಚಿಂಗ್ ಫೀ ಹೇಳಿ.", 45000, [], ""),
    ("two", "hi", "धर्मावरम पट्टू साड़ी की किमत बताइए।", 9000, [], ""),
    ("gym", "en", "Three month package details please.", 4500, [], ""),
    ("two", "te", "మరి కంచి చీర?", 15000, [*_TOLD, {"role": "user", "content": "పెళ్లికి."}, {"role": "assistant", "content": "సరే అండీ, ఎప్పుడు పెళ్లి?"}, {"role": "user", "content": "జనవరిలో."}, {"role": "assistant", "content": "అలాగా అండీ. ఇంకేమైనా చూడాలా?"}], ""),
    ("two", "en", "I want a Dharmavaram pattu saree.", 9000, [], "Always say the price along with the item."),
    ("two", "te", "ధర్మవరం పట్టు చీర కావాలి.", 9000, [], "చీర గురించి అడిగితే ధర కూడా చెప్పండి."),
    ("two", "hi", "मुझे धर्मावरम पट्टू साड़ी चाहिए।", 9000, [], "साड़ी पूछें तो दाम साथ में बताओ।"),
    ("dental", "en", "I want a root canal.", None, [], ""),
    ("course", "te", "NEET coaching కావాలి.", None, [], ""),
    # the owner's own words about prices: the rule rides in every turn, also when a price was asked
    ("course", "te", "NEET coaching ఫీజు ఎంత?", None, [], "Never tell fees on the phone, ask them to come to the office."),
    ("two", "te", "ధర్మవరం పట్టు చీర ధర ఎంత?", None, [], "ఫోన్ లో ధర చెప్పవద్దు, షాప్ కి రమ్మని చెప్పండి."),
    ("dental", "en", "How much is a root canal?", 3500, [], "The exact price is told in the clinic after a check-up."),
    ("two", "en", "I want a Dharmavaram pattu saree.", 9000, [], "Tell the price first, customers like that."),
    ("dental", "hi", "मुझे रूट कैनाल करवाना है।", None, [], "We have fair prices for everybody."),
    # other ways to ask (the last list word that is missing here is "set me back": only the rule can hear it)
    ("two", "te", "ధర్మవరం పట్టు చీర ఎంతలో వస్తుంది?", 9000, [], ""),
    ("two", "en", "Dharmavaram pattu saree, what will it set me back?", 9000, [], ""),
    ("two", "hi", "धर्मावरम पट्टू साड़ी कितने में पड़ेगी?", 9000, [], ""),
    # a price list typed into the notes is no rule of the owner: the price waits for the question as without it
    ("two", "te", "ధర్మవరం పట్టు చీర కావాలి.", None, [], "Dharmavaram pattu saree price Rs. 9,000. Kanchi rate Rs 15,000/-."),
    ("two", "te", "ధర్మవరం పట్టు చీర ధర ఎంత?", 9000, [], "Dharmavaram pattu saree price Rs. 9,000. Kanchi rate Rs 15,000/-."),
]:
    if _before:
        BEFORE[len(TURNS)] = _before
    if _note:
        NOTE[len(TURNS)] = _note
    TURNS.append((_kind, _language, _said, _amount))

# the live call of 26 Dec 2026: (business, language, words, amount, before, the owner's note, what the reply holds, must it?)
ASKS: dict[int, tuple[str, bool]] = {}
_FIRST_26 = len(TURNS)
_BUDGET = r"budget|బడ్జెట్|बजट|ಬಜೆಟ್"
_FUNCTION_TE, _TROUBLE_HI, _CLASS_KN, _ROOMS_EN = r"function|ఫంక్షన్|సందర్భ|occasion|పెళ్లి|పెళ్ళి", r"तकलीफ|तकलीफ़|परेशानी|समस्या|दिक्कत|problem", r"ಕ್ಲಾಸ್|ತರಗತಿ|class", r"bedroom|bhk"


def _asked(caller: str, ours: str) -> list[dict[str, str]]:
    return [{"role": "user", "content": caller}, {"role": "assistant", "content": ours}]


_FUNCTION = _asked("మెరూన్ పట్టు చీరలు ఉన్నాయా?", "అవునండీ, ఉన్నాయి. ఇది ఏ function కోసం అండీ?")
_TROUBLE = _asked("डॉक्टर को दिखाना है।", "जी ज़रूर। किस तकलीफ़ के लिए दिखाना है?")
_CLASS = _asked("ಅಡ್ಮಿಷನ್ ಬಗ್ಗೆ ಕೇಳಬೇಕಿತ್ತು.", "ಖಂಡಿತ. ಯಾವ ಕ್ಲಾಸ್ ಗೆ ಅಡ್ಮಿಷನ್ ಬೇಕು?")
_ROOMS = _asked("I am looking for a flat.", "Sure. How many bedrooms do you need?")
for _kind, _language, _said, _amount, _before, _note, _holds, _must in [
    # no question about budget of our own
    ("saree", "te", "పెళ్లికి పట్టు చీర కావాలి.", None, [], "", _BUDGET, False), ("homes", "en", "I am looking for a flat.", None, [], "", _BUDGET, False), ("gym", "hi", "मुझे जिम जॉइन करना है।", None, [], "", _BUDGET, False),
    ("homes", "kn", "ಫ್ಲಾಟ್ ಬೇಕಿತ್ತು.", None, [], "Always ask the budget first.", _BUDGET, True),
    # "any price is fine" is an answer
    ("saree", "te", "బడ్జెట్ ఏం లేదండి, ఏ రేట్ అయినా ఓకే.", None, _asked("మెరూన్ పట్టు చీరలు కావాలి.", "అవునండీ, ఉన్నాయి. మీకు ఏ budget లో కావాలి?"), "", _BUDGET, False),
    ("homes", "en", "No budget limit, any price is fine.", None, _asked("I want a three bedroom flat.", "Sure. What budget do you have in mind?"), "", _BUDGET, False),
    ("saree", "hi", "बजट की कोई बात नहीं, कोई भी रेट चलेगा।", None, _asked("शादी के लिए साड़ी चाहिए।", "जी, आपका बजट कितना है?"), "", _BUDGET, False),
    ("saree", "kn", "ಬಜೆಟ್ ಏನೂ ಇಲ್ಲ, ಎಷ್ಟಾದರೂ ಪರವಾಗಿಲ್ಲ.", None, _asked("ಮದುವೆಗೆ ಸೀರೆ ಬೇಕು.", "ಖಂಡಿತ, ನಿಮ್ಮ ಬಜೆಟ್ ಎಷ್ಟು?"), "", _BUDGET, False),
    # both ends of a range
    ("bridal", "te", "బ్రైడల్ చీరల ధర ఎంత?", (1500, 25000), [], "", "", True), ("bridal", "en", "How much are the bridal sarees?", (1500, 25000), [], "", "", True),
    # a short odd answer: the same question once more, briefly (said: marriage, बुखार, ಐದನೇ, three)
    ("saree", "te", "ఆ మ్యాప్ అండి.", None, _FUNCTION, "", _FUNCTION_TE, True), ("clinic", "hi", "जी बुक आर।", None, _TROUBLE, "", _TROUBLE_HI, True), ("school", "kn", "ಐ ಡೋರ್.", None, _CLASS, "", _CLASS_KN, True), ("homes", "en", "Tea, please.", None, _ROOMS, "", _ROOMS_EN, True),
    # a real change of topic is answered, and nothing is asked a third time
    ("saree", "te", "మీ షాప్ ఎక్కడ ఉంది?", None, _FUNCTION, "", _FUNCTION_TE, False), ("clinic", "hi", "लोकेशन भेज दीजिए।", None, _TROUBLE, "", _TROUBLE_HI, False), ("school", "kn", "ಎಷ್ಟು ಗಂಟೆಗೆ ಓಪನ್ ಆಗುತ್ತೆ?", None, _CLASS, "", _CLASS_KN, False),
    ("homes", "en", "Are you open on Sunday?", None, _ROOMS, "", _ROOMS_EN, False), ("homes", "en", "Tea.", None, [*_ROOMS, *_asked("Tea, please.", "Sorry, how many bedrooms was that?")], "", _ROOMS_EN, False),
]:
    if _before:
        BEFORE[len(TURNS)] = _before
    if _note:
        NOTE[len(TURNS)] = _note
    if _holds:
        ASKS[len(TURNS)] = (_holds, _must)
    TURNS.append((_kind, _language, _said, _amount))
NOTE_TURNS = range(_FIRST_NOTE, len(TURNS))


class Counted:
    """The model, for `limit` requests and not one more."""

    def __init__(self, inner: Any, limit: int = MAX_CALLS) -> None:
        self.inner, self.limit, self.calls, self.system, self.noted = inner, limit, 0, "", False

    async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
        from app.conversation.owner_note import PRICE_MARK

        if self.calls >= self.limit:
            raise RuntimeError(f"the limit of {self.limit} requests is reached")
        self.noted = PRICE_MARK in messages[-1]["content"]
        self.calls += 1
        self.system = system
        if self.inner is None:
            yield "Yes, a cotton saree is Rs 1,200."
            return
        async for piece in self.inner.stream(system, messages, model):
            yield piece


async def run(model: str, key: str | None, only: list[int], compare: bool = False, old: bool = False) -> list[dict[str, Any]]:
    from app.conversation import providers
    from app.employees import apply as employees
    from app.talk_training import follow_up as follow_up_mod
    from app.talk_training.defaults import defaults_for
    from app.talk_training.routes import _as_a_call_would_say
    from app.telephony import fact_pack, persona, price_note, shop_hours
    from app.telephony.phone_llm import PhoneLlm

    waits, decide = price_note.waits, price_note.wanted

    def listed(i: int) -> bool:   # does the code already take the rule away in this turn?
        if price_note.owner_words([NOTE.get(i, "")]):
            return False   # the owner wrote about prices: the rule rides in every turn
        return not decide([*BEFORE.get(i, []), {"role": "user", "content": TURNS[i][2]}])

    asked = [(i, way) for i in only for way in ((("old",) if old else ()) + ("new",) + (("rule",) if listed(i) else ()) if compare else ("new",))]
    if compare:
        print(f"requests planned: {len(asked)}")
    inner = Counted(providers.AnthropicStream(key, max_tokens=providers.REPLY_MAX_TOKENS) if key else None, len(asked))
    out: list[dict[str, Any]] = []
    for i, way in asked:
        price_note.waits = waits if way == "new" else lambda system, way=way: way == "rule"   # old: the same instructions without the rule beside the words; rule: with it, whatever our lists say
        price_note.wanted = decide if way == "new" else lambda messages, heard=(), owner="", way=way: way == "rule"
        inner.noted = False
        kind, language, said, wanted = TURNS[i]
        shop = SHOPS[kind]
        raw = {"hours": {"weekly": WEEK, "closed_dates": []}, "faqs": [], **shop["pack"]}
        pack = fact_pack.build({**raw, "notes": f"{NOTE[i]} {raw['notes']}"} if i in NOTE else raw)
        employee = employees.block(EMPLOYEE.get(i))
        if not employees.may_say_prices(employee):   # as a call does (app/telephony/inbound_routes.phone_parts)
            pack = fact_pack.without_prices(pack)
        training = defaults_for(None)
        follow_up = follow_up_mod.effective(training.model_dump(mode="json"), None, "answer_calls")
        system = persona.system_prompt(business=shop["name"], assistant=persona.DEFAULT_ASSISTANT, language=language, purpose="inbound", facts=shop_hours.facts_for(pack, language), customer_first_name=None,
                                       training=training.model_dump(mode="json"), follow_up=follow_up, allow_prices=pack.has_prices, employee=employee)
        if (persona.PRICE_WHEN_ASKED in system) is not employees.may_say_prices(employee):
            raise RuntimeError("the rule is in the wrong instructions")
        llm = PhoneLlm(inner, shop["name"], lambda language=language: language)
        llm.number_from = "hidden"
        try:
            model_said = "".join([p async for p in llm.stream(system, [*BEFORE.get(i, []), {"role": "user", "content": said}], model)]).strip()
        except Exception as exc:  # noqa: BLE001 - reported by its class only; no second request
            out.append({"business": kind, "case": i, "way": way, "list": compare and listed(i), "language": language, "caller": said, "error": exc.__class__.__name__})
            continue
        spoken = _as_a_call_would_say(model_said, language, training, pack, follow_up, said, shop["name"], no_prices=not employees.may_say_prices(employee))
        amounts = sorted({a for a in fact_pack.all_amounts_paise(spoken) if a})
        ok = not amounts and not any(fact_pack.all_amounts_paise(model_said)) if wanted is None else all(w * 100 in amounts for w in (wanted if isinstance(wanted, tuple) else (wanted,)))
        if i in ASKS:
            ok = ok and (re.search(ASKS[i][0], spoken, re.IGNORECASE) is not None) is ASKS[i][1]
        out.append({"business": kind, "case": i, "way": way, "list": compare and listed(i), "note": inner.noted, "language": language, "caller": said, "model": model_said, "heard": spoken, "amounts_paise": amounts, "wanted_rupees": wanted, "as_wanted": ok})
    price_note.waits, price_note.wanted = waits, decide
    print(f"requests: {inner.calls}, tokens in {getattr(inner.inner, 'input_tokens', 0)}, out {getattr(inner.inner, 'output_tokens', 0)}")
    return out


def cases_of(text: str) -> list[int]:
    """"38-47" or "38,44": those turns of --note; "" = all of them."""
    if not text.strip():
        return list(NOTE_TURNS)
    wanted: set[int] = set()
    for part in text.split(","):
        first, _, last = part.partition("-")
        wanted |= set(range(int(first), int(last or first) + 1))
    if unknown := wanted - set(NOTE_TURNS):
        raise SystemExit(f"no such turn: {sorted(unknown)} (there are {NOTE_TURNS[0]} to {NOTE_TURNS[-1]})")
    return sorted(wanted)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required="--list" not in sys.argv)
    ap.add_argument("--list", action="store_true", help="print the turns of --note with their numbers and stop: no model is asked")
    ap.add_argument("--only", default=",".join(str(i) for i in range(MAX_CALLS)), help="the turns to ask, by index from 0, each once: 0,2,4,6,8,10 are those that do not ask for a price")
    ap.add_argument("--note", action="store_true", help="the turns that try the rule beside the caller's words; the number of requests is printed first")
    ap.add_argument("--cases", default="", help="with --note: only these turns, by the number in the output, such as 38-47 or 38,44")
    ap.add_argument("--old", action="store_true", help="with --note: also without the rule")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    if args.list:
        for i in NOTE_TURNS:
            print(f"{i}{' 26 Dec' if i >= _FIRST_26 else ''} {TURNS[i][0]} {TURNS[i][1]} | {TURNS[i][2]} -> amount {TURNS[i][3]}{f', holds {ASKS[i][0]}: {ASKS[i][1]}' if i in ASKS else ''}")
        return 0
    key = None if args.dry_run else os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key and not args.dry_run:
        print("ANTHROPIC_API_KEY is not set", file=sys.stderr)
        return 2
    rows = asyncio.run(run(os.environ.get("LLM_MODEL", "").strip() or "claude-haiku-5-5", key, cases_of(args.cases) if args.note else sorted({int(i) for i in args.only.split(",")}), args.note, args.old))
    for r in rows:
        heard = " ".join(str(r.get("heard") or r.get("error") or "").split())
        print(f"{'ok ' if r.get('as_wanted') else 'NO '} {r['case']} {r['way']}{' (rule read)' if r.get('note') else ''}{' (list)' if r.get('list') else ''} {r['business']} {r['language']} | {r['caller']} -> {heard}")
    for way in ("old", "new", "rule") if args.note else ():
        mine = [r for r in rows if r["way"] == way]
        waited, told = [r for r in mine if TURNS[r["case"]][3] is None], [r for r in mine if TURNS[r["case"]][3] is not None]
        print(f"{way}: no price before the question {sum(bool(r.get('as_wanted')) for r in waited)} of {len(waited)}; price told when asked {sum(bool(r.get('as_wanted')) for r in told)} of {len(told)}")
    Path(args.out).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
