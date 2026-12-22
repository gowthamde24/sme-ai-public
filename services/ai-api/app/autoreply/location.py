"""The shop's location by WhatsApp (22 Dec 2026, owner request): when a customer CLEARLY asks where the shop is ("send location", "shop ekkada undi", "दुकान का पता भेजो" ...) and the Owner saved the shop's
Google Maps link (workspace.profiles.maps_url, migration 20261231998680), the reply is FIXED words built here: the street address and the hours from the database, and the SAVED link. Never a link from the model
(app/autoreply/drafter.py still refuses every reply of the model that holds one) and never a link from the customer.

The detector is deliberately narrow: the WHOLE message must be the location question (a greeting and polite words aside). A message with anything more (the customer's own place, a pasted link, an item,
delivery, a negation, a bank or a branch, a number) is NOT a location request here, and the usual reply goes on unchanged. The reply goes through the same outbox call as every automatic reply (consent, STOP, the 24-hour window, limits, the
content flags and the Owner's switches all apply in the database). Pure: no I/O."""

# ruff: noqa: E501

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal

from app.assistant.language import detect_language
from app.workspace.maps_link import is_maps_url

Lang = Literal["en", "te", "hi", "kn"]
MAX_CHARS = 160   # a longer message says more than "where is the shop": the model answers it

