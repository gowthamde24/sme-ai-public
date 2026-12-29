"""The phone assistant's FACT PACK (28 Nov 2026): the few facts an AI phone call may use, built ONCE at the start of a call from what the owner already controls.

Until now a call was given no facts (the call path passed an empty list), so every question about the business was deflected to the team. The database function `phone_fact_pack` returns, for one workspace, the owner's
notes, the owner's FAQ answers, the shop's own opening hours, the active catalogue items (names and facts, never a price) and the CURRENT price list. This module turns that into short "facts the assistant may state", capped at
about 1,500 tokens, and into the set of rupee amounts the assistant may say.

THE ONE RULE ABOUT MONEY: an amount comes ONLY from a price-list row. Every rupee amount in the owner's notes and FAQ answers is taken out before the model sees it, the catalogue carries no price, and the voice
checks every sentence it is about to speak (app/talk_training/guard.py): an amount that is not a price-list amount is never spoken (a short deflection is said instead)."""

# ruff: noqa: E501

from __future__ import annotations

import re
import unicodedata
from collections.abc import Collection
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from app import stock_words
from app.not_answered.questions import is_answer
from app.telephony import past_dates, spoken_amounts
from app.telephony import shop_hours as shop_hours_mod
from app.telephony.shop_hours import ShopHours

IST = ZoneInfo("Asia/Kolkata")
MAX_TOKENS = 1500           # the whole pack (measured 28 Nov with count_tokens: Telugu about 1.1 characters a token, English about 2.6)
ABOUT_CHARS = 160          # what a call hears of the owner's description of an item with photos: one or two sentences, so twenty items still fit their section
ADDRESS_CHARS = 200        # the address fact's fixed size: it comes before the notes and is counted, so the notes never cut it
MAX_TOKENS_WITH_NAMES = 1900   # the whole pack of a shop with names in its own lists: they get only what is above the pack it had without them, so no note, answer or item is ever lost to a name
RULES_ROOM = 450           # kept for the owner's own rules in the notes (never say, hand over, discounts, orders and payment, wholesale, tone) before the catalogue, the list items and the questions take theirs; the whole pack stays MAX_TOKENS
PRICE_ROWS_READ = 40        # exact prices, and ranges, the database sends at most (public.phone_fact_pack)
RANGE_LINE_TOKENS = 120    # one line that names several rows with the same range is at most about this long; more names go on the next line
SOLD_MAX = 5              # sold properties named in the pack
BUDGET = {"categories": 200, "prices": 500, "catalogue": 350, "items": 250, "faq": 350, "names": 400}   # tokens per section; the notes get what is left
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
STOCK = {"in_stock": "in stock", "few_left": "only a few left", "made_to_order": "made to order"}
PERIODS = {"one_time": "", "per_month": " per month", "per_year": " per year", "per_hour": " per hour", "per_day": " per day", "per_unit": " per unit"}   # a from-price is never in the pack
STOCK = {"in_stock": "in stock", "few_left": "only a few left", "made_to_order": "made to order", "out_of_stock": "out of stock"}
UNITS = {"piece": "piece", "metre": "metre", "meter": "metre", "kg": "kg", "set": "set", "dozen": "dozen", "pair": "pair", "service": "service", "course": "course", "listing": "listing",
         "sq_ft": "square foot", "sq_m": "square metre", "cft": "cubic foot"}   # box, bag, tonne and truckload are said as they are
REMOVED = "(price: ask the price list)"
TEAM_TELLS = "(price: the team will share it)"   # the same on a call whose AI employee may not state a price

# a rupee amount in the words of an owner or of a model: a marker before or after the number
_NUM = r"\d(?:[\d,]*\d)?(?:\.\d+)?"   # (the comma of "14-2-120, RS Road" is not a part of the number)
_BEFORE = re.compile(r"(?:₹|\brs\.?|\binr\b|రూ\.?|रु\.?|ರೂ\.?)\s*(" + _NUM + r")", re.IGNORECASE)
_AFTER = re.compile(r"(" + _NUM + r")\s*(?:₹|/-|\brupees?\b|\brs\b|రూపాయ\w*|రూ\b|रुपय\w*|रुपए|रूपय\w*|रूपए|रु\b|ರೂಪಾಯಿ\w*)", re.IGNORECASE)


def amounts_paise(text: str) -> list[int]:
    """Every rupee amount written in a text (a marker before or after the digits), as integer paise."""
    found: list[int] = []
    for pattern in (_BEFORE, _AFTER):
        for m in pattern.finditer(text):
            raw = m.group(1).replace(",", "")
            whole, _, frac = raw.partition(".")
            if whole:
                found.append(int(whole) * 100 + int((frac + "00")[:2] or "0"))
    return found


def strip_amounts(text: str) -> str:
    """The text without any rupee amount (the owner's typed prices are not a source of an amount for a call)."""
    return _AFTER.sub(REMOVED, _BEFORE.sub(REMOVED, text))


def tokens(text: str) -> int:
    """A cheap estimate of the model tokens of a text (measured on Haiku with count_tokens, 28 Nov 2026): English about 2.6 characters a token in running text, Telugu about 1.1. Slightly high on purpose."""
    ascii_chars = sum(1 for c in text if c.isascii())
    return round(ascii_chars / 2.4 + (len(text) - ascii_chars) / 1.05) + 1


def rupees(paise: int) -> str:
    whole, frac = divmod(int(paise), 100)
    return f"Rs {whole:,}" + (f".{frac:02d}" if frac else "")


RANGE_NOTE = "Price ranges (each depends on the piece: say both amounts, never name one of them as the price; say each amount as digits with Rs, e.g. Rs 500 and Rs 1,00,000, in the caller's language):"


def rupees_in(paise: int) -> str:
    """Rupees with Indian grouping, as a shop writes them: 100000 rupees -> "Rs 1,00,000"; 1250 -> "Rs 1,250"."""
    whole, frac = divmod(int(paise), 100)
    digits = str(whole)
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        groups: list[str] = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        digits = ",".join([head, *groups, tail]) if head else ",".join([*groups, tail])
    return f"Rs {digits}" + (f".{frac:02d}" if frac else "")


@dataclass(frozen=True)
class FactPack:
    facts: tuple[dict[str, str], ...]     # {"kind": ..., "text": ...} for app.knowledge.prompt.facts_block
    allowed_paise: frozenset[int]         # the only amounts the assistant may say (the price-list rows in the pack)
    tokens: int                           # the estimated size of the pack
    allowed_percents: frozenset[str] = frozenset()   # the percent figures the owner wrote in the notes and the FAQ answers (app/percent_guard.py): the only ones a call may say when PERCENT_GUARD is on
    merged_names: int = 0                 # price rows named together with another one on a line (rows with the same range): lines + merged_names = the priced rows in the pack
    list_items: int = 0                   # items of the owner's own lists that this pack names in any of its lines
    shop_hours: ShopHours | None = None   # the saved opening hours, for the words a call says and the check on them (app/telephony/shop_hours.py); None: not known
    names: frozenset[str] = frozenset()   # the shop's own items (small letters), so a bare number beside one of them is read as its price (spoken_amounts.bare_paise)
    own_numbers: frozenset[int] = frozenset()   # the numbers in what the owner wrote (notes, answers, hours, address): never taken for an invented price
    priced_names: tuple[str, ...] = ()    # the items of the price lines, as the pack writes them, in its order

    @property
    def has_prices(self) -> bool:
        return bool(self.allowed_paise)


LONGEST_READ = 1000   # characters of one sentence the strict price reading looks at
_SENTENCE = re.compile(r"(?<=[.!?।])\s+")
_CUT_AMOUNT = re.compile(re.escape(REMOVED) + r"\s*(?:k\b|thousand|hundred|lakh|lac|crore|వేల|వంద|లక్ష(?!్)|కోటి|हजार|हज़ार|सौ|लाख|करोड़|ಸಾವಿರ|ನೂರು|ಲಕ್ಷ(?!್)|ಕೋಟಿ)", re.IGNORECASE)   # "Rs 15K" was cut to its "K"


def amounts_said(text: str, names: Collection[str] = ()) -> list[int]:
    """Every number of a text that can be heard as a price, in paise (UNKNOWN: one that cannot be worked out). The strict reading: every reader, as if a price had just been asked. `names`: the shop's own items, casefolded: "2 mutton curry" is so many of one."""
    from app.telephony.clock_words import without_half_hours, without_times

    if len(text) > LONGEST_READ:   # the readers' time grows with the square of the length (20,000 characters: seconds); such a line is treated as one that holds an amount
        return [UNKNOWN]
    timeless = without_times(without_half_hours(text, item_named=False, time_asked=False, price_before=True), price_asked=False, time_asked=False)
    return [*all_amounts_paise(timeless, price_context=True), *spoken_amounts.bare_paise(timeless, price_context=True), *spoken_amounts.possible_prices(timeless, asked=True, counts=True, names=names)]


def says_an_amount(text: str) -> bool:
    return bool(amounts_said(text))


