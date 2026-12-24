"""The reading call of "What you sell" (28 Nov 2026; contract docs/contracts/what-you-sell.md "The reading call"): a sheet, a photo or the owner's own words become DRAFT entries the owner checks and saves one by one. NOTHING is saved here.

All CODE, no model decides a number: the file is read by the assistant's own file reader (a sheet's cells; a picture by local OCR, and by the AI model's vision only when that found nothing and only under the owner's rules: never a school's), a
table of item and price is found by its heading, and each price is the digits the file holds, turned into whole paise. A price that is not clearly one is NOT guessed: the draft carries `price_paise: null` and the note `price_missing` with its row. A unit is
never guessed either: a draft without `unit` waits for the owner, and `unit_said` holds the sheet's own word when we do not know it.
At most 20 drafts come back (`too_many` says there were more). The closed notes the web has a sentence for: price_missing, unit_missing, too_many, unreadable."""

# ruff: noqa: E501

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any, cast

from app.units import for_one_unit, sell_unit_of

MAX_DRAFTS = 20
MAX_PAISE = 1_000_000_000          # Rs 1 crore
MAX_UNIT_WORD = 24
_NAME_HEAD = re.compile(r"(?i)\b(item|item name|name|product|description|particulars|design|article|saree|service|course|property)\b|పేరు|नाम|ಹೆಸರು")
_PRICE_HEAD = re.compile(r"(?i)\b(price|rate|mrp|cost|amount|fee|fees|charge|rs\.?)\b|₹|ధర|రేటు|कीमत|दाम|रेट|ಬೆಲೆ")
_MOQ_HEAD = re.compile(r"(?i)\b(moq|min(imum)?\.? ?(qty|quantity|order)?)\b")
_UNIT_HEAD = re.compile(r"(?i)\b(unit|per|uom)\b")
_MONEY = re.compile(r"^(?:₹|rs\.?|inr)?\s*(\d{1,3}(?:,\d{2,3})+|\d+)(?:\.(\d{1,2}))?\s*(?:/-|/|only)?$", re.IGNORECASE)


@dataclass
class Reading:
    drafts: list[dict[str, Any]] = field(default_factory=list)
    notes: list[dict[str, Any]] = field(default_factory=list)
    unclear: bool = False
    left: list[str] = field(default_factory=list)   # what the owner said and was not read, word for word


def paise_of(cell: str) -> int | None:
    """"₹1,250", "Rs 1250.50", "1250/-" -> whole paise; anything else (a range, "call us", words around the number) is not a price."""
    m = _MONEY.match((cell or "").strip().replace(" ", " "))
    if not m:
        return None
    try:
        rupees = Decimal(m.group(1).replace(",", "")) + (Decimal(m.group(2)) / (10 ** len(m.group(2))) if m.group(2) else Decimal(0))
    except InvalidOperation:
        return None
    paise = int(rupees * 100)
    return paise if 100 <= paise <= MAX_PAISE else None


def _split_line(ln: str) -> tuple[str, str] | None:
    """"Haircut: Rs 300/-" -> ("Haircut", "300"). Linear: the amount is the digits, commas and dots at the END of the line (no pattern with a lazy name in front of it, which could backtrack on a long hostile line)."""
    ln = ln[:200].strip()
    for tail in ("/-", " only", "/"):
        if ln.lower().endswith(tail):
            ln = ln[: -len(tail)].rstrip()
            break
    i = len(ln)
    while i > 0 and (ln[i - 1].isdigit() or ln[i - 1] in ",."):
        i -= 1
    token = ln[i:]
    if not token or not token[0].isdigit() or paise_of(token) is None:
        return None
    if re.search(r"\d\s?(?:[-–—~/x×*]|to|or)\s?$", ln[:i][-6:], re.IGNORECASE):   # "300 to 400", "300-400", "12x12": which one is the price is not ours to say
        return None
    name = ln[:i].rstrip(" :-–—=")
    for cur in ("₹", "rs.", "rs", "inr"):
        if name.lower().endswith(cur):
            name = name[: -len(cur)].rstrip(" :-–—=")
            break
    return (name, token) if len(name) >= 2 else None


