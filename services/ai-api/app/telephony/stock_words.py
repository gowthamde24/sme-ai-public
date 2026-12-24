"""No call promises stock (gate C, 24 Dec 2026). The catalogue's stock word is what the shop chose once ("in stock" when it chose nothing), it is not live, and the counts some shops keep never reach a call. The fact pack
hands that word to the model, which then says "... and it is in stock". Only that claim is cut: "Yes, we have the green one, for weddings, and it is in stock." -> "Yes, we have the green one, for weddings."
Only a sentence with the word stock is touched: "Dr. Rao is available today" and "it is today" are about people and days (review, 24 Dec 2026). What is no claim stays: "out of stock", "the owner will check if it is in stock", a question. Pure functions; no words are ever logged."""

# ruff: noqa: E501
from __future__ import annotations

import re

from app.telephony.clock_words import nfc

_LETTER = r"[^\W\d_]|[\u0900-\u0963\u0c00-\u0c63\u0c80-\u0ce3\u200c\u200d]"
_B, _E = rf"(?<!{_LETTER.replace('|', ')(?<!')})", rf"(?!{_LETTER})"


def _rx(pattern: str) -> re.Pattern[str]:
    return re.compile(nfc(pattern), re.IGNORECASE)


# ---- English
_NOW = r"(?:right now|just now|now|currently|today|at the moment|at present|presently|as of now)"
_IN_STOCK = r"(?:in (?:our |the )?stock|ready stock|in ready stock|stock (?:is )?(?:available|ready))"
_MORE = rf"(?:\s+(?:{_NOW}|also|as well|too|with us|here|at (?:the|our) (?:shop|store)|in (?:the|our) (?:shop|store)|for you|ready|available))*"
_ADV = rf"(?:\s+(?:{_NOW}|also|still|all|both|already|available|ready|very much))*"
_LINK = r"(?:(?:and|so|also|plus|but|that|which|yes)\s+)*"
_EN_CLAIM = _rx(rf"\b{_IN_STOCK}\b|\bstock (?:of|for)\b|\b(?:have|got) (?:it |them )?(?:plenty of |enough |good |the )?stock\b")
_EN_ONLY = _rx(rf"^{_LINK}(?:(?:it|they|this|that|these|those|this one|that one|we)\b(?:'s|'re|’s|’re)?\s*)?(?:(?:is|are|was|have|has|got|do have|(?:should|must|will|would) be)\b\s*)?(?:(?:it|them|this|that)\s+)?{_ADV}\s*(?:(?:{_IN_STOCK}|(?:plenty of |enough |good |the )?stock)\b){_MORE}$")
_EN_THING = _rx(rf"^(?P<link>(?:(?:and|so|also|plus|but|yes)\s+)*)(?P<thing>(?!(?:it|they|there|we|you|he|she|i|here|what|which)\b)\S(?:.{{0,70}}?\S)?)(?<!\bthat)(?<!\bwhich)\s+(?:is|are){_ADV}\s+{_IN_STOCK}{_MORE}(?P<rest>\s.*)?$")
_EN_DOUBT = _rx(r"\b(?:if|whether|not|no(?!\.\s*\d)|never|cannot|without|check\w*|confirm\w*|ask\w*|once|when|unless|until|depend\w*|sure|may|might|maybe|know|tell|out of|what\w*|new stock|back in stock)\b|n['’]t\b")
# who is there now, or whether the shop is: not about a thing it sells
_WHO = _rx(r"\b(?:owner|manager|staff|team|doctor|tailor|someone|somebody|we are|we're|i am|i'm|shop is|store is|offer|slots?|appointments?|delivery|service)\b|ఓనర్|షాప్|దుకాణ|ఆఫర్|డెలివరీ|ओनर|मालिक|दुकान|शॉप|ऑफर|डिलीवरी|ಓನರ್|ಮಾಲೀಕ|ಅಂಗಡಿ|ಶಾಪ್|ಆಫರ್|ಡೆಲಿವರಿ")