def _without_amounts(text: str) -> str:
    """A note or an answered question without the sentences that hold an amount."""
    head, answer, rest = text.partition(" Answer: ")
    if answer:
        kept = _without_amounts(rest)
        return "" if says_an_amount(head) else f"{head}{answer}{kept or TEAM_TELLS}"
    return " ".join(s for s in _SENTENCE.split(text) if not _CUT_AMOUNT.search(s) and not says_an_amount(s.replace(REMOVED, " ")))


def without_prices(pack: FactPack) -> FactPack:
    """The pack of a call whose AI employee may not state a price (owner's switch, 25 Dec 2026): the priced items by name only, no amount in any line, and no amount the voice may say. Also not one the owner typed in a note or an
    answer: a bare number there ("consultation 400") is no longer a known number, so the voice's check stops it as a price."""
    facts: list[dict[str, str]] = []
    if names := list(dict.fromkeys(shown for n in pack.priced_names if (shown := list_name(n)))):
        facts.append({"kind": "names", "text": f"The business offers {TEAM_TELLS}: {'; '.join(names)}."})
    for fact in pack.facts:
        kind, text = fact["kind"], fact["text"]
        if kind == "price":
            continue
        if kind == "names":
            text = _OF_RANGE.sub("", NAMES_NOTE if text.startswith(_RANGED_NOTE) else text)
        if kind in ("notes", "faq"):   # "Consultation fee 400." has no rupee mark: the whole sentence goes
            text = _without_amounts(text)
            if not text:
                continue
        if kind not in ("address", "hours"):   # ("RS Road 12" is no amount)
            text = strip_amounts(text).replace(REMOVED, TEAM_TELLS)
        facts.append({**fact, "text": text})
    own = spoken_amounts.numbers_in("\n".join(f["text"] for f in facts if f["kind"] in ("address", "hours", "order")))
    return replace(pack, facts=tuple(facts), allowed_paise=frozenset(), tokens=sum(tokens(f["text"]) for f in facts), own_numbers=own)


def _clock(minute: int) -> str:
    return f"{minute // 60}:{minute % 60:02d}"


_WEEK_KEYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")   # store_settings.weekly_hours, Monday first like DAYS


def _minute_of(clock: Any) -> int | None:
    """"09:00" -> 540; "24:00" -> 1440; anything else None."""
    if not isinstance(clock, str) or len(clock) != 5 or clock[2] != ":" or not (clock[:2] + clock[3:]).isdigit():
        return None
    minute = int(clock[:2]) * 60 + int(clock[3:])
    return minute if 0 <= minute <= 1440 else None


def _weekly_hours(week: Any, now: datetime, holidays: tuple[str, ...]) -> list[str]:
    """The shop's own opening hours (store_settings.weekly_hours, 22 Dec 2026): seven days, each null (closed) or {open, close}. Days with the same hours are said together; a day with no valid hours is closed."""
    if not isinstance(week, dict):
        return []
    spans: list[tuple[int, int] | None] = []
    for key in _WEEK_KEYS:
        day = week.get(key)
        start = _minute_of(day.get("open")) if isinstance(day, dict) else None
        end = _minute_of(day.get("close")) if isinstance(day, dict) else None
        spans.append((start, end) if start is not None and end is not None and start < end else None)
    if not any(spans):
        return []
    groups: list[tuple[int, int, tuple[int, int]]] = []   # (first day index, last day index, span), consecutive days with the same hours
    for i, span in enumerate(spans):
        if span is None:
            continue
        if groups and groups[-1][1] == i - 1 and groups[-1][2] == span:
            groups[-1] = (groups[-1][0], i, span)
        else:
            groups.append((i, i, span))
    parts = []
    for first, last, (start, end) in groups:
        days = DAYS[first] if first == last else f"{DAYS[first]} and {DAYS[last]}" if last == first + 1 else f"{DAYS[first]} to {DAYS[last]}"
        parts.append(f"{days}, {_clock(start)} to {_clock(end)}")
    closed = [DAYS[i] for i, span in enumerate(spans) if span is None]
    local = now.astimezone(IST)
    minute = local.hour * 60 + local.minute
    today = spans[local.isoweekday() - 1]
    today_closed = local.date().isoformat() in holidays
    is_open = today is not None and today[0] <= minute < today[1] and not today_closed
    return [f"Business hours (India time): {'; '.join(parts)}" + (f"; closed on {', '.join(closed)}" if closed else "") + f". Right now it is {DAYS[local.isoweekday() - 1]} {_clock(minute)}, so the business is {'OPEN' if is_open else 'CLOSED'}"
            + (" (today is a holiday)" if today_closed else "") + "; if it is closed, say the team will answer when it opens."]


# the shop saved no opening hours (or none that can be read): said as not known, never guessed. The outgoing calling hours (assistant_settings) are when WE may call, not when the shop is open
HOURS_UNKNOWN = ("Opening hours: NOT KNOWN. Unless the owner's own words here say them, say you do not have the timings and offer that the shop calls back with them. "
                 "Never guess the hours, and never say the shop is open or closed now.")


def _hours(raw: Any, now: datetime, holidays: tuple[str, ...] = ()) -> list[str]:
    """The shop's OWN saved hours (migration 20261231998650), and nothing else: the old keys beside them (days, from_minute, to_minute) are the outgoing calling hours and are never read here."""
    return (_weekly_hours(raw.get("weekly"), now, holidays) if isinstance(raw, dict) else []) or [HOURS_UNKNOWN]


def catalogue_words(row: dict[str, Any]) -> tuple[str, list[str]]:
    """The fabric and the colours a customer may hear. "other" says nothing, and "multi" is also what an import without a colour column wrote (the two cannot be told apart): both count as not known."""
    fabric = str(row.get("fabric") or "")
    return "" if fabric == "other" else fabric.replace("_", " "), [str(c) for c in row.get("colours") or [] if str(c) != "multi"]


def _about_product(row: dict[str, Any], day: date) -> str:
    """The owner's own words about an item with photos, short enough for one line; an amount in them is taken out (a price has its own line) and an end that is over is marked."""
    text = " ".join(strip_amounts(str(row.get("description") or "")).split())
    if len(text) > ABOUT_CHARS:
        text = text[:ABOUT_CHARS].rsplit(" ", 1)[0].rstrip(" ,;:.") + " ..."
    return past_dates.marked(text, day) if text else ""


def address_fact(place: Any) -> str | None:
    """The shop's street address as a fact a call may say, with the words to search on Google Maps ("<name>, <town>"). Never a link: the pack never holds one, and anything that looks like one is dropped."""
    if not isinstance(place, dict):
        return None

    def part(key: str, limit: int) -> str:
        value = " ".join(strip_amounts(str(place.get(key) or "")).split())[:limit].strip(" ,")
        return "" if re.search(r"https?:|www\.|://|\.(com|in|gl|co)\b", value, re.IGNORECASE) else value

    line, area, town, name = part("address_line", 160), part("area", 80), part("town", 80), part("name", 120)
    shown = ", ".join(dict.fromkeys(x for x in (line, area, town) if x))[:ADDRESS_CHARS]
    if not shown:
        return None
    search = f"say to search '{name}, {town}' on Google Maps" if name and town else "say to search our name and town on Google Maps"
    return f"Address: {shown}. If asked how to find us, give this address and {search}; never read out a link."


# a list row that stands for everything ("Sarees, all collections"): whole words only ("सब" is not "सब्ज़ी")
_ALL_WORDS = frozenset({"all", "everything", "అన్ని", "అన్నీ", "మొత్తం", "सभी", "सब", "सारे", "सारी", "ಎಲ್ಲಾ", "ಎಲ್ಲ"})


def _covers_all(name: str) -> bool:
    return any(word in _ALL_WORDS for word in re.split(r"[\s,;:()/&-]+", name.casefold()))


def _range_rows(raw: dict[str, Any]) -> list[tuple[str, str | None, int, int | None]]:
    """The accepted range rows as (the name as typed, the name a call may say, from, up to). A count typed into the name ("- about 100 pieces") is never said (owner's rule, 29 Dec 2026,
    app/stock_words.py); a name whose count cannot be cut cleanly is not said at all (None)."""
    out: list[tuple[str, str | None, int, int | None]] = []
    for row in raw.get("price_ranges") or []:
        try:
            low = int(row["from_paise"])
            high = None if row.get("up_to_paise") is None else int(row["up_to_paise"])   # None: a row with no up-to value in a list that has the up-to column
            typed = " ".join(str(row["name"]).split())[:80]
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
        if typed and low > 0 and (high is None or high >= low):
            out.append((typed, stock_words.cut(typed, True), low, high))
    return out


def range_keys(raw: dict[str, Any], said: Collection[str] | None = None) -> set[str]:
    """The keys of the range rows, as typed AND as said, so that a list's own names (as typed) are compared with what the range lines said (as cut). `said`: only the rows whose said name is in it."""
    return {k for typed, name, _, _ in _range_rows(raw) if said is None or (name is not None and _name_key(name) in said) for k in (_name_key(typed), *((_name_key(name),) if name else ()))}