def table_from_text(text: str) -> list[list[str]]:
    """The owner's words or a printed list, one item and its price a line ("Fall and pico 150", "Haircut: Rs 300/-"): a two-column table with a heading, or [] when most lines are not that."""
    lines = [ln for ln in (raw.strip() for raw in text.splitlines()) if ln]
    rows = []
    for ln in lines[:200]:
        got = _split_line(ln)
        if got is not None:
            rows.append([got[0], got[1]])
    return [["Item", "Price"], *rows] if rows and len(rows) * 2 >= len(lines) else []


_PER = ("per", "प्रति", "ప్రతి", "ಪ್ರತಿ")
_RUPEE = ("rs", "rs.", "₹", "inr", "rupees", "rupee", "/-", "only", "रुपये", "रुपए", "रु", "रु.", "రూపాయలు", "రూ", "రూ.", "ರೂಪಾಯಿ", "ರೂ", "ರೂ.")
_SLASH = re.compile(r"(?<=\d)(/-)?/\s?([^\W\d_][^\d/,]{0,20})$")   # "380/bag" at the end of what was said


def _is_per(word: str) -> bool:
    return word.casefold() in _PER or for_one_unit(word) is not None


def _tail_price(words: list[str]) -> tuple[list[str], str] | None:
    """(the words before it, the amount) when the words end in a price ("... Rs 380/-", "... 380 rupees"), else None."""
    n = len(words)
    while n > 0 and words[n - 1].casefold().rstrip(",") in _RUPEE:
        n -= 1
    if n == 0:
        return None
    amount = words[n - 1].rstrip(".,;:")
    if paise_of(amount) is None:
        return None
    n -= 1
    while n > 0 and words[n - 1].casefold() in _RUPEE:
        n -= 1
    return words[:n], amount


def _unit_first(words: list[str]) -> tuple[str, list[str]]:
    """(the unit said, the words after it): a unit we know, else the word itself ("roll"), else a measure as a whole ("50 kg bag": the price is for all of it, never for one bag)."""
    for k in (2, 1):
        unit = sell_unit_of(" ".join(words[:k]).strip(".,;:"))
        if unit and len(words) >= k:
            return unit, words[k:]
    if len(words) <= 2 or words[0][:1].isdigit():
        return " ".join(words), []
    return words[0].strip(".,;:"), words[1:]


# What says that the number after it is not the price of the item: a range or a choice, a multiplier, a size, a smallest order, a year, a phone number ...
_RANGE = {"to", "or", "till", "until", "upto", "from", "x", "×", "*", "by", "and", "&", "నుంచి", "నుండి", "లేదా", "వరకు", "से", "या", "तक", "लेकर", "और", "ರಿಂದ", "ಇಂದ", "ಅಥವಾ", "ವರೆಗೆ", "మరియు", "ಮತ್ತು"}
_NOT_A_PRICE = _RANGE | {
    "about", "around", "approx", "approximately", "lakh", "lakhs", "lac", "lacs", "crore", "crores", "cr", "thousand", "hundred", "లక్ష", "లక్షల", "వేలు", "వేల", "కోటి", "लाख", "हजार", "हज़ार", "करोड़", "ಲಕ್ಷ", "ಸಾವಿರ", "ಕೋಟಿ",
    "min", "minimum", "moq", "least", "since", "year", "model", "size", "no", "number", "phone", "ph", "call", "mobile", "whatsapp", "code", "pin", "pincode", "grade", "కనీసం", "కనీస", "न्यूनतम", "ಕನಿಷ್ಠ",
}  # fmt: skip
_DASH = {"-", "–", "—", "~"}
_NUMBER = re.compile(r"^[₹(]?(?:rs\.?)?\d[\d,.]*(?:/-|[-–—~/]\d[\d,./-]*|[-–—~/])?\)?(?:[^\W\d_a-z]+[^\x00-\x7f]*)?$", re.IGNORECASE)   # 380, ₹1,250, 380-400, 380/-, 380ರಿಂದ; not 40s, M20 or 12x12
_MINIMUM = re.compile(r"(?i)^(?:min(?:imum)?|moq|at least)(?![^\W\d_])|^(?:కనీసం|కనీస|न्यूनतम|कम से कम|ಕನಿಷ್ಠ)")


def _number(word: str) -> bool:
    return bool(_NUMBER.match(word.strip(".,;:")))


def _bare(word: str) -> str:
    return word.casefold().strip(".,;:()")


