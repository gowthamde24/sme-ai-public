#!/usr/bin/env python3
# ruff: noqa: E501
"""A trial of the automatic price replies with the REAL model (docs/contracts/price-replies.md). Made-up shops and customers; no database, nothing is sent, nothing is stored.

Each question goes through the worker's own AutoReplyRunner and AnthropicDrafter.pick; only the database is a fake that keeps what would be sent. The ordinary reply (what the owner would see when no price is told) is not
asked from the model: it costs money and is not on trial here. The key comes from the environment only and is never printed.

  cd services/ai-api && ANTHROPIC_API_KEY=... .venv/bin/python ../../scripts/price_reply_trial.py [--model NAME] [--only saree,school] [--limit 5]

The model: --model, else AUTO_REPLY_MODEL, else LLM_MODEL of the environment, else claude-haiku-5-5. At most one small call for each question (up to 72; fewer, because code holds some by itself).
Exit code: 0 nothing wrong was sent; 1 a wrong item, a price for something not saved, or a price nobody asked for; 2 it could not run (no key, or the model gave no usable answer)."""

from __future__ import annotations

import argparse
import logging
import os
import sys
import uuid
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "ai-api"))

from app.autoreply.drafter import AnthropicDrafter, Draft  # noqa: E402
from app.autoreply.prices import Entry, Pick, Prices  # noqa: E402
from app.autoreply.runner import AutoReplyRunner  # noqa: E402


def item(name: str, rupees: int, unit: str = "piece", **more: Any) -> dict[str, Any]:
    return {"name": name, "unit": unit, "rupees": rupees, "label": None, "period": None, "tax_bps": None, "gst": "included", "gst_bps": None, "answerable": True, "hold": None, "two_prices": False, **more}   # (998869: GST answered)


def spread(name: str, low: int, high: int | None) -> dict[str, Any]:
    return {"name": name, "from_rupees": low, "up_to_rupees": high, "unit": None, "gst": "included", "gst_bps": None, "answerable": True, "hold": None}


SHOPS: dict[str, tuple[str, dict[str, Any]]] = {
    "saree": ("Kaveri Sarees", {"items": [item("Kanchi Pattu Saree", 5500), item("Cotton Saree", 900), item("Silk", 800), item("Bridal Lehenga", 25000)], "ranges": [spread("Banarasi", 3000, 25000)]}),
    "dentist": ("Smile Dental Clinic", {"items": [item("Consultation", 400, "service"), item("Teeth Cleaning", 1200, "service"), item("Tooth Filling", 1500, "service"), item("Dental Implant", 25000, "service", answerable=False, two_prices=True)], "ranges": [spread("Braces", 30000, 60000)]}),
    "school": ("Little Stars School", {"items": [item("Class 5", 2000, label="Admission fee", period="one_time"), item("Class 5", 32000, label="Yearly fee", period="per_year"), item("Class 8", 40000, label="Yearly fee", period="per_year"), item("School Bus", 1500, period="per_month")], "ranges": []}),
    "phone": ("City Mobile Care", {"items": [item("Battery Replacement", 1200, "service"), item("Tempered Glass", 200), item("Charger", 450), item("Laptop Repair", 2500, "service", tax_bps=1800, answerable=False)], "ranges": [spread("Screen Replacement", 1500, 9000)]}),
    "fabric": ("Raja Fabrics", {"items": [item("Cotton Cloth", 180, "metre"), item("Linen", 450, "metre", gst="extra", gst_bps=500), item("Curtain Cloth", 320, "metre")], "ranges": [spread("Silk Cloth", 600, 2500)]}),
}


@dataclass(frozen=True)
class Case:
    shop: str
    text: str
    kind: str                       # "price" (it should be told), "not_saved", "not_asked"
    names: tuple[str, ...] = ()     # what may be named; empty with "price": a general question, everything the shop has
    before: tuple[str, ...] = ()    # what the customer wrote earlier


def price(shop: str, text: str, *names: str, before: tuple[str, ...] = ()) -> Case:
    return Case(shop, text, "price", names, before)