def range_groups(raw: dict[str, Any]) -> list[tuple[list[str], int, int | None]]:
    """The accepted range rows as (names, from, up to), rows with exactly the same range together; the one that covers everything comes first, else the owner's order. `up to` None: a "from" with no top."""
    groups: dict[tuple[int, int | None], list[str]] = {}
    for _, name, low, high in _range_rows(raw):
        if not name:
            continue
        names = groups.setdefault((low, high), [])
        if name not in names:
            names.append(name)
    out = [(sorted(names, key=lambda n: not _covers_all(n)), low, high) for (low, high), names in groups.items()]   # (a stable sort: the others keep their order)
    return sorted(out, key=lambda g: not _covers_all(g[0][0]))


def _range_lines(raw: dict[str, Any], room: int) -> list[tuple[str, tuple[int, ...], int]]:
    """The range lines that fit in `room` tokens: (the line, its amounts, how many rows it names). A line that is too long for the room loses its last names, never an amount."""
    out: list[tuple[str, tuple[int, ...], int]] = []
    used = 0
    for names, low, high in range_groups(raw):
        span = f"from {rupees_in(low)}" + ("" if high is None else f" up to {rupees_in(high)}")
        amounts = (low,) if high is None else (low, high)
        rest = names
        while rest:
            line, count = "", 0
            for n in range(1, len(rest) + 1):
                longer = f"{'; '.join(rest[:n])}: {'each ' if n > 1 else ''}{span}"
                if used + tokens(longer) > room or (n > 1 and tokens(longer) > RANGE_LINE_TOKENS):
                    break
                line, count = longer, n
            if not count:
                return out   # no room for another name
            out.append((line, amounts, count))
            used += tokens(line)
            rest = rest[count:]
    return out


# ---- the owner's rules in the notes (23 Dec 2026). A heading is a "## ..." line (the buttons of "About my business" write "## <label>" in the app's language, apps/web/i18n/strings/app.json, ctx.sec.*; notes made from
# a document use the titles of app/assistant_context/service.py), a short line in CAPITALS, a short line that ends with a colon, or a short line that holds nothing but the words of a heading. What it is about is found by meaning:
OTHER = 9   # a heading that is not a rule
_RULES: tuple[tuple[int, str], ...] = (   # in the order they are chosen; a heading with several of them ("ORDERS, DELIVERY, PAYMENT") takes the first. Joiners (ZWNJ) are taken out before matching.
    (0, r"never\b|(?:do not|don'?t|must not|not to) (?:say|promise|tell)\b|చెప్పకూడ|చెప్పొద్ద|చెప్పవద్ద|మాట ఇవ్వ|न कहें|न कहना|नहीं कह|मत कह|न वादा|वादा न|ಹೇಳಬೇಡ|ಹೇಳಬಾರದು|ಭರವಸೆ"),
    (1, r"hand(?:ing)?[ -]?over\b|call (?:me|(?:the )?owner)\b|అప్పగించ|యజమానికి కాల్|ఓనర్కి కాల్|सौंप|मालिक को कॉल|ಒಪ್ಪಿಸ|ಮಾಲೀಕರಿಗೆ ಕಾಲ್"),
    (2, r"discounts?\b|డిస్కౌంట్|తగ్గింపు|छूट|डिस्काउंट|ರಿಯಾಯಿತಿ|ಡಿಸ್ಕೌಂಟ್"),
    (3, r"orders?\b|delivery\b|payments?\b|ఆర్డర్|డెలివరీ|పేమెంట్|చెల్లింపు|ऑर्डर|आर्डर|डिलीवरी|डिलिवरी|पेमेंट|भुगतान|ಆರ್ಡರ್|ಡೆಲಿವರಿ|ಪಾವತಿ|ಪೇಮೆಂಟ್"),
    (4, r"wholesale(?:rs?)?\b|హోల్సేల్|టోకు|होलसेल|थोक|ಹೋಲ್ಸೇಲ್|ಸಗಟು"),
    (5, r"tone\b|టోన్|మాట తీరు|మాట్లాడే తీరు|टोन|बोलने का ढंग|लहज|ಟೋನ್|ಮಾತಿನ ಧಾಟಿ|ಮಾತಿನ ಶೈಲಿ"),
)
_START = r"(?:(?<=[\s,:;/&(-])|^)"   # at the start of a word ("टोन" is not in "स्टोन")
_RULE_WORDS = tuple((kind, re.compile(_START + "(?:" + words + r")[^\s,:;/&)]*", re.IGNORECASE)) for kind, words in _RULES)
_OTHER_WORDS = re.compile(_START + r"(?:shop|address|location|where|parking|timings?|hours|holidays?|what we (?:sell|do)|products?|prices?|always say|about|questions?|faqs?|returns?|exchange)\b", re.IGNORECASE)
OTHER_LABELS = frozenset({"what we sell", "prices", "prices and ranges", "timings", "always say", "what to always say", "common questions", "questions customers ask", "other",
                          "ధరలు", "సమయాలు", "ఎప్పుడూ చెప్పాలి", "తరచు అడిగే ప్రశ్నలు", "మేము ఏమి అమ్ముతాం", "ఇతరాలు", "दाम", "समय", "हमेशा कहें", "आम सवाल", "हम क्या बेचते हैं", "अन्य",
                          "ಬೆಲೆಗಳು", "ಸಮಯಗಳು", "ಯಾವಾಗಲೂ ಹೇಳಿ", "ಸಾಮಾನ್ಯ ಪ್ರಶ್ನೆಗಳು", "ನಾವು ಏನು ಮಾರುತ್ತೇವೆ", "ಇತರೆ"})
# the only other words a bare heading line may hold ("When to hand over to me"); with any other word it is a sentence ("Discounts only for weddings")
_FILLERS = frozenset("and or to the a me us owner when what not do never say promise for of my our rules about how areas charges terms & "
                     "ఎప్పుడూ ఎప్పుడు నాకు యజమానికి ఓనర్కి మరియు कभी कब मुझे मालिक को और है न करें ಎಂದಿಗೂ ಯಾವಾಗ ನನಗೆ ಮಾಲೀಕರಿಗೆ ಮತ್ತು ನೀಡಬೇಡಿ".split())
HEADING_CHARS = 60
HASH, CAPITALS, COLON, BARE = 3, 2, 1, 0   # how clearly a line is a heading


def _in_capitals(line: str) -> bool:
    return sum(c.isupper() for c in line) >= 4 and not any(c.islower() for c in line)


def _heading(line: str, capitals: bool = True) -> tuple[int, int] | None:
    """(what the heading is about: 0 to 5 a rule of the owner, OTHER; how clearly it is one), or None for a line of text. `capitals` False: capitals say nothing in these notes."""
    text = line.replace("\u200c", "").replace("\u200d", "").replace("’", "'")
    label = text.strip("#*: ").casefold()
    rule = next((kind for kind, words in _RULE_WORDS if words.search(label)), None)
    known = rule if rule is not None else OTHER if label in OTHER_LABELS or _OTHER_WORDS.search(label) else None
    if line.startswith("#"):
        return (known if known is not None else OTHER), HASH
    if len(text) > HEADING_CHARS or text.endswith((".", "!", "?", ";", ",", "।")) or re.match(r"[-•–*]\s", text):
        return None
    if capitals and _in_capitals(text):   # an unknown one is a heading too, but "UPI, GPAY" and "10 AM TO 8 PM" are text
        return (known, CAPITALS) if known is not None else None if re.search(r"[,/&\d]", text) else (OTHER, CAPITALS)
    if known is None:
        return None
    if text.endswith(":") and len(text.split()) <= 7:
        return known, COLON
    if label in OTHER_LABELS:
        return OTHER, BARE
    for _, words in _RULE_WORDS:
        label = words.sub(" ", label)
    return (known, BARE) if rule is not None and all(word in _FILLERS for word in re.split(r"[\s,/]+", label) if word) else None


def is_heading(line: str) -> bool:
    return _heading(line) is not None


def _may_be_told(*texts: str) -> bool:
    """A school's own words: a line (or a question with its answer) that holds an amount goes to a call only when it is a general fee, never one child's (app/assistant_context/rules.general_fee)."""
    from app.assistant_context.rules import general_fee, one_childs

    if any(says_an_amount(t) for t in texts):
        return general_fee(*texts)
    # a bare number is not read as an amount ("Ravi class 5 5000"), but beside one child's name it is
    return not (any(re.search(r"\d{3}|\d,\d", t) for t in texts) and one_childs("\n".join(texts)) == "dues")


def note_lines(notes: str, *, own_fees: bool = False) -> list[str]:
    """The owner's notes as a call reads them: the typed amounts out (not a school's own fees), one line each, no blank lines."""
    return [" ".join(line.split()) for line in (notes if own_fees else strip_amounts(notes)).splitlines() if line.strip() and (not own_fees or _may_be_told(line))]