def _only_price(name: list[str]) -> bool:
    """Is the amount after these words the one price of the item? Not when another number, a range word or a label ("to", "or", "minimum", "since") stands directly before it, and not when the words hold another price or a range."""
    if not name:
        return True
    last = _bare(name[-1])
    if _number(name[-1]) or last in _NOT_A_PRICE:
        return False
    if len(name) > 1 and _number(name[-2]) and (last in _DASH or last in ("for", "in")):   # "380 - 400", "2 for 500"
        return False
    for j, w in enumerate(name):
        if not _number(w):
            continue
        beside = [_bare(x) for x in (name[j - 1 : j] + name[j + 1 : j + 2])]
        after = _bare(name[j + 1]) if j + 1 < len(name) else ""
        if w.startswith("₹") or (j + 1 < len(name) and _number(name[j + 1])) or any(x in _RUPEE for x in beside) or after in _RANGE or (after in _DASH and j + 2 < len(name) and _number(name[j + 2])):
            return False
    return True


def _split_per_unit(part: str) -> tuple[str, str, str] | None:
    """"Cement 380 per bag", "Cement per bag 380", "380/bag", "సిమెంట్ బస్తాకి 380" -> (name, price, unit). None when it is not clear which number is the price of one unit: the owner is asked, nothing is guessed."""
    words = _SLASH.sub(lambda m: f"{m.group(1) or ''} per {m.group(2)}" if sell_unit_of(m.group(2)) else m.group(0), part.strip().rstrip(".")).split()
    at = [i for i, w in enumerate(words) if _is_per(w)]
    if len(at) != 1:
        return None
    i = at[0]
    one = for_one_unit(words[i])
    after = words[i + 1 :]
    if one is None and not after:
        return None
    before, behind = _tail_price(words[:i]), _tail_price(after)
    if before is not None:
        unit, rest = (one, after) if one else _unit_first(after)
        if behind is not None or not _only_price(before[0]) or any(_number(w) for w in rest):   # "grade 43 per bag 380", "380 per bag or 400"
            return None
        name, price = before[0] + rest, before[1]
    elif behind is not None and (one or behind[0]):
        unit, rest = (one, behind[0]) if one else _unit_first(behind[0])
        if not _only_price(behind[0]) or any(_number(w) for w in [*rest, *words[max(0, i - 1) : i]]):   # "per bag 380 to 400"
            return None
        name, price = words[:i] + rest, behind[1]
    else:
        return None
    said = " ".join(name).strip(" :-–—=,.;")
    return (said, price, str(unit)) if len(said) >= 2 else None


def _split_said(part: str) -> tuple[str, str] | None:
    """"Haircut 300", "Facial: Rs 800/-", "Shave 80 rupees" -> (name, price), under the same rule: one clear price, or None."""
    got = _tail_price(re.sub(r"(?<=[^\W\d_])\s?[:=]\s?(?=[\d₹])", " ", part).split())
    if got is None or not _only_price(got[0]):
        return None
    name = " ".join(got[0]).strip(" :-–—=,.;")
    return (name, got[1]) if len(name) >= 2 else None


def read_said(text: str, units: bool) -> tuple[list[list[str]], list[str]]:
    """The owner's own words: (a table with a heading, or [] when most of it is not an item and a price; the parts with a number that were not read, word for word, so that the owner is told). One item a line, or several on a line with
    commas between them. `units` (a price list): "380 per bag" carries its unit, in a third column. A price is never guessed: a range, a choice or a smallest order is no item."""
    parts: list[str] = []
    unread: list[str] = []

    def one(part: str) -> list[str] | None:
        if units:
            got = _split_per_unit(part)
            if got is not None:
                return list(got)
            if any(_is_per(w) for w in part.split()):
                return None
        plain = _split_said(part)
        return [*plain, ""] if plain is not None else None

    for ln in (raw.strip()[:200] for raw in text.splitlines()):
        pieces = [p.strip() for p in re.split(r"[;|।]|,(?!\d)", ln) if p.strip()]
        smallest = [p for p in pieces if _MINIMUM.match(p)]
        unread += smallest
        items: list[str] = []
        for p in pieces:
            if p in smallest:
                continue
            if items and (_number(p.split()[0]) or p.split()[0].casefold() in _RUPEE) and one(p) is None:   # "Haircut, 200 rupees" is one item; "Cement 380, 400 per bag" is not clear, so neither number is taken
                items[-1] += f", {p}"
            else:
                items.append(p)
        with_price = sum(one(p) is not None or (units and any(_is_per(w) for w in p.split())) for p in items)
        parts += items if with_price > 1 else [", ".join(items) if smallest else ln] if items else []
    rows: list[list[str]] = []
    for part in parts[:200]:
        row = one(part)
        if row is not None:
            rows.append(row)
        elif any(c.isdigit() for c in part):
            unread.append(part)
    if not rows:
        return [], unread
    return ([["Item", "Price", "Unit"], *rows] if any(r[2] for r in rows) else [["Item", "Price"], *[r[:2] for r in rows]]), unread


