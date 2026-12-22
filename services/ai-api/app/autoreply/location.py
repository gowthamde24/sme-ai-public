"""The shop's location by WhatsApp (22 Dec 2026, owner request): when a customer CLEARLY asks where the shop is ("send location", "shop ekkada undi", "दुकान का पता भेजो" ...) and the Owner saved the shop's
Google Maps link (workspace.profiles.maps_url, migration 20261231998680), the reply is FIXED words built here: the street address and the hours from the database, and the SAVED link. Never a link from the model
(app/autoreply/drafter.py still refuses every reply of the model that holds one) and never a link from the customer.

The detector is deliberately narrow: a message that names the customer's OWN place ("my address is ...", "I am at the bus stand", a pasted map link), an order, a product, photos or a price, a number, or
anything long is NOT a location request here, and the usual reply goes on unchanged. The reply goes through the same outbox call as every automatic reply (consent, STOP, the 24-hour window, limits, the
content flags and the Owner's switches all apply in the database). Pure: no I/O."""

# ruff: noqa: E501

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal

from app.assistant.language import detect_language
from app.workspace.maps_link import is_maps_url

Lang = Literal["en", "te", "hi", "kn"]
MAX_CHARS = 160   # a longer message says more than "where is the shop": the model answers it

# ------------------------------------------------------------------------------------------------ what IS a location request
_POSITIVE = [re.compile(p, re.IGNORECASE) for p in (
    # English
    r"\b(send|share|give|tell|forward|drop|need|want)\b.{0,25}\b(location|address|map|maps|directions?)\b",
    r"\b(your|ur|the|shop|shops|shop's|store|store's|showroom|outlet)\s+(location|address|map|maps|google\s*maps?)\b",
    r"\b(location|address|map|maps|map link|location link)\s*(please|pls|plz|pl|sir|madam|anna|akka|ji|bro|\?|$)",
    r"\bwhere\s+(is|r|are)\s+(the|your|ur)\s+(shop|store|showroom|outlet)\b",
    r"\bwhere\s+(are|r)\s+(you|u)(\s+located)?\s*[?.!]*\s*$",
    r"\bwhere\s+(is|are)\s+(you|it)\s+located\b",
    r"\bhow\s+(to|do i|can i|can we|do we)\s+(come|reach|get|find)\b.{0,20}\b(shop|store|showroom|you|there|your place)\b",
    r"\b(google\s*maps?|map|location)\s+link\b",
    r"\bwhat\s*(is|'s|s)\s+(the|your|ur)\s+(shop\s+|store\s+)?(location|address)\b",
    # Telugu in Latin letters
    r"\b(location|address|adress|map|maps|lokeshan)\b.{0,15}\b(pampandi|pampu|pampinchandi|cheppandi|cheppu|ivvandi|ivvu|kavali|pettandi|pettu|share\s+cheyyandi|send\s+cheyyandi)\b",
    r"\b(shop|store|kottu|dukanam|showroom)\b.{0,15}\b(ekkada|yekkada|ekada)\b",
    r"\b(meeru|miru)\s+(ekkada|yekkada)\s+(unnaru|untaru|vunnaru)\b",
    r"\b(mee|mi)\s+(shop|store|kottu|dukanam)?\s*(address|location)\b",
    # Telugu
    r"(లొకేషన్|లోకేషన్|అడ్రస్|అడ్రెస్|చిరునామా|మ్యాప్).{0,20}(పంపండి|పంపు|పంపించండి|చెప్పండి|చెప్పు|ఇవ్వండి|కావాలి|పెట్టండి|షేర్)",
    r"(షాప్|షాపు|దుకాణం|కొట్టు|స్టోర్|షోరూమ్).{0,12}ఎక్కడ",
    r"మీరు\s*ఎక్కడ\s*(ఉన్నారు|ఉంటారు)",
    r"(మీ|షాప్|షాపు|దుకాణం)\s*(లొకేషన్|లోకేషన్|అడ్రస్|అడ్రెస్|చిరునామా)",
    # Hindi
    r"(लोकेशन|पता|एड्रेस|मैप).{0,15}(भेजो|भेजिए|भेजें|भेज दो|भेजना|बताओ|बताइए|बताएं|बता दो|दीजिए|शेयर)",
    r"(दुकान|शॉप|स्टोर|आप).{0,10}(कहाँ|कहां|किधर)",
    r"(आपका|आपकी|दुकान का|शॉप का|स्टोर का)\s*(पता|लोकेशन|एड्रेस)",
    # Kannada
    r"(ಲೊಕೇಶನ್|ಲೋಕೇಶನ್|ಲೋಕೇಷನ್|ವಿಳಾಸ|ಅಡ್ರೆಸ್|ಮ್ಯಾಪ್).{0,15}(ಕಳುಹಿಸಿ|ಕಳಿಸಿ|ಹೇಳಿ|ಕೊಡಿ|ಬೇಕು|ಶೇರ್)",
    r"(ಅಂಗಡಿ|ಶಾಪ್|ಸ್ಟೋರ್|ನೀವು).{0,10}ಎಲ್ಲಿ",
    r"(ನಿಮ್ಮ|ಅಂಗಡಿಯ|ಶಾಪ್)\s*(ಲೊಕೇಶನ್|ಲೋಕೇಶನ್|ಲೋಕೇಷನ್|ವಿಳಾಸ|ಅಡ್ರೆಸ್)",
)]
_ALONE = re.compile(r"^\s*(location|address|map|maps|google\s*maps?|shop location|shop address|లొకేషన్|లోకేషన్|అడ్రస్|लोकेशन|एड्रेस|ಲೊಕೇಶನ್|ಲೋಕೇಶನ್|ವಿಳಾಸ)\s*[?.!]*\s*$", re.IGNORECASE)