def _rule_sections(lines: list[str]) -> list[list[int]]:
    """The sections of the owner's rules, the most important first, each as the places of its lines (its heading first)."""
    capitals = 2 * sum(map(_in_capitals, lines)) <= len(lines)   # notes written in capitals throughout: a line in capitals is no sign of a heading
    out: list[tuple[int, list[int]]] = []
    now, clear, just_opened = OTHER, BARE, False
    for i, line in enumerate(lines):
        found = _heading(line, capitals)
        if found is not None and found[1] != HASH:
            kind, how = found
            # what stands in a list is not a heading: nothing under it; "Discounts" right under "Never say"; a less clear one inside a rule ("Discounts:" under "NEVER SAY")
            if i == len(lines) - 1 or (just_opened and (how == BARE or now == 0)) or (now != OTHER and how < clear):
                found = None
        just_opened = found is not None
        if found is not None:
            now, clear = found
            if now != OTHER:
                out.append((now, []))
        if now != OTHER:
            out[-1][1].append(i)
    return [section for _, section in sorted(out, key=lambda s: s[0]) if len(section) > 1]   # (a heading with nothing under it is not a rule)


def _take_notes(lines: list[str], budget: int) -> list[str]:
    """The notes that fit, in the owner's order. The rules are chosen first, then the other lines from the top until one does not fit: without a rules heading exactly `_take`. A rule line that is too long is left out and the
    next one is tried; a rule never stays without its heading, because under another heading it could mean something else.
    After the rules come the answers the shop gave to a customer's question ("- Q: ... A: ...", app/not_answered/questions.py): somebody asked for exactly these. Notes without such a line are read as before."""
    kept: set[int] = set()
    used = 0
    rules = _rule_sections(lines)
    for head, *body in rules:
        cost_head = tokens(lines[head])
        for i in body:
            cost = tokens(lines[i]) + (0 if head in kept else cost_head)
            if used + cost <= budget:
                kept |= {head, i}
                used += cost
    in_rules = {i for section in rules for i in section}
    for i, line in enumerate(lines):
        if i not in in_rules and is_answer(line) and used + tokens(line) <= budget:
            kept.add(i)
            used += tokens(line)
    for i, line in enumerate(lines):
        if i in in_rules or i in kept or is_answer(line):
            continue
        if used + tokens(line) > budget:
            break
        kept.add(i)
        used += tokens(line)
    return [lines[i] for i in sorted(kept)]


def _take(lines: list[str], budget: int) -> list[str]:
    out: list[str] = []
    used = 0
    for line in lines:
        cost = tokens(line)
        if used + cost > budget:
            break
        out.append(line)
        used += cost
    return out


def _sold(raw: dict[str, Any]) -> list[str]:
    """The names to call sold, at most SOLD_MAX. A name that is also for sale is left out: "already sold" would be wrong for the other one."""
    here = [r for key in ("prices", "price_ranges", "catalogue") for r in raw.get(key) or [] if isinstance(r, dict) and r.get("stock") != "out_of_stock"]
    for_sale = {" ".join(str(r.get("name") or "").split()).casefold() for r in here}
    names: dict[str, str] = {}
    for n in raw.get("sold") or []:
        key = " ".join(str(n).split()).casefold()
        said = " ".join(strip_amounts(str(n)).split())[:80]
        if said and key not in for_sale:
            names.setdefault(key, said)
    return list(names.values())[:SOLD_MAX]


NAMES_NOTE = "Also offered, price and stock NOT known: say it is offered, never a price, a count or \"in stock\"; the owner confirms. Not named here is not \"we don't have it\":"
# the same when a list has a range for everything of its own ("Sarees, all collections"): "never a price" would contradict it. That list's line names the range, so no other list borrows it
NAMES_NOTE_RANGE = ("Also offered, stock NOT known: say it is offered, never a count or \"in stock\"; the owner confirms. Never a price, except where the line names a range above: then only that range, {amounts}, and say it depends on the choice. "
                    "Not named here is not \"we don't have it\":")
_RANGED_NOTE = NAMES_NOTE_RANGE.split("{", 1)[0]
_OF_RANGE = re.compile(r' \(price: only the range of ".*?"\)(?=: )')   # (written by _name_lines)

# what was true only on the day it was typed into a name: a call never hears it. A count at the START of a name ("6 pcs set", "2 pieces suit") is what the thing is and stays, as does "Set of 6 pieces" and "out of stock"
_ABOUT = r"(?:(?:about|approx\.?|approximately|around|nearly|only|just|total|qty|quantity|సుమారు|దాదాపు|కేవలం|मात्र|केवल|सिर्फ|लगभग|करीब|ಸುಮಾರು|ಕೇವಲ)\s*(?:[:=-]\s*)?|~\s*)"   # (never two \s* side by side in these: a repeated group with them takes seconds)
_N = r"(?<![\w.,-])\d[\d,]*\s*(?:\+\s*)?"
_THERE = r"(?:in stock|left|remaining|available|ready|there|మిగిలాయి|మిగిలి ఉన్నాయి|ఉన్నాయి|ఉన్నాయ్|ఉంది|बचे हैं|बची हैं|बचे|बची|बाकी|उपलब्ध|हैं|ಉಳಿದಿವೆ|ಇವೆ|ಇದೆ)(?!\w)"
_THINGS = (r"(?:(?:pieces|pcs|nos|units|sarees|saris|blouses|dresses|items|suits|kurtis|lehengas)\b\.?|పీసులు|పీస్\u200c?లు|పీసెస్|ముక్కలు|చీరలు|బ్లౌజులు|బ్లౌజ్\u200c?లు|पीस(?!\w)|पीसेज|नग(?!\w)|साड़ियाँ|साड़ियां|साड़ियाँ|साड़ियां|"
           r"ಪೀಸ್\u200c?ಗಳು|ಪೀಸಸ್|ಪೀಸ್(?![\u0c80-\u0cff])|ಸೀರೆಗಳು)")   # (ಪೀಸ್ alone after ಪೀಸ್ಗಳು: the longer word first)
_LEFT = re.compile(_ABOUT + "*" + _N + r"(?:[^\s\d()\[\],;]+\s+){0,2}?" + _THERE, re.IGNORECASE)   # "only 2 left", "20 sarees left"
_COUNTED = re.compile(r"(?<!of )(?<!of)" + _ABOUT + "*" + _N + _THINGS + r"(?!\s*(?:set|suit|combo|pack|సెట్|కాంబో|सेट|कॉम्बो|ಸೆಟ್))", re.IGNORECASE)
_STOCK = re.compile(r"(?<!out of )(?<!not )(?<!no )(?:\b(?:in stock|ready stock|stock available|stock ready|available(?: now)?|stock\s*(?:[:=-]\s*)?\d[\d,]*)\b|(?:రెడీ )?స్టాక్\u200c?(?:లో)? ?(?:ఉంది|ఉన్నాయి)|(?:रेडी )?स्टॉक (?:में )?(?:है|हैं|उपलब्ध)|ಸ್ಟಾಕ್\u200c?(?:ನಲ್ಲಿ)? ?(?:ಇದೆ|ಇವೆ))", re.IGNORECASE)
# an amount without a rupee mark: "@ 4500", "5k", and a bare number of 4 to 6 digits at the end. "22k gold" is what the thing is
_BARE_AMOUNT = re.compile(r"@\s*\d[\d,.]*\s*k?\b|(?<![\w.])\d+(?:\.\d+)?\s?k\b(?!\s*(?:gold|silver|plated|kt|బంగారం|గోల్డ్|सोना|गोल्ड|ಚಿನ್ನ|ಗೋಲ್ಡ್))|(?<![\w.,/-])(?:\d{4,6}|\d{1,2},\d{3}|\d,\d{2},\d{3})(?:\s*only)?(?=\s*[)\]]?\s*$)", re.IGNORECASE)


def _name_key(name: Any) -> str:
    return " ".join(str(name).split())[:80].casefold()


def list_name(name: Any) -> str:
    """The name of a list item as a call may say it when neither its price nor its stock is known: no amount, no count and no "in stock"."""
    text = strip_amounts(" ".join(str(name).split())).replace(REMOVED, " ")
    for words in (_BARE_AMOUNT, _LEFT, _STOCK):
        text = words.sub(" ", text)
    text = " ".join(text.split())
    text = _COUNTED.sub(lambda m: m.group(0) if not text[:m.start()].strip(" ([,;:-") else " ", text)
    text = re.sub(r"[(\[][\s,;:-]*[)\]]", " ", text)
    return " ".join(text.split())[:80].strip(" ,;:-@")


def _list_names(raw: dict[str, Any]) -> list[tuple[str, int, list[str]]]:
    """(list, how many items it has, their names) from the database's key list_names (migration 20261231998809); an older database has no such key."""
    out: list[tuple[str, int, list[str]]] = []
    for row in raw.get("list_names") or []:
        if not isinstance(row, dict) or not isinstance(row.get("names"), list):
            continue
        names = [str(n) for n in row["names"] if isinstance(n, str) and n.strip()]
        total = row.get("total")
        if names:
            out.append((list_name(row.get("list") or "") or "Items", max(total if isinstance(total, int) else 0, len(names)), names))
    return out