def _col(header: list[str], rx: re.Pattern[str], taken: set[int]) -> int | None:
    for k, h in enumerate(header):
        if k not in taken and rx.search(h or ""):
            return k
    return None


def drafts_from_table(style: str, table: list[list[str]]) -> Reading:
    out = Reading()
    if len(table) < 2:
        out.unclear = True
        out.notes.append({"code": "unreadable"})
        return out
    header = [c or "" for c in table[0]]
    taken: set[int] = set()
    price_at = _col(header, _PRICE_HEAD, taken)
    if price_at is not None:
        taken.add(price_at)
    name_at = _col(header, _NAME_HEAD, taken)
    if name_at is None:
        name_at = next((k for k in range(len(header)) if k not in taken), None)
    if name_at is None or price_at is None:
        out.unclear = True
        out.notes.append({"code": "unreadable"})
        return out
    taken.add(name_at)
    moq_at = _col(header, _MOQ_HEAD, taken)
    unit_at = _col(header, _UNIT_HEAD, taken)
    rows = [r for r in table[1:] if any((c or "").strip() for c in r)]
    if len(rows) > MAX_DRAFTS:
        out.notes.append({"code": "too_many"})
    unit_noted = False
    said_before: set[str] = set()
    for n, r in enumerate(rows[:MAX_DRAFTS], start=1):
        name = " ".join((r[name_at] if name_at < len(r) else "").split())[:120]
        if not name:
            continue
        price = paise_of(r[price_at]) if price_at < len(r) else None
        if price is None:
            out.notes.append({"code": "price_missing", "row": n})
        draft: dict[str, Any] = {"name": name}
        if style == "pricelist":
            moq = 1
            if moq_at is not None and moq_at < len(r) and (r[moq_at] or "").strip().isdigit():
                moq = max(1, min(int(r[moq_at].strip()), 10_000_000))
            draft["moq"] = moq
            said = "".join(c for c in " ".join((r[unit_at] or "").split()) if c.isprintable()) if unit_at is not None and unit_at < len(r) else ""
            unit = sell_unit_of(said)
            if unit:
                draft["unit"] = unit
            elif said:   # the sheet DID say a unit, one we do not know: the owner reads the word and chooses
                draft["unit_said"] = said[:MAX_UNIT_WORD]
                if said.casefold() not in said_before:   # `said`: a web that does not know unit_said yet still tells the owner to look at the unit; a newer one shows the word instead of this note
                    said_before.add(said.casefold())
                    out.notes.append({"code": "unit_missing", "row": n, "said": True})
            elif not unit_noted:
                out.notes.append({"code": "unit_missing", "row": n})
                unit_noted = True
            draft["rates"] = [{"from_qty": moq, "rate_paise": price}]
            draft["good_until"] = None
        elif style == "courses":
            draft["fee_paise"] = price
        else:
            draft["price_paise"] = price
        out.drafts.append(draft)
    if not out.drafts:
        out.unclear = True
        out.notes.append({"code": "unreadable"})
    return out