# ------------------------------------------------------------------------------------------------ what IS a location request
# THE WHOLE MESSAGE must be the location question (review of #1693): a greeting and polite words are taken off first ("hi", "please", "andi", "ji" ...), and what is left must match ONE of these
# patterns from start to end. Anything more (a second clause, an item, delivery, a negation, a bank or a branch, another place, "update") is not matched, and the usual reply goes on. Better to miss than to
# answer wrongly.
_GREETING = re.compile(r"^(hi+|hello|hey|hai|namaste|namaskaram|namaskara|namaskar|good (morning|afternoon|evening)|నమస్కారం|నమస్తే|हाय|हेलो|नमस्ते|नमस्कार|ನಮಸ್ಕಾರ|ನಮಸ್ತೆ)\s+")
_POLITE = re.compile(r"(?<!\S)(please|pls|plz|kindly|sir|madam|mam|maam|anna|akka|bro|ji|andi|andee|garu|అండి|అండీ|గారు|జీ|जी|कृपया|सर|ದಯವಿಟ್ಟು|ಸರ್)(?!\S)")
_PUNCT = re.compile(r"[?.!,;:।|\"“”()]+")
_WHOLE = [re.compile("^(?:" + p + ")$") for p in (
    # English
    r"(send|share|give|tell)( me| us)?( your| ur| the)?( shop| store)? (location|address|google maps location|maps location|google maps link|maps link|map link|location link)",
    r"(can|could|will) (you|u) (send|share|give|tell)( me| us)?( your| ur| the)?( shop| store)? (location|address|google maps link|maps link|map link|location link)",
    r"(what is|whats|what's)( your| ur| the)( shop| store)? (location|address)",
    r"where is( the| your| ur)? (shop|store|showroom)( located)?",
    r"where (are you|r u|are u)( located)?",
    r"((your|ur|the) )?(shop |store )?(location|address|google maps|google maps link|maps link|map link|location link)",
    # one word alone, in the scripts (review round 2)
    r"(లొకేషన్|లోకేషన్|అడ్రస్|అడ్రెస్|లొకేషన్ లింక్|लोकेशन|एड्रेस|ಲೊಕೇಶನ್|ಲೋಕೇಶನ್|ವಿಳಾಸ|ಅಡ್ರೆಸ್)",
    r"how (do i|can i|to) (reach|find|come to|get to) (your|the) (shop|store)",
    # Telugu in Latin letters
    r"((mee|mi) )?((shop|store) )?(location|address|adress) (pampandi|pampu|pampinchandi|cheppandi|cheppu|ivvandi|pettandi|share cheyyandi|send cheyyandi)",
    r"((mee|mi) )?(shop|store|kottu|dukanam) (ekkada|yekkada) (undi|untundi|vundi)",
    r"(meeru|miru) (ekkada|yekkada) (unnaru|untaru|vunnaru)",
    r"(mee|mi) ((shop|store) )?(address|location)( enti| emiti)?",
    # Hindi in Latin letters
    r"((aapki|apki) )?((dukan|shop) (ki|ka) )?(location|address|pata) (bhejo|bhejiye|bhej do|batao|bataiye|bata do)",
    r"((aapki|apki|aapka|apka) )?(dukan|dukaan|shop) (kahan|kaha|kahaan|kidhar) (hai|he)",
    r"(aap|ap) (kahan|kaha|kahaan) (hai|hain|ho)",
    # Kannada in Latin letters
    r"((nimma|nim) )?(shop|angadi|store) (ellide|yellide|elli ide|yelli ide)",
    # Telugu
    r"(మీ )?((షాప్|షాపు|దుకాణం|స్టోర్) )?(లొకేషన్|లోకేషన్|అడ్రస్|అడ్రెస్|చిరునామా) (పంపండి|పంపు|పంపించండి|చెప్పండి|చెప్పు|ఇవ్వండి|షేర్ చేయండి)",
    r"(మీ )?(షాప్|షాపు|దుకాణం|స్టోర్|కొట్టు) (ఎక్కడ ఉంది|ఎక్కడుంది|ఎక్కడ ఉంటుంది|ఎక్కడ)",
    r"మీరు ఎక్కడ (ఉన్నారు|ఉంటారు)",
    r"మీ ((షాప్|షాపు) )?(అడ్రస్|అడ్రెస్|లొకేషన్|లోకేషన్|చిరునామా)( ఏంటి| ఏమిటి)?",
    # Hindi
    r"((अपनी|आपकी|दुकान की|शॉप की) )?लोकेशन (भेजो|भेजिए|भेजें|भेज दो|भेज दीजिए|बताओ|बताइए|शेयर करो|शेयर कीजिए)",
    r"((आपका|आपकी दुकान का|दुकान का|शॉप का) )?(पता|एड्रेस) (भेजो|भेजिए|भेज दो|भेज दीजिए|बताओ|बताइए|बता दो|दीजिए)",
    r"((आपकी) )?(दुकान|शॉप|स्टोर) (कहाँ|कहां|किधर) (है|हैं)",
    r"आप (कहाँ|कहां) (हैं|हो)",
    r"(आपकी दुकान का|दुकान का|आपका) (पता|एड्रेस|लोकेशन) क्या है",
    # Kannada
    r"(ನಿಮ್ಮ )?((ಅಂಗಡಿಯ|ಶಾಪ್) )?(ಲೊಕೇಶನ್|ಲೋಕೇಶನ್|ಲೋಕೇಷನ್|ವಿಳಾಸ|ಅಡ್ರೆಸ್) (ಕಳುಹಿಸಿ|ಕಳಿಸಿ|ಹೇಳಿ|ಕೊಡಿ|ಶೇರ್ ಮಾಡಿ)",
    r"(ನಿಮ್ಮ )?(ಅಂಗಡಿ|ಶಾಪ್|ಸ್ಟೋರ್) (ಎಲ್ಲಿದೆ|ಎಲ್ಲಿ ಇದೆ)",
    r"ನೀವು (ಎಲ್ಲಿದ್ದೀರಿ|ಎಲ್ಲಿ ಇದ್ದೀರಿ)",
    r"ನಿಮ್ಮ ((ಅಂಗಡಿಯ|ಶಾಪ್) )?(ವಿಳಾಸ|ಲೊಕೇಶನ್|ಲೋಕೇಶನ್)( ಏನು)?",
)]

# ------------------------------------------------------------------------------------------------ what makes it NOT one even so (a second guard: any of these, the usual reply)
_NEGATIVE = [re.compile(p, re.IGNORECASE) for p in (
    r"https?://|www\.|goo\.gl|maps\.app|google\.[a-z.]+/maps|g\.co/",   # the customer's own link
    r"\d|[०-९౦-౯೦-೯]",   # a house number, a PIN code, an amount, an order number
    r"\b(my|mine|our|don't|dont|do not|not|no|never|bank|branch|update|change|deliver|delivery|order|parcel)\b",
)]


def _plain(text: str) -> str:
    """Curly apostrophes as straight ones, and emoji and other symbols (🙏, 👍, skin tones, the joiner of emoji) taken off: they never change what is asked."""
    out = str(text or "").replace("’", "'").replace("‘", "'")
    return "".join(" " if unicodedata.category(c).startswith("S") or c in "\u200d\ufe0f" else c for c in out)


def _bare(text: str) -> str:
    flat = " ".join(_PUNCT.sub(" ", _plain(text).casefold()).split())
    flat = _GREETING.sub("", flat + " ").strip()
    return " ".join(_POLITE.sub(" ", flat).split())