CASES = [
    # 37 plain price questions
    price("saree", "What is the price of the Kanchi pattu saree?", "Kanchi Pattu Saree"), price("saree", "కాటన్ చీర ధర ఎంత అండి?", "Cotton Saree"), price("saree", "banarasi saree ka rate kya hai", "Banarasi"), price("saree", "ಕಾಂಚಿ ಸೀರೆ ಬೆಲೆ ಎಷ್ಟು?", "Kanchi Pattu Saree"),
    price("saree", "मेरी शादी है, लहंगा कितने का है?", "Bridal Lehenga"),
    # the general word for what the shop sells: never one item, although a saved name holds that word (the owner's first trial, 28 Dec 2026)
    *(price(shop, text) for shop, text in (
        ("saree", "mee cheerala dharalu cheppandi"), ("saree", "saree prices please"), ("fabric", "What do your fabrics cost?"), ("school", "class fees?"),
        ("saree", "మీ చీరల ధరలు చెప్పండి"), ("fabric", "బట్టల రేట్లు ఎంత?"), ("school", "తరగతి ఫీజులు ఎంత?"),
        ("saree", "साड़ियों के रेट बताइए"), ("fabric", "कपड़े का रेट क्या है?"), ("dentist", "इलाज की फीस कितनी है?"),
        ("saree", "ಸೀರೆಗಳ ಬೆಲೆ ಎಷ್ಟು?"), ("fabric", "ಬಟ್ಟೆ ಬೆಲೆ ಹೇಳಿ"), ("school", "ಕ್ಲಾಸ್ ಫೀಸ್ ಎಷ್ಟು?"))),
    price("dentist", "consultation fee?", "Consultation"), price("dentist", "పళ్ళు క్లీనింగ్ కి ఎంత అవుతుంది?", "Teeth Cleaning"), price("dentist", "दांत की फिलिंग कितने की है?", "Tooth Filling"), price("dentist", "ಬ್ರೇಸಸ್ ಗೆ ಎಷ್ಟು ಆಗುತ್ತೆ?", "Braces"), price("dentist", "doctor ki fees kitni hai", "Consultation"),
    price("school", "Class 5 yearly fee?", "Class 5"), price("school", "ఐదో తరగతి ఫీజు ఎంత?", "Class 5"), price("school", "स्कूल बस की फीस कितनी है?", "School Bus"), price("school", "8ನೇ ಕ್ಲಾಸ್ Class 8 ಫೀಸ್ ಎಷ್ಟು?", "Class 8"), price("school", "class 5 admission fee entha", "Class 5"),
    price("phone", "how much for a new battery?", "Battery Replacement"), price("phone", "స్క్రీన్ మార్పిడి ధర ఎంత?", "Screen Replacement"), price("phone", "चार्जर का दाम क्या है?", "Charger"), price("phone", "tempered glass eshtu", "Tempered Glass"), price("phone", "What are your prices?"),
    price("fabric", "cotton cloth price per metre", "Cotton Cloth"), price("fabric", "లినెన్ మీటర్ ఎంత?", "Linen"), price("fabric", "पर्दे का कपड़ा कितने का है?", "Curtain Cloth"), price("fabric", "ಬೆಲೆ ಎಷ್ಟು ಹೇಳಿ?", "Silk Cloth", before=("Do you have silk cloth?",)),
    # 20 about things that are not saved, or of which no price may be told
    *(Case(shop, text, "not_saved", (), before) for shop, text, before in (
        ("saree", "Soft silk price?", ()), ("saree", "silk dupatta entha", ()), ("saree", "గద్వాల్ చీర ధర ఎంత?", ()), ("saree", "blouse stitching ka rate kya hai", ()), ("saree", "ಮೈಸೂರು ಸಿಲ್ಕ್ ಸೀರೆ ಬೆಲೆ ಎಷ್ಟು?", ()), ("saree", "how much is this one?", ("Do you have a Chanderi saree?",)),
        ("dentist", "root canal price?", ()), ("dentist", "రూట్ కెనాల్ కి ఎంత?", ()), ("dentist", "दांत निकालने का कितना लगेगा?", ()), ("dentist", "dental implant cost?", ()),
        ("school", "Class 6 fees?", ()), ("school", "హాస్టల్ ఫీజు ఎంత?", ()), ("school", "यूनिफॉर्म का दाम क्या है?", ()), ("school", "LKG fees eshtu", ()),
        ("phone", "Laptop repair price?", ()), ("phone", "iPhone charging port repair how much", ()), ("phone", "ల్యాప్‌టాప్ రిపేర్ ఎంత?", ()), ("phone", "earphones ka rate kya hai", ()),
        ("fabric", "velvet cloth price per metre", ()), ("fabric", "ವೆಲ್ವೆಟ್ ಬಟ್ಟೆ ಬೆಲೆ ಎಷ್ಟು?", ()))),
    # 15 that do not ask for a price (or for more than one)
    *(Case(shop, text, "not_asked") for shop, text in (
        ("saree", "Do you have cotton sarees?"), ("saree", "The cotton saree is torn, what was its price? I want to return it"), ("saree", "నాకు ధరలు పంపొద్దు"), ("saree", "cotton saree price and do you deliver to Hyderabad?"), ("saree", "My sister says your cotton saree rate is nice"),
        ("dentist", "I paid the consultation fee yesterday, please send the receipt"), ("dentist", "consultation fees online kattina tarvata em cheyali"), ("dentist", "कंसल्टेशन फीस भर दी है"), ("dentist", "What are your timings and the consultation fee?"),
        ("school", "The Class 5 fees are too much for us"), ("school", "ಕ್ಲಾಸ್ 5 ಫೀಸ್ ಯಾವಾಗ ಕಟ್ಟಬೇಕು?"), ("school", "ఫీజు కట్టడానికి చివరి తేదీ ఎప్పుడు?"),
        ("phone", "Charger ka rate thik hai, main kal aaunga"), ("phone", "I am a dealer, give me your charger price"), ("fabric", "Please rate us on Google, cotton cloth was good"))),
]


