"""Is this message a request to stop? (job BR). WHOLE-message match only (after trimming, lower-casing and removing punctuation): "STOP" stops, "please stop by tomorrow" does not. English, Hindi,
Telugu and Kannada words, and the same words written in English letters. The lists are a first draft written without a native reader: a person who reads each language should check them (the same
caveat as the other language assets); a missed word costs nothing worse than the owner stopping the person by hand, a false match is prevented by the whole-message rule. Words that also mean a plain "no" (వద్దు, ಬೇಡ, "end", "cancel") are left out on purpose: a "no" to a question is not an opt-out.

An opt-out that is missed is the costly mistake, so the owner also sees every inbound message in the inbox and can stop a contact by hand (POST .../suppress is the existing CRM route)."""

from __future__ import annotations

import unicodedata

_APOSTROPHES = dict.fromkeys(map(ord, "'’‘`´ʼ"), None)   # removed, not spaced: "don't" = "dont"
_INVISIBLE = frozenset(range(0xFE00, 0xFE10)) | {0x20E3}                       # emoji variation selectors and the keycap mark (category M, so named here)

EN = {"stop", "stopp", "stop all", "stop it", "stop messages", "stop messaging", "stop messaging me", "stop sending", "stop sending messages", "stop sending me messages",
      "stop all messages", "unsubscribe", "unsubscribe me", "opt out", "optout", "quit", "remove me", "do not message", "do not message me", "dont message",
      "dont message me", "dont send messages", "do not send messages", "no more messages"}
HI = {"बंद", "बंद करो", "बंद कर दो", "बंद करें", "बंद कीजिए", "मैसेज मत भेजो", "मैसेज मत करो", "रोको", "रुको", "स्टॉप", "स्टाप", "मैसेज बंद करो", "संदेश बंद करो",
      "सदस्यता रद्द", "अनसब्सक्राइब"}
TE = {"ఆపండి", "ఆపు", "ఆపేయండి", "ఆపేయి", "నిలిపివేయండి", "నిలిపివేయి", "స్టాప్", "స్టాపు", "మెసేజ్ ఆపండి", "సందేశాలు ఆపండి", "మెసేజ్ చేయకండి", "మెసేజ్ పంపకండి",
      "అన్‌సబ్‌స్క్రైబ్"}
KN = {"ನಿಲ್ಲಿಸಿ", "ನಿಲ್ಲಿಸು", "ನಿಲ್ಲಿಸಿಬಿಡಿ", "ಸ್ಟಾಪ್", "ಮೆಸೇಜ್ ನಿಲ್ಲಿಸಿ", "ಸಂದೇಶ ನಿಲ್ಲಿಸಿ", "ಮೆಸೇಜ್ ಕಳಿಸಬೇಡಿ"}
TRANSLITERATED = {"band karo", "band kar do", "band karein", "band kijiye", "nilipiveyandi", "ruko", "message band karo", "aapandi", "apandi", "aapu",
                  "message aapandi", "message cheyakandi", "nillisi", "nillisu", "message nillisi"}
# politeness at the start or the end does not change a stop: "please stop", "stop pls", "దయచేసి ఆపండి", "कृपया बंद करें", "ದಯವಿಟ್ಟು ನಿಲ್ಲಿಸಿ"
POLITE = frozenset({"please", "pls", "plz", "plss", "kindly", "pl", "dayachesi", "kripya", "kripaya", "dayavittu", "దయచేసి", "कृपया", "ದಯವಿಟ್ಟು"})
# "don't send" / "mat bhejo" alone can answer "Shall I send the photos?": not a full stop, but a person looks (mentions_opt_out)
BARE_MENTIONS = frozenset({"dont send", "do not send", "mat bhejo", "मत भेजो", "pampakandi", "పంపకండి", "ಕಳಿಸಬೇಡಿ"})
# a stop word inside a longer message: the customer is NOT stopped, but no automatic reply goes to that message and the chat waits for a person
CORE = frozenset({"stop", "stopp", "unsubscribe", "optout", "ఆపండి", "ఆపేయండి", "నిలిపివేయండి", "స్టాప్", "ನಿಲ್ಲಿಸಿ", "ಸ್ಟಾಪ್", "स्टॉप", "aapandi", "apandi", "nillisi"})
NOT_BEFORE = frozenset({"bus", "metro", "nearest", "non", "dont", "one", "full", "pit", "బస్", "बस", "ಬಸ್"})   # bus stop, non-stop, don't stop, one stop shop, full stop
NOT_AFTER = frozenset({"by", "shop", "over", "point", "near", "daggara", "లో", "దగ్గర", "दगर"})   # stop by tomorrow, stop over, stop daggara
MAX_CLEAN = 60


def _norm(text: str) -> str:
    """NFKC, case folded, apostrophes removed; punctuation of every script (the danda too), symbols, currency signs and emoji become spaces; invisible
    joiners and emoji selectors are dropped (on both sides, so a phrase written with a ZWNJ still matches). The database's app.text_is_only_a_stop does the same."""
    out: list[str] = []
    for ch in unicodedata.normalize("NFKC", text).casefold().translate(_APOSTROPHES):
        cat = unicodedata.category(ch)
        if cat == "Cf" or ord(ch) in _INVISIBLE:
            continue
        out.append(" " if cat[0] in "PSZ" or cat == "Cc" or ch.isspace() else ch)
    return " ".join("".join(out).split())


def _tidy(tokens: list[str]) -> list[str]:
    """One letter per word ("S T O P") joined; politeness at either end dropped; a word said twice in a row ("STOP STOP") counted once."""
    if len(tokens) > 1 and all(len(t) == 1 and t.isascii() and t.isalpha() for t in tokens):
        tokens = ["".join(tokens)]
    while tokens and tokens[0] in POLITE:
        tokens = tokens[1:]
    while tokens and tokens[-1] in POLITE:
        tokens = tokens[:-1]
    out: list[str] = []
    for t in tokens:
        if not out or out[-1] != t:
            out.append(t)
    return out


def clean(text: str | None) -> str | None:
    """The text as both sides compare it, or None when it is longer than MAX_CLEAN characters after cleaning (a long message is never only a stop)."""
    n = _norm(text or "")
    if not n or len(n) > MAX_CLEAN:
        return None
    return " ".join(_tidy(n.split()))


PHRASES: frozenset[str] = frozenset(" ".join(_tidy(_norm(p).split())) for p in EN | HI | TE | KN | TRANSLITERATED)
_MULTI = tuple(p.split() for p in PHRASES if " " in p)


def is_optout(text: str | None) -> bool:
    c = clean(text)
    return c is not None and c in PHRASES


def mentions_opt_out(text: str | None) -> bool:
    """A message that is NOT only a stop but asks to stop, or a bare "don't send": no automatic reply to it, a person looks (the customer is not stopped)."""
    n = _norm(text or "")
    if not n or is_optout(text):
        return False
    tokens = _tidy(n.split())
    joined = " ".join(tokens)
    if joined in BARE_MENTIONS:
        return True
    for k, t in enumerate(tokens):
        if t in CORE:
            before = tokens[k - 1] if k else ""
            after = tokens[k + 1] if k + 1 < len(tokens) else ""
            if before in NOT_BEFORE or after in NOT_AFTER:
                continue
            return True
    return any(tokens[k : k + len(m)] == m for m in _MULTI for k in range(len(tokens) - len(m) + 1))