# ---- Telugu, Hindi, Kannada: with the stock word gone, "ఉంది" / "है" / "ಇದೆ" is left: "we have it"
_STOCK = rf"(?:{_B}(?:స్టాక్|స్టాకు|स्टॉक|स्टाक|ಸ್ಟಾಕ್|ಸ್ಟಾಕು|ಸ್ಟಾಕ)|(?<![a-z])stock(?![a-z]))"
_IN = r"(?:[\s\u200c-]*(?:లోనే|లో|में ही|में|मे|ನಲ್ಲಿಯೇ|ನಲ್ಲೇ|ನಲ್ಲಿ|ಿನಲ್ಲಿ|ಲ್ಲಿ|ಅಲ್ಲಿ|ದಲ್ಲಿ))"
_VERB = rf"(?:(?:ఉంది|ఉన్నాయి|ఉన్నాయ్|ఉన్నాయ|ఉంద|ఉంటుంది|ఉంటాయి|ఉన్నది|ఉన్నవి)(?:ండీ|ండి)?|हैं|है|रहता है|रहती है|उपलब्ध|मौजूद|ಇದೆ|ಇವೆ|ಇದ್ದಾವೆ|ಇರುತ್ತೆ|ಇರುತ್ತದೆ|ಇರುತ್ತವೆ|ಉಂಟು){_E}"
_NOW_IN = rf"{_B}(?:ఇప్పుడే|ఇప్పుడు|ప్రస్తుతం|ఈరోజు|ఈ రోజు|अभी|फिलहाल|फ़िलहाल|इस समय|इस वक्त|आज|ಈಗಲೇ|ಈಗ|ಸದ್ಯಕ್ಕೆ|ಸದ್ಯ|ಇವತ್ತು){_E}|\b(?:right now|now|currently)\b"
_READY = rf"(?:{_B}(?:రెడీ|रेडी|तैयार|ರೆಡಿ)\s+|\bready\s+)"
_BETWEEN = r"(?:\s+(?:కూడా|రెడీగా|బాగా|भी|ही|ಕೂಡ|ಸಹ|available(?:\s*గా)?|అందుబాటులో|उपलब्ध|ಲಭ್ಯ))?"
_THERE = _rx(rf"(?:(?:{_NOW_IN})\s+)?(?:{_READY})?(?:\bin stock(?![a-z]){_IN}?|{_STOCK}{_IN})(?=[\s,.!।]|$)(?:\s+(?:{_NOW_IN}))?|(?:(?:{_NOW_IN})\s+)?(?:{_READY})?{_STOCK}(?:\s+(?:{_NOW_IN}))?(?={_BETWEEN}\s*{_VERB})")
_IN_DOUBT = _rx(rf"లేదు|లేవు|లేదో|లేదా|ఉందా|ఉందో|ఉన్నాయా|ఉన్నాయో|ఉంటే|కనుక్క|అడిగి|చూసి|చెక్|తెలియదు|తెలీదు|కొత్త\s|{_B}(?:नहीं|नही|अगर|यदि|पूछ|चेक|देखकर|पता|नया|क्या)|ಇಲ್ಲ|ಇದೆಯಾ|ಇದೆಯೇ|ಇದೆಯೋ|ಇದ್ರೆ|ಇದ್ದರೆ|ಇದ್ಯಾ|ಕೇಳಿ|ಚೆಕ್|ನೋಡಿ|ಗೊತ್ತಿಲ್ಲ|ಹೊಸ\s|\b(?:out of|not|new|check|confirm)\b")
_INDIC = re.compile(r"[\u0900-\u097f\u0c00-\u0cff]")
_SMALL = _rx(rf"(?:{_B}(?:అది|ఇది|అవి|ఇవి|మరియు|ఇంకా|కూడా|అండీ|అండి|మా దగ్గర|మన దగ్గర|और|वह|वो|यह|ये|भी|जी|हमारे पास|ही|ಮತ್ತು|ಅದು|ಇದು|ಅವು|ಇವು|ರೀ|ಕೂಡ|ನಮ್ಮಲ್ಲಿ|ನಮ್ಮ ಹತ್ತಿರ|available|అందుబాటులో|उपलब्ध|ಲಭ್ಯ){_E}|{_VERB}|{_NOW_IN})")
_HAVE = {"en": "we have it", "te": "ఉంది అండీ", "hi": "हमारे पास है", "kn": "ಇದೆ ರೀ"}
_YES = _rx(r"^\W*(?:yes|yeah|sure|of course|okay|ok|అవునండీ|అవునండి|అవును|అవునవును|ఉందండీ|हाँ जी|हां जी|जी हाँ|जी हां|हाँ|हां|जी|ಹೌದು ರೀ|ಹೌದು|ಹೂಂ|ಹ್ಞೂಂ)(?:\s+(?:అండీ|అండి|जी|ರೀ))?\W*$")
_CUT_HERE = _rx(rf"(?:\b(?:in|is|are|it's|ready|available|stock)|{_STOCK}{_IN}?)\s*$")