def read_file(runtime: Any, ctx: Any, style: str, file_id: Any) -> Reading:
    """The dropped file (assistant file route) read by the assistant's own reader, then turned into drafts. Raises ApiError with a plain word for a file that is gone or cannot be read."""
    from app.assistant_work.extract import ReadRefused
    from app.assistant_work.imports import price_table
    from app.assistant_work.service import AI_ALLOWANCE_CODES, FileTurn
    from app.assistant_work.vision import model_vision
    from app.errors import ApiError, not_found
    from app.jobs.sell_routes import READ_WORDS

    store = getattr(runtime, "assistant_work", None)
    allowed = getattr(runtime, "assistant_work_tenants", None)
    if store is None or (allowed is not None and ctx.tenant.id not in allowed):
        raise not_found()
    token, tenant = ctx.principal.token, ctx.tenant.id
    tasks = runtime.tasks
    turn = FileTurn(store, cast(Any, None), runtime.lead_sources, reader=getattr(runtime, "assistant_file_reader", None), school=(lambda: tasks is None or tasks.is_school(runtime, token, tenant)), vision=model_vision(runtime, token, tenant))
    try:
        f = store.file_get(token, tenant, file_id)
    except Exception:  # noqa: BLE001 - someone else's, expired or deleted: the database says not found
        raise ApiError(404, "file_gone", READ_WORDS["gone"]) from None
    try:
        u = turn._understand(str(f.get("name") or "file"), str(f.get("kind") or ""), str(f.get("data_base64") or ""))  # noqa: SLF001 - the same reading the chat uses
    except ReadRefused as exc:
        raise ApiError(422, "file_unreadable", READ_WORDS.get(exc.code, READ_WORDS["unreadable"]), extra={"reason": exc.code, "fields": [exc.code]}) from None
    except ApiError as exc:
        if exc.code in AI_ALLOWANCE_CODES:
            raise ApiError(429, "ai_limit", READ_WORDS["run_limit_reached"], extra={"reason": "run_limit_reached"}) from None
        raise
    if u is None:
        raise ApiError(422, "file_unreadable", READ_WORDS["unreadable"], extra={"reason": "unreadable", "fields": ["unreadable"]})
    table = next((t for t in u.tables if len(t) >= 2 and any(_PRICE_HEAD.search(h or "") for h in t[0])), None) or price_table(u.tables)
    if table or style != "pricelist":
        return drafts_from_table(style, table or table_from_text(u.text))
    table, unread = read_said(u.text, units=True)
    if len(table) * 2 < len(unread):   # a page that is mostly something else is no price list
        table = []
    out = drafts_from_table(style, table)
    if unread and out.drafts:
        out.notes.append({"code": "unreadable"})   # a printed page: the owner looks at the page itself
    return out


def read_words(style: str, text: str) -> Reading:
    """The owner's own words (said or typed) as drafts, with what was not read named."""
    table, unread = read_said(text, units=style == "pricelist")
    out = drafts_from_table(style, table)
    out.left = [p[:120] for p in unread[:20]]
    return out


def load_table(runtime: Any, ctx: Any, file_id: Any) -> tuple[list[list[str]], str]:
    """The first usable table of a dropped file (and its text), by the same reading as read_file: for the list import, which maps ANY heading, not only a price table."""
    from app.assistant_work.extract import ReadRefused
    from app.assistant_work.imports import price_table
    from app.assistant_work.service import AI_ALLOWANCE_CODES, FileTurn
    from app.assistant_work.vision import model_vision
    from app.errors import ApiError, not_found
    from app.jobs.sell_routes import READ_WORDS

    store = getattr(runtime, "assistant_work", None)
    allowed = getattr(runtime, "assistant_work_tenants", None)
    if store is None or (allowed is not None and ctx.tenant.id not in allowed):
        raise not_found()
    token, tenant = ctx.principal.token, ctx.tenant.id
    tasks = runtime.tasks
    turn = FileTurn(store, cast(Any, None), runtime.lead_sources, reader=getattr(runtime, "assistant_file_reader", None), school=(lambda: tasks is None or tasks.is_school(runtime, token, tenant)), vision=model_vision(runtime, token, tenant))
    try:
        f = store.file_get(token, tenant, file_id)
    except Exception:  # noqa: BLE001
        raise ApiError(404, "file_gone", READ_WORDS["gone"]) from None
    try:
        u = turn._understand(str(f.get("name") or "file"), str(f.get("kind") or ""), str(f.get("data_base64") or ""))  # noqa: SLF001
    except ReadRefused as exc:
        raise ApiError(422, "file_unreadable", READ_WORDS.get(exc.code, READ_WORDS["unreadable"]), extra={"reason": exc.code, "fields": [exc.code]}) from None
    except ApiError as exc:
        if exc.code in AI_ALLOWANCE_CODES:
            raise ApiError(429, "ai_limit", READ_WORDS["run_limit_reached"], extra={"reason": "run_limit_reached"}) from None
        raise
    if u is None:
        raise ApiError(422, "file_unreadable", READ_WORDS["unreadable"], extra={"reason": "unreadable", "fields": ["unreadable"]})
    table = next((t for t in u.tables if len(t) >= 2), None) or price_table(u.tables) or table_from_text(u.text)
    return table, u.text