# ------------------------------------------------------------------------------------------------ what makes it NOT one (any of these: the usual reply)
_NEGATIVE = [re.compile(p, re.IGNORECASE) for p in (
    r"https?://|www\.|goo\.gl|maps\.app|google\.[a-z.]+/maps|g\.co/",   # the customer's own link
    r"\d{2,}|[०-९౦-౯೦-೯]{2,}",   # a house number, a PIN code, an amount, an order number
    r"\b(my|mine)\b|\b(i am|i'm|im|iam|we are|we're|me)\s+(at|in|near|here|outside|standing|reached|coming from)\b|\bi('ll| will)\s+(send|share)\b|\bour\s+(home|house|address|location)\b",
    r"\b(order|orders|parcel|courier|delivery|deliver|delivered|shipment|tracking|track|saree|sarees|product|products|item|items|photo|photos|pic|pics|picture|pictures|video|price|prices|rate|rates|cost|payment|refund|bill|catalogue|catalog|cheera)\b",
    r"\b(naa|na|maa|nenu|memu)\s+(address|adress|location|intlo|illu|intiki)\b|\bnenu\b.{0,20}\b(unna|unnanu|vunna|vunnanu)\b",
    r"నా\s*(అడ్రస్|అడ్రెస్|లొకేషన్|లోకేషన్|చిరునామా)|మా\s*(ఇంటి|ఇల్లు|అడ్రస్|లొకేషన్)|నేను.{0,20}ఉన్నాను|ఆర్డర్|పార్సెల్|డెలివరీ|చీర|ఫోటో|ధర|రేటు",
    r"मेरा|मेरी|मेरे|हमारा|हमारी|मैं\s.{0,20}(हूँ|हूं)|पता\s*नहीं|पता\s*चल|ऑर्डर|पार्सल|डिलीवरी|साड़ी|फोटो|कीमत|दाम|रेट",
    r"ನನ್ನ|ನಮ್ಮ|ನಾನು|ಆರ್ಡರ್|ಪಾರ್ಸೆಲ್|ಡೆಲಿವರಿ|ಸೀರೆ|ಫೋಟೋ|ಬೆಲೆ",
)]


def asks_for_location(text: str) -> bool:
    """True only when the message is SURELY the customer asking where the shop is. Unsure is False (the usual reply goes on)."""
    flat = " ".join(str(text or "").split())
    if not flat or len(flat) > MAX_CHARS:
        return False
    if any(p.search(flat) for p in _NEGATIVE):
        return False
    return bool(_ALONE.match(flat)) or any(p.search(flat) for p in _POSITIVE)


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
    "en": {"address": "Our shop address: {address}", "hours": "Timings: {hours}", "link": "Google Maps: {url}", "only_link": "Here is our shop on Google Maps: {url}"},
    "te": {"address": "మా shop address: {address}", "hours": "Timings: {hours}", "link": "Google Maps లో చూడండి: {url}", "only_link": "మా shop Google Maps లో ఇక్కడ ఉంది: {url}"},
    "hi": {"address": "हमारी shop का address: {address}", "hours": "Timings: {hours}", "link": "Google Maps: {url}", "only_link": "Google Maps पर हमारी shop: {url}"},
    "kn": {"address": "ನಮ್ಮ shop address: {address}", "hours": "Timings: {hours}", "link": "Google Maps: {url}", "only_link": "Google Maps ನಲ್ಲಿ ನಮ್ಮ shop: {url}"},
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


def _render(language: Lang, place: dict[str, Any], url: str) -> str:
    words = _WORDS[language]
    address = address_text(place)
    hours = hours_text(place.get("hours"), language)
    if not address:
        lines = [words["only_link"].format(url=url)]
        if hours:
            lines.insert(0, words["hours"].format(hours=hours))
        return "\n".join(lines)
    return "\n".join([words["address"].format(address=address), *([words["hours"].format(hours=hours)] if hours else []), words["link"].format(url=url)])


def reply_for(text: str, place: dict[str, Any] | None, language: str | None = None) -> LocationReply | None:
    """The fixed reply to a SURE location request, or None (not sure, no saved link, or a saved value that is not a Google Maps link): then the usual reply goes on.
    `place` is {name, town, address_line, area, pincode, maps_url, hours}; `language` overrides the script of the message (a language without words here gets English)."""
    if not isinstance(place, dict) or not asks_for_location(text):
        return None
    url = place.get("maps_url")
    if not isinstance(url, str) or not is_maps_url(url):
        return None
    chosen = language or detect_language(text)
    lang: Lang = chosen if chosen in _WORDS else "en"
    said = _render(lang, place, url)
    return LocationReply(text=said, language=lang, gloss_en=_render("en", place, url) if lang != "en" else None)