# a full stop that ends no sentence: "Dr. Rao", "Rs. 1,500", "No. 5"
_SHORT = "".join(rf"(?<!\b{w}\.)" for w in ("Dr", "Mr", "Mrs", "Ms", "Rs", "Smt", "Prof", "St")) + "".join(rf"(?<!{w}\.)" for w in ("రూ", "रु", "रू", "ರೂ", "డా", "डॉ", "ಡಾ"))
_SENTENCES = _rx(rf"(?<=[.!?।]){_SHORT}(?!(?<=\bno\.)\s+\d)\s+")


def cut_inside(piece: str) -> bool:
    """Do these first words of a reply stop in the middle of what may be such a claim ("the green one is in")? Then they wait for the rest."""
    return bool(_CUT_HERE.search(nfc(piece)))


def _bare(clause: str) -> str:
    return clause.strip(" ,;:.!?।—-")


def _look(clause: str) -> tuple[str, bool]:
    """(the clause without its claim; True when it was nothing but the claim)."""
    body = _bare(clause)
    if not _INDIC.search(body):
        if not _EN_CLAIM.search(body) or _EN_DOUBT.search(body) or _WHO.search(body):
            return clause, False
        if _EN_ONLY.match(body):
            return "", True
        if m := _EN_THING.match(body):
            thing = re.sub(r"^(?:the|our|both|all|a|that|this|these|those)\b", lambda x: x[0].lower(), m["thing"], flags=re.IGNORECASE)   # ("The green one is in stock": "We have the green one")
            return clause.replace(body, f"{m['link']}we have {thing}{m['rest'] or ''}", 1), False
        out = re.sub(r"\b(?:ready stock|stock) (?:of|for)\s+", "", body, flags=re.IGNORECASE)
        out = re.sub(rf"\s*\b{_IN_STOCK}\b(?:\s+{_NOW}\b)?|(?<=\bavailable)\s+{_NOW}\b", "", out, flags=re.IGNORECASE)
        return clause.replace(body, " ".join(out.split()), 1), False
    if not _THERE.search(body) or _IN_DOUBT.search(body) or _WHO.search(body):
        return clause, False
    out = _THERE.sub(" ", body)
    if not _bare(_SMALL.sub(" ", out)):
        return "", True
    return clause.replace(body, " ".join(out.split()), 1), False


def without_stock(text: str, language: str, *, spoken: bool = False) -> str:
    """The piece without a promise of stock; "" when it was nothing else and something of the reply was `spoken` already."""
    plain = nfc(text)
    out: list[str] = []
    changed = False
    for sentence in _SENTENCES.split(plain.strip()):
        end = m[0] if (m := re.search(r"[.!?।]+$", sentence)) else ""
        parts = re.split(r"(?<=[,;—])(?!\d)\s*|\s+(?=(?:and|but|which|और|ಮತ್ತು|మరియు)\s)", sentence)
        kept: list[str] = []
        cut = False
        for n, part in enumerate(parts):
            if end.startswith("?") and n + 1 == len(parts):
                kept.append(part)   # a question is no promise
                continue
            rest, only = _look(part)
            cut = cut or rest != part
            if not only:
                kept.append(rest)
            elif not (out or spoken or any(not _YES.match(k) for k in kept if _bare(k))):   # nothing said yet that answers them: "Yes, it is in stock.", "We have it in stock and the price is ..."
                yes = "yes, " if re.match(r"yes\b", part, re.IGNORECASE) else ""
                kept = [*[_bare(k) + "," for k in kept], yes + nfc(_HAVE.get(language, _HAVE["en"])) + ("," if part.rstrip().endswith((",", ";", "—")) else "")]
        if not cut:
            out.append(sentence)
            continue
        changed = True
        if not any(_bare(k) for k in kept):
            continue
        said = " ".join(k.strip() for k in kept)
        said = re.sub(r"\s+([,;.!?।])", r"\1", re.sub(r"[\s,;—]+$", "", said)) if end else said
        if end and not said.endswith(end):
            said = said.rstrip(".!?।") + end
        if not re.match(r"(?:and|but|which|so)\b", said) or not (out or spoken):
            said = said if sentence[:1].islower() else said[:1].upper() + said[1:]
        out.append(said)
    return " ".join(out) if changed else text