def _kind_word(raw: Any) -> str:
    """One of the shop's own categories as a call may say it: no amount in it."""
    return list_name(raw)[:60].strip() if isinstance(raw, str) else ""


def _kinds(raw: dict[str, Any]) -> list[tuple[str, list[str]]]:
    """(category, a few names of what is in it) from the database's key categories (migration 20261231998866), in the shop's order; an older database, or a shop without categories, has no such key."""
    out: list[tuple[str, list[str]]] = []
    for row in raw.get("categories") or []:
        kind = _kind_word(row.get("name")) if isinstance(row, dict) else ""
        if kind:
            out.append((kind, [shown for n in row.get("names") or [] if isinstance(n, str) and (shown := list_name(n)[:80])]))
    return out


def _kinds_line(kinds: list[str], room: int) -> str:
    """The categories in one line, as many as fit; never how many there are."""
    line = ""
    for n in range(1, len(kinds) + 1):
        longer = f"Kinds of things the business has: {'; '.join(kinds[:n])}" + ("" if n == len(kinds) else "; and others") + "."
        if tokens(longer) > room:
            break
        line = longer
    return line


def _names_line(title: str, names: list[str], more: int) -> str:
    return f"{title}: {'; '.join(names)}" + (f"; and {more} more not named here" if more else "") if names else f"{title}: {more} items not named here"


# ---- does a list row stand for its WHOLE list ("Sarees, all collections")? Its range is then the price of the list's other names, so this is strict: anything not understood means no.
_JOINERS = frozenset("and & of our the in kinds kind మా మరియు రకాల हमारे हमारी हमारा और की के का तरह ನಮ್ಮ ಮತ್ತು".split())
# a remark that only says what THE price depends on: the price word first ("silk price depends ..." is the price of one kind, "delivery cost ..." another price), in English with the "depends" word right after it.
# Whole words: "ధర" also begins "ధర్మవరం"
_PRICE_DEPENDS = re.compile(r"(?:the )?(?:price|rate|cost)s? (?:depend(?:s|ing)?|var(?:y|ies)|differs?|changes?|according)\b"
                            r"|(?:prices?|rates?|ధర|ధరలు|రేటు|రేట్లు|రేట్|दाम|कीमत|कीमतें|रेट|ಬೆಲೆ|ಬೆಲೆಗಳು|ದರ|ದರಗಳು|ರೇಟ್) .*(?:ఆధార|బట్టి|మారుతు|निर्भर|हिसाब|अनुसार|ಅವಲಂಬ|ಅನುಗುಣ|ಮೇಲೆ)", re.IGNORECASE)
_LIMITS_WORD = re.compile(r"\b(?:only|except|excluding|without|not|no|but|other than)\b|\d|మాత్రమే|తప్ప|కాకుండా|లేకుండా|सिर्फ|केवल|मात्र|छोड़|अलावा|बिना|ಮಾತ್ರ|ಹೊರತು|ಬಿಟ್ಟು|ಇಲ್ಲದೆ", re.IGNORECASE)


def _stem(word: str) -> str:
    """One form for the singular and the plural of a word ("sarees", "చీరలు", "साड़ियाँ", "ಸೀರೆಗಳು")."""
    if word.isascii():
        return word[:-3] + "y" if word.endswith("ies") else word[:-2] if word.endswith(("sses", "shes", "ches", "xes")) else word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word
    for plural, single in (("ಗಳು", ""), ("లు", ""), ("ियाँ", "ी"), ("ियां", "ी"), ("ें", "")):
        if word.endswith(plural) and len(word) > len(plural) + 1:
            return word[: -len(plural)] + single
    return word


def _words(text: str) -> list[str]:
    plain = unicodedata.normalize("NFC", text.casefold()).replace("\u200c", "").replace("\u200d", "")
    return [w for w in re.split(r"[\s,;:/&.-]+", plain) if w]


_GENERAL_WORDS = frozenset(_stem(w) for w in _words(
    "collections items products varieties types models designs కలెక్షన్లు కలెక్షన్స్ కలెక్షన్ ఐటమ్స్ ఐటెమ్స్ ఐటమ్ ఐటెమ్ వస్తువులు రకాలు వెరైటీలు వెరైటీస్ మోడల్స్ మోడళ్లు డిజైన్లు డిజైన్స్ ప్రొడక్ట్స్ "
    "कलेक्शन कलेक्शंस आइटम आइटम्स प्रोडक्ट प्रोडक्ट्स सामान किस्में प्रकार वैरायटी मॉडल डिज़ाइन डिजाइन ಕಲೆಕ್ಷನ್‌ಗಳು ಕಲೆಕ್ಷನ್ ಕಲೆಕ್ಷನ್ಸ್ ಐಟಮ್ ಐಟಮ್ಸ್ ಐಟಂಗಳು ವಸ್ತುಗಳು ಉತ್ಪನ್ನಗಳು ವಿಧಗಳು ಬಗೆಗಳು ವೆರೈಟಿ ಮಾಡೆಲ್‌ಗಳು ಡಿಸೈನ್‌ಗಳು ಡಿಸೈನ್ಸ್"))
_ALL_PLAIN = frozenset(w for a in _ALL_WORDS for w in _words(a))


def covers_list(name: str, title: str) -> str | None:
    """The name of a row that stands for its whole list, without a remark that only says what the price depends on ("... - price depends on design, colour"); None when it does not, or when that is not certain.
    Beside the "all" word only the list's own title (all its words) or a general word ("collections", "items") may stand: "Soft silk, all colours", "All-over zari saree" and "All (Cotton)" are one kind, not the list."""
    head = " ".join(str(name).split())[:200].replace("()", "").strip()
    cut = re.search(r"\s[-–—]\s|[(\[]", head)
    if cut:
        remark = head[cut.start():].strip()
        head = head[:cut.start()].strip(" ,;")
        if remark[0] in "([":
            if remark[-1] not in ")]":
                return None
            remark = remark[1:-1]
        else:
            remark = remark[1:]
        if re.search(r"\s[-–—]\s|[()\[\];]", remark) or _LIMITS_WORD.search(remark) or not _PRICE_DEPENDS.match(remark.strip()):
            return None
    words = _words(head)
    rest = {_stem(w) for w in words if w not in _ALL_PLAIN and w not in _JOINERS}
    of_title = {_stem(w) for w in _words(title) if w not in _JOINERS}
    named = rest - _GENERAL_WORDS
    if not any(w in _ALL_PLAIN for w in words) or (named and named != of_title - _GENERAL_WORDS):
        return None
    return head


def _own_range(raw: dict[str, Any], lists: list[tuple[str, int, list[str]]], said: set[str]) -> list[tuple[str, bool] | None]:
    """For each list the one row whose range is the price of all of it, as (its name, has a top amount), only when this pack says that range and no second row, here or in another list, could be meant."""
    tops: dict[str, list[bool]] = {}
    for row in raw.get("price_ranges") or []:
        if isinstance(row, dict) and row.get("name"):
            tops.setdefault(_name_key(row["name"]), []).append(row.get("up_to_paise") is not None)
    if any(len(raw.get(key) or []) >= PRICE_ROWS_READ for key in ("prices", "price_ranges")):
        return [None] * len(lists)   # there may be more prices than the database sent: an item could have one of its own that is not known here
    of_list: list[tuple[str, bool] | None] = []
    heads: list[str] = []
    for title, _, names in lists:
        found = [(head, _name_key(n)) for n in names if (head := covers_list(n, title)) is not None]
        heads += [_name_key(head) for head, _ in found]
        ok = len(found) == 1 and found[0][1] in said and len(tops.get(found[0][1], [])) == 1
        of_list.append((found[0][0], tops[found[0][1]][0]) if ok else None)
    return [own if own is not None and heads.count(_name_key(own[0])) == 1 else None for own in of_list]


def _name_lines(lists: list[tuple[str, int, list[str]]], said: set[str], own: list[tuple[str, bool] | None], priced: set[str], room: int) -> tuple[list[str], int]:
    """One line a list with the names no other line of the pack says, and how many list items the pack names in all. The lists take turns, so a long one never pushes out a short one; what does not fit is counted.
    `own`: for each list the row whose range is the price of all of it (_own_range); its line names that row.
    `priced`: the names with a price of their own. One whose price line was cut is only counted on such a line: the range is not its price."""
    named = sum(1 for _, _, names in lists for n in names if _name_key(n) in said)
    left = [(title + (f" (price: only the range of \"{whole[0]}\")" if whole else ""), total - sum(1 for n in names if _name_key(n) in said),
             list(dict.fromkeys(shown for n in names if (key := _name_key(n)) not in said and not (whole and key in priced) and (shown := list_name(n))))) for (title, total, names), whole in zip(lists, own, strict=True)]
    ranged = [whole for whole, (_, total, _) in zip(own, left, strict=True) if whole and total > 0]
    note = NAMES_NOTE_RANGE.format(amounts="with both amounts" if all(top for _, top in ranged) else "as it is written") if ranged else NAMES_NOTE
    used = tokens(note)
    taken: list[int | None] = []   # None: not even the count of this list fits
    cost: list[int] = []
    for title, total, _ in left:
        c = tokens(_names_line(title, [], total)) if total > 0 else 0
        fits = total > 0 and used + c <= room
        taken.append(0 if fits else None)
        cost.append(c if fits else 0)
        used += cost[-1]
    going = [i for i, n in enumerate(taken) if n is not None]
    while going:
        for i in list(going):
            title, total, names = left[i]
            n = (taken[i] or 0) + 1
            c = tokens(_names_line(title, names[:n], total - n)) if n <= len(names) else 0
            if n > len(names) or used - cost[i] + c > room:
                going.remove(i)
                continue
            used += c - cost[i]
            taken[i], cost[i] = n, c
    lines = [_names_line(title, names[:n], total - n) for (title, total, names), n in zip(left, taken, strict=True) if n is not None]
    return ([note, *lines] if lines else []), named + sum(n or 0 for n in taken)


