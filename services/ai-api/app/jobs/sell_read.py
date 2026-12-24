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
        if behind is not None and (not behind[0] or (_tail_price(rest) or (["x"], ""))[0] == []):
            return None   # "grade 43 per bag 380": two numbers beside the unit
        name = before[0] + rest
        price = before[1]
    elif behind is not None and (one or behind[0]):
        unit, rest = (one, behind[0]) if one else _unit_first(behind[0])
        name = words[:i] + rest
        price = behind[1]
    else:
        return None
    said = " ".join(name).strip(" :-–—=,.;")
    return (said, price, str(unit)) if len(said) >= 2 else None


def price_table_from_text(text: str) -> list[list[str]]:
    """`table_from_text` for a price list, with the unit when one was said ("Cement 380 per bag"): a third column "Unit". Several items on one line are taken apart at the commas."""
    parts: list[str] = []
    for ln in (raw.strip()[:200] for raw in text.splitlines()):
        pieces = [p.strip() for p in re.split(r";|,(?!\d)", ln) if p.strip()]
        parts += pieces if sum(any(_is_per(w) for w in p.split()) or bool(_SLASH.search(p)) for p in pieces) > 1 else [ln] if ln else []
    rows: list[list[str]] = []
    for part in parts[:200]:
        got = _split_per_unit(part)
        if got is not None:
            rows.append(list(got))
        elif not any(_is_per(w) for w in part.split()):
            plain = _split_line(part)
            if plain is not None:
                rows.append([plain[0], plain[1], ""])
    if not rows or len(rows) * 2 < len(parts):
        return []
    return [["Item", "Price", "Unit"], *rows] if any(r[2] for r in rows) else [["Item", "Price"], *[r[:2] for r in rows]]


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
    table = next((t for t in u.tables if len(t) >= 2 and any(_PRICE_HEAD.search(h or "") for h in t[0])), None) or price_table(u.tables) or ((price_table_from_text if style == "pricelist" else table_from_text)(u.text) or None)
    return drafts_from_table(style, table or [])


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