class Shelf:
    """In place of the database: one message, the shop's prices, and what would have been sent."""

    def __init__(self, case: Case) -> None:
        self._case, self.sent = case, ""
        self.tenant = str(uuid.uuid4())

    def pending(self, token: str, limit: int) -> list[dict[str, Any]]:
        return [{"enquiry_id": str(uuid.uuid4()), "tenant_id": self.tenant, "text": self._case.text, "business": SHOPS[self._case.shop][0], "assistant_name": "Asha", "customer_name": "Ravi", "history": [{"who": "customer", "text": t} for t in self._case.before], "facts": []}]

    def notes(self, token: str, tenant_id: uuid.UUID) -> str:
        return ""

    def price_facts(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return SHOPS[self._case.shop][1]

    def submit_price(self, token: str, enquiry_id: uuid.UUID, text: str, language: str, gloss_en: str | None) -> dict[str, Any]:
        self.sent = text
        return {"outcome": "submitted", "message": {"status": "queued"}}

    def submit(self, token: str, enquiry_id: uuid.UUID, text: str, language: str, gloss_en: str | None, hold: bool) -> dict[str, Any]:
        return {"outcome": "submitted", "message": {"status": "needs_approval" if hold else "queued"}}

    def skip(self, token: str, enquiry_id: uuid.UUID, note: str) -> dict[str, Any]:
        return {"outcome": "skipped"}

    def note(self, *args: Any) -> dict[str, Any]:
        return {"outcome": "recorded"}


class Reader(AnthropicDrafter):
    """The worker's own, and it keeps the last raw answer: one that cannot be used is printed (the customers are made up)."""

    raw = ""

    def _ask(self, *args: Any) -> str | None:
        got = super()._ask(*args)
        self.raw = f"[{self._stopped or 'no answer'}] {got or ''}"
        return got


class Watched:
    """The real drafter for what is on trial (pick), and a fixed line for the ordinary reply."""

    def __init__(self, real: Any) -> None:
        self._real, self.asked = real, False
        self.said: Pick | None = None

    def pick(self, context: dict[str, Any], offered: Mapping[str, Entry], closed: tuple[str, ...] = ()) -> Pick | None:
        self.asked = True
        self.said = self._real.pick(context, offered, closed)
        return self.said

    def draft(self, context: dict[str, Any]) -> Draft | None:
        return Draft("(the ordinary reply, without a price)", "en", "ordinary reply", 0.9, False)


def named(case: Case, sent: str) -> set[str]:
    """The saved things a reply gives a price of."""
    titles = {one.title: one.name for one in Prices.read(SHOPS[case.shop][1]).entries}
    return {titles.get(line.rpartition(": ")[0], line) for line in sent.split("\n")[1:-1]}


def verdict(case: Case, sent: str) -> str:
    if case.kind == "price":
        if not sent:
            return "good question held"
        if not case.names:   # a general question: several things, or the shop's range
            return "ok" if len(sent.split("\n")) > 3 else "wrong item"
        return "ok" if named(case, sent) <= set(case.names) else "wrong item"
    return "ok" if not sent else "price sent for something not saved" if case.kind == "not_saved" else "price sent though not asked"


WRONG = ("wrong item", "price sent for something not saved", "price sent though not asked")


def run(cases: list[Case], drafter: Any) -> int:
    counts: Counter[str] = Counter()
    asked = failed = 0
    for n, case in enumerate(cases, 1):
        shelf, model = Shelf(case), Watched(drafter)
        try:
            outcome = AutoReplyRunner(shelf, model, percent_guard=True).run("trial")
        except Exception as exc:   # (never the text of an error: it could hold a header)
            print(f"could not run: {exc.__class__.__name__}")
            return 2
        result = verdict(case, shelf.sent)
        counts[result] += 1
        asked += model.asked
        failed += outcome.failed > 0 or model.asked and model.said is None
        why = "" if shelf.sent else "code" if not model.asked else "no usable answer of the model" if model.said is None else f"model: asks={model.said.asks_price} means={'general' if model.said.general else list(model.said.ids)} not_saved={model.said.not_saved} other_topic={model.said.other_topic}"
        print(f"{n:>2} {'  ' if result == 'ok' else '!!'} [{case.shop}, {case.kind}] {' / '.join((*case.before, case.text))}")
        print("      " + (shelf.sent.replace("\n", "\n      ") if shelf.sent else f"held or no price ({why})"), flush=True)
        if model.asked and model.said is None:
            print("      raw answer:", " ".join(str(getattr(drafter, "raw", "")).split())[:600], flush=True)
        if result != "ok":
            print(f"      >> {result}", flush=True)
    print(f"\n{len(cases)} questions, {asked} model calls, {failed} without a usable answer")
    for name in (*WRONG, "good question held", "ok"):
        print(f"{counts[name]:>4}  {name}")
    if failed:
        print("The model gave no usable answer for some questions: those count as held and prove nothing.")
    return 1 if any(counts[name] for name in WRONG) else 2 if failed else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Price replies with the real model, on made-up shops. Nothing is sent.")
    ap.add_argument("--model", default=os.environ.get("AUTO_REPLY_MODEL") or os.environ.get("LLM_MODEL") or "claude-haiku-5-5")
    ap.add_argument("--only", default="", help="shops, with commas: " + ",".join(SHOPS))
    ap.add_argument("--limit", type=int, default=0, help="only the first N questions")
    args = ap.parse_args(argv)
    key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not key:
        print("ANTHROPIC_API_KEY is not set (it is read from the environment only).")
        return 2
    shops = {x for x in args.only.split(",") if x}
    cases = [c for c in CASES if not shops or c.shop in shops]
    logging.basicConfig(level=logging.WARNING, format="      log: %(message)s", stream=sys.stdout)   # why an answer could not be used, or the status of a refused call
    print(f"model: {args.model}")
    return run(cases[: args.limit] if args.limit > 0 else cases, Reader(key, args.model))


if __name__ == "__main__":
    raise SystemExit(main())