def asks_for_location(text: str) -> bool:
    """True only when the WHOLE message is the customer asking where the shop is (a greeting and polite words aside). Unsure is False (the usual reply goes on)."""
    raw = " ".join(_plain(text).split())
    if not raw or len(raw) > MAX_CHARS or any(p.search(raw) for p in _NEGATIVE):
        return False
    bare = _bare(raw)
    return bool(bare) and any(p.match(bare) for p in _WHOLE)


# ------------------------------------------------------------------------------------------------ the fixed words
_DAYS: dict[Lang, tuple[str, ...]] = {
    "en": ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
    "te": ("సోమవారం", "మంగళవారం", "బుధవారం", "గురువారం", "శుక్రవారం", "శనివారం", "ఆదివారం"),
    "hi": ("सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार"),
    "kn": ("ಸೋಮವಾರ", "ಮಂಗಳವಾರ", "ಬುಧವಾರ", "ಗುರುವಾರ", "ಶುಕ್ರವಾರ", "ಶನಿವಾರ", "ಭಾನುವಾರ"),
}
_EVERY_DAY: dict[Lang, str] = {"en": "every day", "te": "ప్రతి రోజు", "hi": "हर दिन", "kn": "ಪ್ರತಿದಿನ"}
# Telugu: spoken words with the English business words people use ("shop address", "Timings", "Google Maps"); owner rule: no bookish forms
_WORDS: dict[Lang, dict[str, str]] = {
    "en": {"address": "Our shop address: {address}", "hours": "Timings: {hours}", "closed": "Closed: {closed}", "link": "Google Maps: {url}", "only_link": "Here is our shop on Google Maps: {url}"},
    "te": {"address": "మా shop address: {address}", "hours": "Timings: {hours}", "closed": "సెలవు: {closed}", "link": "Google Maps లో చూడండి: {url}", "only_link": "మా shop Google Maps లో ఇక్కడ ఉంది: {url}"},
    "hi": {"address": "हमारी shop का address: {address}", "hours": "Timings: {hours}", "closed": "बंद: {closed}", "link": "Google Maps: {url}", "only_link": "Google Maps पर हमारी shop: {url}"},
    "kn": {"address": "ನಮ್ಮ shop address: {address}", "hours": "Timings: {hours}", "closed": "ರಜೆ: {closed}", "link": "Google Maps: {url}", "only_link": "Google Maps ನಲ್ಲಿ ನಮ್ಮ shop: {url}"},
}


@dataclass(frozen=True)
class LocationReply:
    text: str
    language: Lang
    gloss_en: str | None


def _clean(value: Any, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit].strip(" ,")


def _clock(minute: int) -> str:
    hour, mins = divmod(minute, 60)
    half = "AM" if hour < 12 else "PM"
    hour12 = hour % 12 or 12
    return f"{hour12}{f':{mins:02d}' if mins else ''} {half}"


_WEEK = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def _minute(clock: Any) -> int | None:
    if not isinstance(clock, str) or not re.fullmatch(r"([01][0-9]|2[0-3]):[0-5][0-9]|24:00", clock):
        return None
    return int(clock[:2]) * 60 + int(clock[3:])


def _weekly_text(week: Any, language: Lang) -> str | None:
    """The shop's own per-day hours (store_settings.weekly_hours, as calls say them since migration 20261231998650): days with the same hours together, e.g. "Monday - Saturday, 9 AM - 7 PM"."""
    if not isinstance(week, dict):
        return None
    spans: list[tuple[int, int] | None] = []
    for key in _WEEK:
        day = week.get(key)
        start, end = (_minute(day.get("open")), _minute(day.get("close"))) if isinstance(day, dict) else (None, None)
        spans.append((start, end) if start is not None and end is not None and start < end else None)
    groups: list[tuple[int, int, tuple[int, int]]] = []
    for i, span in enumerate(spans):
        if span is None:
            continue
        if groups and groups[-1][1] == i - 1 and groups[-1][2] == span:
            groups[-1] = (groups[-1][0], i, span)
        else:
            groups.append((i, i, span))
    if not groups:
        return None
    names = _DAYS[language]
    if len(groups) == 1 and groups[0][:2] == (0, 6):
        return f"{_EVERY_DAY[language]}, {_clock(groups[0][2][0])} - {_clock(groups[0][2][1])}"
    parts = [(names[a] if a == b else f"{names[a]} - {names[b]}") + f", {_clock(st)} - {_clock(en)}" for a, b, (st, en) in groups]
    return "; ".join(parts)