def build(raw: dict[str, Any] | None, *, now: datetime | None = None, own_fees: bool = False) -> FactPack:
    """The pack for one call. `raw` is the database function's answer (None or empty: no facts, nothing to say).
    `own_fees`: a school whose noted general fees may be told (not used yet: app/employees/apply.SCHOOL_TELLS_FEES). Every other business's amounts come from its price list only."""
    typed = str if own_fees else strip_amounts
    raw = raw if isinstance(raw, dict) else {}
    now = now or datetime.now(IST)
    facts: list[dict[str, str]] = []
    allowed: set[int] = set()
    holidays = tuple(str(h)[:10] for h in (raw.get("holidays") or []) if isinstance(h, str))
    hours_raw = raw.get("hours")
    shop_hours: dict[str, Any] = hours_raw if isinstance(hours_raw, dict) else {}
    if "weekly" in shop_hours:   # the days the shop closed on its own hours form (store_settings.closed_dates, migration 20261231998650) join the holidays: today and the next 60 days, as the holiday list is
        today = now.astimezone(IST).date()
        closed = [str(d)[:10] for d in (shop_hours.get("closed_dates") or []) if isinstance(d, str)]
        holidays = tuple(sorted(set(holidays) | {d for d in closed if today.isoformat() <= d <= (today + timedelta(days=60)).isoformat()}))
    kind_of_business = " ".join(strip_amounts(str(raw.get("business_type") or "")).split())[:60]   # what the business says it is when it chose Other (its own words)
    if kind_of_business:
        facts.append({"kind": "business", "text": f"What kind of business this is: {kind_of_business}."})
    address = address_fact(raw.get("place"))   # the shop's address and the name to search on Google Maps (migration 20261231998680); never a link, and never cut by the notes
    if address:
        facts.append({"kind": "address", "text": address})
    if "hours" in raw:   # (the database always sends the key; a pack without it is a test or an error, and says nothing)
        facts += [{"kind": "hours", "text": text} for text in _hours(raw["hours"], now, holidays)]
    if holidays:
        facts.append({"kind": "hours", "text": "The business is closed on these dates (holidays): " + ", ".join(holidays[:12]) + "."})
    if isinstance(raw.get("booking_fact"), dict) and raw["booking_fact"].get("text"):   # the owner's own booking page (app/calendar_in/links.py), only when they turned sharing on
        facts.append({"kind": "booking", "text": str(raw["booking_fact"]["text"])})
    if raw.get("orders"):   # the caller's own store orders (app/commerce/facts.py), only when the database function returned some
        from app.commerce.facts import order_facts

        order_lines, order_amounts = order_facts(raw["orders"])
        facts += order_lines
        allowed |= order_amounts
    sold = _sold(raw)   # properties the owner marked sold (migration 20261231998799): no price, only that they are gone
    if sold:
        facts.append({"kind": "sold", "text": f"No longer available, already sold: {'; '.join(sold)}. Say so if asked, and never give a price for them."})
    price_lines: list[tuple[str, int]] = []
    price_names: list[str] = []
    spoken: set[str] = set()   # the names this pack says with what it knows about them (as the database writes the names of the owner's lists)
    for row in raw.get("prices") or []:
        try:
            paise = int(row["paise"])
            name = " ".join(str(row["name"]).split())[:80]
            unit = UNITS.get(str(row.get("unit") or "piece"), str(row.get("unit") or "piece"))
            moq = int(row.get("moq") or 1)
            gst = int(row.get("tax_bps") or 0) / 100
        except (KeyError, TypeError, ValueError):
            continue
        label = " ".join(str(row.get("label") or "").split())[:40]
        period = PERIODS.get(str(row.get("period") or ""))
        if label and period is not None:   # a price column of one of the owner's lists: the item AND the column's name travel with the amount, so two prices of one item can never be swapped
            line = f"{name}, {label}: {rupees(paise)}{period}" + (" (the usual price: say this one when the caller does not say which)" if row.get("default") is True else "")
        elif row.get("tier") is True:   # a price-list rate for a bigger order: "from 50" is the quantity at which this rate starts, not a minimum order
            line = f"{name}: {rupees(paise)} per {unit}" + (f" when you buy {moq} or more" if moq > 1 else "")
        else:
            line = f"{name}: {rupees(paise)} per {unit}" + (f", minimum order {moq}" if moq > 1 else "") + (f", plus {gst:g}% GST" if gst else "")
        price_lines.append((line, paise))
        price_names.append(name)
    # the price section (review of 22 Dec 2026): exact prices keep room (up to half the section when there are ranges: what they need of it, 23 Dec 2026; all of it otherwise) so a range-heavy list never pushes out an exact price the guard needs; the range
    # instruction is said ONCE, before the ranges
    used = 0
    range_room = BUDGET["prices"] - min(BUDGET["prices"] // 2, sum(tokens(line) for line, _ in price_lines))
    range_lines = _range_lines(raw, range_room - tokens(RANGE_NOTE))   # both amounts of a range are allowed, never "the usual price" (migration 20261231998670); rows with the same range share a line
    if range_lines:
        facts.append({"kind": "price", "text": RANGE_NOTE})
        used += tokens(RANGE_NOTE)
        for line, amounts, _ in range_lines:
            facts.append({"kind": "price", "text": line})
            allowed.update(amounts)
            used += tokens(line)
    merged = sum(rows - 1 for _, _, rows in range_lines)
    spoken |= range_keys(raw, {_name_key(n) for n in [n for names, _, _ in range_groups(raw) for n in names][:sum(rows for _, _, rows in range_lines)]})   # (the lines take the names in this order; as typed and as said)
    in_price_lines = [n for names, _, _ in range_groups(raw) for n in names][:sum(rows for _, _, rows in range_lines)]
    for (line, paise), name in zip(price_lines, price_names, strict=True):
        if used + tokens(line) > BUDGET["prices"]:
            break
        facts.append({"kind": "price", "text": line})
        allowed.add(paise)
        spoken.add(_name_key(name))
        in_price_lines.append(name)
        used += tokens(line)
    day = now.astimezone(IST).date()   # an end that is over in the owner's own words is marked by code, before the budget is spent: the model does not compare dates reliably
    notes = [n if n.rstrip().endswith(":") else past_dates.marked(n, day) for n in note_lines(str(raw.get("notes") or ""), own_fees=own_fees)]
    rules_room = min(RULES_ROOM, sum(tokens(notes[i]) for i in {i for section in _rule_sections(notes) for i in section} | {i for i, line in enumerate(notes) if is_answer(line)}))   # (and the answers to customers' questions)

    def section_room(name: str) -> int:
        """The section's own budget, or what is left of the whole pack once the owner's rules have their room (0 kept when the notes have no rules heading: as before)."""
        return min(BUDGET[name], max(0, MAX_TOKENS - rules_room - sum(tokens(f["text"]) for f in facts))) if rules_room else BUDGET[name]

    priced = {_name_key(n) for n in price_names} | range_keys(raw)   # every name with a price or a range of its own, said above or cut for room (a range row as typed and as said)
    cat: list[str] = []
    cat_names: list[str] = []
    kinds = _kinds(raw)
    if kinds:   # the shop's own categories, all in one line and before the items: "do you have Kanchipuram?" is answered even when its items are not among the twenty newest
        facts += [{"kind": "category", "text": t} for t in _take([_kinds_line([k for k, _ in kinds], section_room("categories"))], section_room("categories")) if t]
    for row in raw.get("catalogue") or []:
        try:
            name = " ".join(str(row["name"]).split())[:80]
        except (KeyError, TypeError):
            continue
        fabric, known_colours = catalogue_words(row)
        colours = ", ".join(known_colours)
        occasions = ", ".join(str(o) for o in row.get("occasions") or [])
        about = _about_product(row, day) if row.get("kind") == "product" else ""
        said = [*([fabric] if fabric else []), *([f"colours {colours}"] if colours else []), *([f"for {occasions}"] if occasions else []), STOCK.get(str(row.get("stock")), "the team tells whether it is available")]
        kind_of = _kind_word(row.get("category"))
        cat.append(f"{name}{f' ({kind_of})' if kind_of else ''}: {', '.join(said)}." + ("" if _name_key(name) in priced else " (no price given)") + (f" About it: {about}" if about else ""))   # never beside a known price: the two lines read as a contradiction (24 Dec 2026)
        cat_names.append(name)
    cat = _take(cat, section_room("catalogue"))
    spoken |= {_name_key(n) for n in cat_names[:len(cat)]}
    facts += [{"kind": "catalogue", "text": t} for t in cat]
    more_kinds = [(f"{kind}: {'; '.join(rest)}", rest) for kind, of_it in kinds if (rest := [n for n in of_it if _name_key(n) not in spoken])]   # items no other line names, a few of each category
    kind_lines = _take([line for line, _ in more_kinds], section_room("categories"))
    kind_names = [n for _, rest in more_kinds[:len(kind_lines)] for n in rest]
    spoken |= {_name_key(n) for n in kind_names}
    facts += [{"kind": "category", "text": t} for t in kind_lines]
    item_lines: list[str] = []
    item_names: list[str] = []
    for row in raw.get("items") or []:   # an availability word and a short description of a list item: said as the list states them, nothing promised beyond
        try:
            name = " ".join(str(row["name"]).split())[:80]
        except (KeyError, TypeError):
            continue
        kind = " ".join(strip_amounts(str(row.get("category") or "")).split())[:40]   # the list's category word ("Blouses"): one word with the item, so the assistant can say what it is
        av = " ".join(strip_amounts(str(row.get("availability") or "")).split())[:60]
        desc = " ".join(strip_amounts(str(row.get("description") or "")).split())[:200]
        if kind or av or desc:
            item_lines.append(f"{name}" + (f" ({kind})" if kind else "") + (f": {av}" if av else "") + (f". {past_dates.marked(desc, day)}" if desc else ""))
            item_names.append(str(row["name"]) + (f" ({row['category']})" if row.get("category") is not None else ""))
    item_lines = _take(item_lines, section_room("items"))
    spoken |= {_name_key(n) for n in item_names[:len(item_lines)]}
    facts += [{"kind": "item", "text": t} for t in item_lines]
    faq = [f"Customers ask: {' '.join(typed(str(r.get('q') or '')).split())} Answer: {' '.join(typed(str(r.get('a') or '')).split())}" for r in raw.get("faqs") or [] if isinstance(r, dict) and r.get("q") and r.get("a") and (not own_fees or _may_be_told(str(r["q"]), str(r["a"])))]
    faq = [past_dates.marked(line, day) for line in faq]
    facts += [{"kind": "faq", "text": t} for t in _take(faq, section_room("faq"))]
    used_tokens = sum(tokens(f["text"]) for f in facts)
    before_notes = len(facts)
    if notes and used_tokens < MAX_TOKENS:
        facts += [{"kind": "notes", "text": t} for t in _take_notes(notes, MAX_TOKENS - used_tokens)]
    if own_fees:
        allowed.update(a for f in facts if f["kind"] in ("notes", "faq") for a in amounts_said(f["text"]) if a > 0)
    list_items = len(item_lines)
    lists = _list_names(raw)
    if lists:   # the other items of the owner's lists, their names only: chosen last, when everything else has its place
        name_lines, list_items = _name_lines(lists, spoken, _own_range(raw, lists, spoken), priced, min(BUDGET["names"], MAX_TOKENS_WITH_NAMES - sum(tokens(f["text"]) for f in facts)))
        facts[before_notes:before_notes] = [{"kind": "names", "text": t} for t in name_lines]
    from app.percent_guard import allowed_from

    owner_words = [str(raw.get("notes") or ""), *(str(r.get(k) or "") for r in raw.get("faqs") or [] if isinstance(r, dict) for k in ("q", "a"))]
    names = frozenset(_name_key(n) for n in [*price_names, *cat_names, *kind_names, *item_names, *(n for ns, _, _ in range_groups(raw) for n in ns), *(n for _, _, ns in lists for n in ns)])
    own = spoken_amounts.numbers_in("\n".join(f["text"] for f in facts if f["kind"] not in ("price", "category", "catalogue", "item", "names")))
    return FactPack(tuple(facts), frozenset(allowed), sum(tokens(f["text"]) for f in facts), allowed_from(owner_words), merged, list_items,
                    shop_hours=shop_hours_mod.of(raw), names=names, own_numbers=own, priced_names=tuple(in_price_lines))


# ---- an amount SAID IN WORDS (28 Nov 2026): the digits check cannot see "రెండు వేల ఐదు వందల రూపాయలు" or "two thousand rupees"; this reads Telugu and English number words next to a rupee word
_TE_UNITS = {"ఒకటి": 1, "ఒక": 1, "ఒక్క": 1, "రెండు": 2, "మూడు": 3, "నాలుగు": 4, "ఐదు": 5, "అయిదు": 5, "ఆరు": 6, "ఏడు": 7, "ఎనిమిది": 8, "తొమ్మిది": 9, "పది": 10, "పదకొండు": 11, "పన్నెండు": 12, "పదమూడు": 13, "పద్నాలుగు": 14, "పదిహేను": 15,
             "పదహారు": 16, "పదిహేడు": 17, "పద్దెనిమిది": 18, "పందొమ్మిది": 19, "ఇరవై": 20, "ముప్పై": 30, "నలభై": 40, "యాభై": 50, "యాబై": 50, "అరవై": 60, "డెబ్బై": 70, "ఎనభై": 80, "తొంభై": 90}
_TE_HUNDRED = ("వంద", "వందల", "వందలు")
_TE_THOUSAND = ("వెయ్యి", "వేలు", "వేల", "వెయ్యిల")
_TE_LAKH = ("లక్ష", "లక్షలు", "లక్షల")
_EN_UNITS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
             "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "a": 1}
_RUPEE_WORDS = re.compile(r"^(?:రూపాయలు|రూపాయల|రూపాయి|రూ|rupees?|rs|inr|₹|रुपये|रुपया|रु)\.?$", re.IGNORECASE)
_SPLIT = re.compile(r"[\s,;:!?()\[\]\"'\u200c\u200d]+")   # words are cut at spaces and punctuation (Telugu vowel signs are marks, not letters: never cut at them)
UNKNOWN = -1   # an amount in words that could not be worked out: never a listed amount, so it is blocked


def _value(tokens: list[str]) -> int | None:
    """The number said by number words (Telugu or English), or None when the tokens are not a number."""
    total = current = 0
    seen = False
    for token in tokens:
        t = token.casefold()
        if t in _TE_UNITS or t in _EN_UNITS:
            current += _TE_UNITS.get(t, _EN_UNITS.get(t, 0)) if t != "a" else 1
            seen = True
        elif t in _TE_HUNDRED or t == "hundred":
            current = max(current, 1) * 100
            seen = True
        elif t in _TE_THOUSAND or t == "thousand":
            total += max(current, 1) * 1000
            current = 0
            seen = True
        elif t in _TE_LAKH or t in ("lakh", "lakhs"):
            total += max(current, 1) * 100000
            current = 0
            seen = True
        elif t in ("and", "మరియు"):
            continue
        else:
            return None
    return total + current if seen else None


def _is_number_word(token: str) -> bool:
    t = token.casefold()
    return t in _TE_UNITS or t in _EN_UNITS or t in _TE_HUNDRED or t in _TE_THOUSAND or t in _TE_LAKH or t in ("hundred", "thousand", "lakh", "lakhs", "and")


def word_amounts_paise(text: str, *, price_context: bool = False) -> list[int]:
    """Every rupee amount said in number words. A run of number words counts when a rupee word is next to it, or when it holds a thousand or a lakh word (a sum of money in a sales call); a run whose value cannot be
    worked out is UNKNOWN (-1) and is blocked like any amount that is not on the price list. `price_context`: the caller's last turn asked about a price, so a bare hundreds run ("ఐదు వందలు") in the answer is an
    amount too (two hundred people is not a price; five hundred, answering "how much?", is)."""
    tokens = [t.strip(".") for t in _SPLIT.split(text.replace("₹", " ₹ ")) if t.strip(".")]
    found: list[int] = []
    i = 0
    while i < len(tokens):
        if not _is_number_word(tokens[i]) or tokens[i].casefold() in ("and", "a"):
            i += 1
            continue
        j = i
        while j < len(tokens) and _is_number_word(tokens[j]):
            j += 1
        run = [t for t in tokens[i:j]]
        before = tokens[i - 1] if i > 0 else ""
        after = tokens[j] if j < len(tokens) else ""
        big = any(t.casefold() in (*_TE_THOUSAND, *_TE_LAKH, "thousand", "lakh", "lakhs") for t in run) or (price_context and any(t.casefold() in (*_TE_HUNDRED, "hundred") for t in run))
        if _RUPEE_WORDS.match(after) or _RUPEE_WORDS.match(before) or big:
            value = _value(run)
            found.append(value * 100 if value else UNKNOWN)
        i = j
    return found


_PRICE_ASK = re.compile(r"ధర(?!్)|రేట్|రేటు|ఎంత|ఖరీదు|ప్రైస్|కాస్ట్|ఛార్జ్|\bpric(?:e|es|ed|ing)\b|\brates?\b|\bcosts?\b|\bcharges?\b|\bbudget\b|\bhow much\b|कीमत|दाम|कितना|कितन[ेी]\s*(?:का|की|के|में|को|रुपय|रुपए|पैस|है|हैं|होग|पड़|लग|तक|से|[?।!.,]|$)|रेट|भाव(?!न)|प्राइस|कॉस्ट|चार्ज"
                        r"|ಬೆಲೆ|ಎಷ್ಟು|ರೇಟ್|ಪ್ರೈಸ್|ಕಾಸ್ಟ್|(?<![\u0c80-\u0cff])ದರ(?!್)|\bkitn[aei]\b|\benth?a\b|\beshtu\b|\bdaam\b|\bkeemat\b|\bbhaa?v\b|\bdhara\b", re.IGNORECASE)


def asks_price(text: str) -> bool:
    """Did the caller ask what something costs (ధర, ఎంత, price, rate, cost, how much ...)?"""
    return bool(_PRICE_ASK.search(text))


# "Rs 1 lakh", "₹1.5 లక్ష", "5 lakh rupees", "2 crore": digits with a lakh/crore word were read as the digits alone (Rs 1) plus a lone "lakh" word (1 lakh), so a listed Rs 1,00,000 was blocked and "5 lakh" read as 1 lakh
# (review of 22 Dec 2026). Such an amount is written out as full digits first, but ONLY when nothing number-like follows the scale word ("1 lakh fifty thousand" is one amount the readers cannot be sure of). Anything
# with a scale word the readers cannot read with certainty (crore words, Hindi or Kannada lakh, a "half", digits + scale + more number words) is UNKNOWN, so the guard blocks it: blocking is safe, a wrong price is not.
_SCALE_WORDS = r"lakhs?|lacs?|లక్షల\w*|లక్ష(?!్)\w*|लाख\w*|ಲಕ್ಷ(?!್)\w*|crores?|కోట్ల\w*|కోటి\w*|करोड़\w*|ಕೋಟಿ\w*"
_SCALE = re.compile(r"(\d+(?:\.\d{1,2})?)\s*(" + _SCALE_WORDS + r")", re.IGNORECASE)
_HI_KN_NUMBER_WORDS = ("एक", "दो", "तीन", "चार", "पांच", "पाँच", "छह", "छः", "सात", "आठ", "नौ", "दस", "बीस", "तीस", "चालीस", "पचास", "साठ", "सत्तर", "अस्सी", "नब्बे", "सौ", "हज़ार", "हजार", "लाख",
                        "ಒಂದು", "ಎರಡು", "ಮೂರು", "ನಾಲ್ಕು", "ಐದು", "ಆರು", "ಏಳು", "ಎಂಟು", "ಒಂಬತ್ತು", "ಹತ್ತು", "ಇಪ್ಪತ್ತು", "ಮೂವತ್ತು", "ನಲವತ್ತು", "ಐವತ್ತು", "ಅರವತ್ತು", "ಎಪ್ಪತ್ತು", "ಎಂಬತ್ತು", "ತೊಂಬತ್ತು", "ನೂರು", "ಸಾವಿರ", "ಲಕ್ಷ")
_NUMBERISH_AFTER = re.compile(r"^[\s,]*(?:and\s+|మరియు\s+|और\s+|ಮತ್ತು\s+)?(?:\d|" + "|".join(re.escape(w) for w in sorted({*_TE_UNITS, *_EN_UNITS, *_TE_HUNDRED, *_TE_THOUSAND, *_TE_LAKH, *_HI_KN_NUMBER_WORDS, "hundred", "thousand"} - {"a"}, key=len, reverse=True))
                              + r"|half|అర|ఒకటిన్నర|डेढ़|ढाई|आधा|ಅರ್ಧ)", re.IGNORECASE)
_UNSURE = re.compile(r"crore|కోట్ల|కోటి(?!లి)|करोड़|ಕೋಟಿ|लाख(?!ों)|ಲಕ್ಷ(?!್|ಣ|ಾಂ)", re.IGNORECASE)   # (a half: spoken_amounts.half_is_unclear)


# "ఐదున్నర మీటర్లు", "five and a half metres": a half right before a length or a weight is no money (24 Dec 2026)
_HALF_LENGTH = re.compile(r"(?:\bhalf|[\u0c00-\u0c7f]{0,20}న్నర|डेढ़|ढाई|ಅರ್ಧ)\s+(?:an?\s+)?(?:met(?:re|er)|kg\b|kilo|km\b|inch|మీటర్|కిలో|కేజీ|मीटर|किलो|ಮೀಟರ್|ಕಿಲೋ|ಕೆಜಿ)", re.IGNORECASE)
# Hindi and Kannada number words 1 to 10 before lakh ("एक लाख रुपये", "ಒಂದು ಲಕ್ಷ ರೂಪಾಯಿ"): written out as digits first, then read like "1 lakh" (only when nothing number-like follows, as for digits)
_HI_KN_UNITS = {"एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6, "छः": 6, "सात": 7, "आठ": 8, "नौ": 9, "दस": 10,
                "ಒಂದು": 1, "ಎರಡು": 2, "ಮೂರು": 3, "ನಾಲ್ಕು": 4, "ಐದು": 5, "ಆರು": 6, "ಏಳು": 7, "ಎಂಟು": 8, "ಒಂಬತ್ತು": 9, "ಹತ್ತು": 10}
_HI_KN_LAKH = re.compile(r"(?<![\w\u0900-\u0dff])(" + "|".join(sorted(_HI_KN_UNITS, key=len, reverse=True)) + r")\s+(लाख|ಲಕ್ಷ)(?![\u0900-\u0dff])")
_BARE_LAKH = re.compile(r"(?<![\w\u0900-\u0dff\d]\s)(?<![\d\u0900-\u0dff])(लाख|ಲಕ್ಷ)(?=\s*(?:रुपय\w*|रु\b|ರೂಪಾಯಿ\w*))")


def _with_scales_written_out(text: str, *, price_context: bool = False) -> tuple[str, bool]:
    """(the text with sure "<digits> lakh/crore" amounts written out, whether an amount stays unsure)."""
    unsure = False
    text = _HI_KN_LAKH.sub(lambda m: f"{_HI_KN_UNITS[m.group(1)]} {m.group(2)}", text)
    text = _BARE_LAKH.sub(lambda m: f"1 {m.group(1)}", text)

    def full(m: re.Match[str]) -> str:
        nonlocal unsure
        if _NUMBERISH_AFTER.match(text[m.end():]):   # "1 lakh fifty thousand", "2 lakh and 5": not sure
            unsure = True
            return m.group(0)
        word = m.group(2).casefold()
        factor = 10_000_000 if word.startswith(("crore", "కోట", "करोड़", "ಕೋಟಿ")) else 100_000
        whole, _, frac = m.group(1).partition(".")
        rupees = int(whole) * factor + (int((frac + "00")[:2]) * factor) // 100
        return f"{rupees} rupees" if not re.search(r"(?:₹|\brs\.?|\binr\b|రూ\.?|रु\.?|ರೂ\.?)\s*$", text[: m.start()], re.IGNORECASE) else str(rupees)

    out = _SCALE.sub(full, text)
    return out, unsure or bool(_UNSURE.search(out)) or spoken_amounts.half_is_unclear(_HALF_LENGTH.sub(" ", out), price_context=price_context)   # a scale word left that only the Telugu/English word reader may read (crore, Hindi/Kannada lakh, a half): unsure


LONGEST_READ = 1000


def half_left_on_a_call(text: str, *, pointed: bool) -> bool:
    """Is half a number left in a sentence whose sure times are taken out (clock_words.without_half_hours)? `pointed`: a price was asked, or an item is named."""
    from app.telephony.clock_words import gives

    return spoken_amounts.half_left(_HALF_LENGTH.sub(" ", spoken_amounts.read(text, price_context=True)[1]), pointed=pointed, gives=gives(text))


def all_amounts_paise(text: str, *, price_context: bool = False) -> list[int]:
    """Digits and words together: what the guard checks against the price list. An amount the readers cannot be sure of is UNKNOWN (never a listed amount, so it is blocked)."""
    if len(text) > LONGEST_READ:   # a spoken line is about 150 characters: only an owner's notes, or a broken line, is longer. It is read in parts, cut at the end of a sentence
        return [a for part in spoken_amounts.parts(text, LONGEST_READ) for a in ([UNKNOWN] if part is None else all_amounts_paise(part, price_context=price_context))]
    thousands, text = spoken_amounts.read(text, price_context=price_context)   # "15 వేలు", "Rs 15K", "पंद्रह हजार": read whole first (24 Dec 2026), so the readers below never see a part of them
    text, unsure = _with_scales_written_out(text, price_context=price_context)
    found = thousands + amounts_paise(text) + word_amounts_paise(text, price_context=price_context)
    found += [a for a in spoken_amounts.joined_paise(text) if a not in found]
    return [*found, UNKNOWN] if unsure else found