def hours_text(raw: Any, language: Lang) -> str | None:
    """The shop's opening hours in plain words: its own per-day hours when it saved them ({"weekly": ...}), else the assistant's days and hours ({days, from_minute, to_minute}); None when there are none."""
    if isinstance(raw, dict) and isinstance(raw.get("weekly"), dict):
        return _weekly_text(raw["weekly"], language)
    if not isinstance(raw, dict) or not raw.get("days"):
        return None
    try:
        days = sorted({int(d) for d in raw["days"] if 1 <= int(d) <= 7})
        start, end = int(raw.get("from_minute") or 0), int(raw.get("to_minute") or 0)
    except (TypeError, ValueError):
        return None
    if not days or not 0 <= start < end <= 24 * 60:
        return None
    names = _DAYS[language]
    if len(days) == 7:
        span = _EVERY_DAY[language]
    elif days == list(range(days[0], days[-1] + 1)) and len(days) > 2:
        span = f"{names[days[0] - 1]} - {names[days[-1] - 1]}"
    else:
        span = ", ".join(names[d - 1] for d in days)
    return f"{span}, {_clock(start)} - {_clock(end)}"


def address_text(place: dict[str, Any]) -> str:
    """The street line, the area and the town as the Owner saved them, with the PIN code: '' when none is saved."""
    parts: list[str] = []
    for key, limit in (("address_line", 160), ("area", 80), ("town", 80)):
        part = _clean(place.get(key), limit)
        if part and part.casefold() not in (p.casefold() for p in parts):
            parts.append(part)
    pin = _clean(place.get("pincode"), 6)
    text = ", ".join(parts)
    return f"{text} - {pin}" if text and re.fullmatch(r"[1-9][0-9]{5}", pin) else text


_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
CLOSED_AHEAD_DAYS = 7   # a closed date is mentioned when it is today or within the next seven days


def closed_text(raw: Any, language: Lang, today: date) -> str | None:
    """The days the shop is closed every week (a day without hours in its own saved week) and its closed dates (store_settings.closed_dates) from today to seven days ahead, e.g. "Sunday, 25 Dec". None when
    there are none, or when only the assistant's hours are known (they are not the shop's closed days)."""
    if not isinstance(raw, dict) or not isinstance(raw.get("weekly"), dict):
        return None
    week = raw["weekly"]
    names = _DAYS[language]
    shut = [names[i] for i, key in enumerate(_WEEK) if not (isinstance(week.get(key), dict) and _minute(week[key].get("open")) is not None and _minute(week[key].get("close")) is not None)]
    if len(shut) == 7:
        return None
    dates: list[date] = []
    for value in raw.get("closed_dates") or []:
        try:
            day = date.fromisoformat(str(value)[:10])
        except ValueError:
            continue
        if today <= day <= today + timedelta(days=CLOSED_AHEAD_DAYS) and day not in dates:
            dates.append(day)
    parts = shut + [f"{d.day} {_MONTHS[d.month - 1]}" for d in sorted(dates)[:5]]
    return ", ".join(parts) or None


def _render(language: Lang, place: dict[str, Any], url: str, today: date) -> str:
    words = _WORDS[language]
    address = address_text(place)
    hours = hours_text(place.get("hours"), language)
    closed = closed_text(place.get("hours"), language, today)
    timing = [*([words["hours"].format(hours=hours)] if hours else []), *([words["closed"].format(closed=closed)] if closed else [])]
    if not address:
        return "\n".join([*timing, words["only_link"].format(url=url)])
    return "\n".join([words["address"].format(address=address), *timing, words["link"].format(url=url)])


def reply_for(text: str, place: dict[str, Any] | None, language: str | None = None, today: date | None = None) -> LocationReply | None:
    """The fixed reply to a SURE location request, or None (not sure, no saved link, or a saved value that is not a Google Maps link): then the usual reply goes on.
    `place` is {name, town, address_line, area, pincode, maps_url, hours}; `language` overrides the script of the message (a language without words here gets English)."""
    if not isinstance(place, dict) or not asks_for_location(text):
        return None
    url = place.get("maps_url")
    if not isinstance(url, str) or not is_maps_url(url):
        return None
    chosen = language or detect_language(text)
    lang: Lang = chosen if chosen in _WORDS else "en"
    day = today or (datetime.now(UTC) + timedelta(hours=5, minutes=30)).date()   # India time
    said = _render(lang, place, url, day)
    return LocationReply(text=said, language=lang, gloss_en=_render("en", place, url, day) if lang != "en" else None)
