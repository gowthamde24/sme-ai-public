"""How a reply opens (26 Dec 2026, a real Telugu call: "నాకు పెళ్ళి కాదు" was answered with "అవునండీ, అర్థమైంది. ..."): the voice's check behind the instruction in persona.py, for Telugu, Hindi, Kannada and English.
  * a yes word opens a reply only when the caller asked a yes/no question, whether we are there, or whether this is an AI. After a statement or a what / how much / when / where question it is taken out;
  * when it is not clear what the caller said (`UNSURE`), the yes stays, unless the reply before opened with one too;
  * any other acknowledgement ("సరేనండీ", "ठीक है जी", "ಸರಿ ರೀ", "okay") is taken out when the reply before opened with the same one;
  * so is one that the caller heard a moment ago as a listening sound (backchannel.py), also on an outgoing goal call.
It looks only at a piece that is spoken now anyway and never leaves it empty: a reply that is only the word stays. A yes to a clear yes/no question always stays, also twice running. Whether that yes is true is not judged here
(false_yes.py takes it out in front of "I don't know"). The caller's words are read, never kept here or logged; of our reply only the kind of its opener is remembered."""

# ruff: noqa: E501
from __future__ import annotations

import re
import unicodedata
from typing import Any

YES_NO, UNSURE, OTHER = "yes_no", "unsure", "other"


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def _rx(*parts: str) -> re.Pattern[str]:
    return re.compile(_nfc("|".join(parts)), re.IGNORECASE)


_L = r"[\w\u0900-\u0963\u0c00-\u0c7f\u0c80-\u0cff\u200c\u200d]"   # a letter, or a vowel sign (which \w leaves out)
_B, _E = rf"(?<!{_L})", rf"(?!{_L})"

# ------------------------------------------------------------------------------------------------ our own opener
_POLITE = r"(?:\s*(?:అండీ|అండి)|\s+(?:సార్|మేడం|जी|सर|मैडम|ರೀ|ಸಾರ್|ಮೇಡಂ|sir|madam|ma'am))?"
_OPENERS: tuple[tuple[str, re.Pattern[str]], ...] = tuple((name, _rx(rf"^\s*(?:{words}){_POLITE}{_E}")) for name, words in (
    ("yes", r"అవునండీ|అవునండి|అవునవును|అవును|जी\s+हाँ|जी\s+हां|हाँ|हां|ಹೌದು|yes|yeah|yep"),
    ("sare", r"సరేనండీ|సరేనండి|సరే"),
    ("alage", r"అలాగేనండీ|అలాగేనండి|అలాగే"),
    ("theek", r"ठीक\s+है|ठीक"),
    ("accha", r"जी\s+अच्छा|अच्छा"),
    ("ji", r"जी"),
    ("sari", r"ಸರಿ"),
    ("aytu", r"ಆಯ್ತು"),
    ("okay", r"okay|ok|ఓకే|ओके|ಓಕೆ"),
    ("sure", r"sure"),
    ("got it", r"got\s+it"),
    ("alright", r"all\s*right"),
    ("i see", r"i\s+see"),
))
_MARK = re.compile(r"\s*[,.!।…-]+\s*")
_CLOSES = _rx(r"\bthank|\bbye\b|థాంక్|ధన్యవాద|धन्यवाद|थैंक|शुक्रिया|ಧನ್ಯವಾದ|ಥ್ಯಾಂಕ್")   # "సరే అండి, thank you.": the calm goodbye is one line
_HANGS = _rx(rf"^(?:అని|అన్న|అంటే|కానీ|కాని|కదా|लेकिन|मगर|पर|ಆದ್ರೆ|ಆದರೆ|ಅಂತ|ಅಂದ್ರೆ|but|and|or|then){_E}")   # cannot begin a reply
_SAYS_AI = _rx(rf"{_B}(?:AI|ఏఐ|ఎఐ|एआई|ಎಐ|robot|assistant|అసిస్టెంట్\S*|असिस्टेंट|ಅಸಿಸ್ಟೆಂಟ್){_E}")

# ------------------------------------------------------------------------------------------------ what the caller said
# "anything", "any time": no question words, although they begin like one
_ANY = _rx(rf"{_B}[ఎఏ]{_L}*ైనా{_E}", rf"{_B}[ಎಏಯ]{_L}*ಾದ(?:್ರೂ|ರೂ|್ರು){_E}")
_WH = _rx(
    r"\b(?:what|whats|when|where|which|who|whose|why|how)\b",
    rf"{_B}(?:ఎంత|ఎన్ని|ఎప్పు|ఎప్పటి|ఎక్కడ|ఎవర|ఎవరి|ఎందుకు|ఎలా|ఎటు|ఎట్లా|ఏమి|ఏమిటి|ఏంటి|ఏంది|ఏది|ఏవి){_L}*|{_B}(?:ఏం|ఏ|ఏమండీ){_E}",
    rf"{_B}(?:कब|कितन{_L}*|कहाँ|कहां|कौन{_L}*|किधर|किस(?!ी){_L}*|किन|कैसे|कैसा|कैसी|क्यों){_E}|क्या\s+(?:है|हैं|हुआ|price|rate|time|timings?|प्राइस|रेट|दाम|टाइम|टाइमिंग|समय|नाम){_E}",
    rf"{_B}(?:ಎಷ್ಟ|ಯಾವಾಗ|ಯಾವ|ಎಲ್ಲಿ|ಯಾರ|ಯಾಕ|ಹೇಗ|ಏನ|ಏಕೆ){_L}*",
)
_ASKS = _rx(
    # Telugu: the question vowel on a verb, on "is it so?", on "-is it" ("ఈ నంబరేనా"), or a separate ఆ ("shop ఆ?")
    rf"(?:ఉంద|ఉన్నాయ|ఉన్నార|ఉన్నావ|ఉంటుంద|ఉంటాయ|ఉంటార|తుంద|తాయ|తార|తావ|శార|చ్చార|న్నార|గలర|(?<=[\u0c00-\u0c7f])(?:వచ్చ|ొచ్చ)|కావాల|వచ్చింద|వచ్చాయ|అయ్యింద|అయింద|అయ్యాయ|కాద|అవున|ఓకేన|ేన|యన|పన|ప్పన)ా(?:అండీ|అండి|ండీ|ండి)?{_E}",
    rf"లేదా(?:అండీ|ండీ)?\s*(?:అండీ|అండి)?\s*[?.!]*\s*$|{_B}(?!(?:ఆ|అవును|సరే|హా)\s){_L}+\s+ఆ\s*(?:అండీ|అండి)?\s*[?.!]*\s*$|{_B}(?:కదా|కదండీ|కదండి){_E}",
    # Hindi
    rf"^\W*(?:(?:जी|हेलो|हैलो|नमस्ते|तो|अच्छा|भैया|सर|मैडम|आप|आपके\s+पास|आपकी\s+दुकान)\W+)*क्या{_E}(?!\s+(?:है|हैं|हुआ|price|rate|time|timings?|प्राइस|रेट|दाम|टाइम|टाइमिंग|समय|नाम){_E})|{_B}क्या\s*[?।.]*\s*$|(?:है|हैं)\s+(?:ना|न)\s*[?।.]*\s*$|{_B}सही\s+है\s*\?",
    # Kannada
    rf"(?:ದೆಯ|ದೆಯ್|ದ್ಯ|ದಿಯ|ವೆಯ|ೀರ|ತ್ತ|ತ್ತದ|ಹುದ|ಲ್ವ|ೌದ|ೇಕ|ತಾರ|ದ್ದಾರ|ದ್ಯಂತ|ೇನ|ಪನ್ನ|ಲಿಲ್ವ)ಾ{_E}|ದೆಯೇ{_E}|{_L}+\s+(?:ನಾ|ಆ)\s*[?.!]*\s*$",
    # written in Latin letters
    r"\b(?:und[h]?aa?|unnaya|unnayaa|unnara|unnaraa|hai\s+kya|ideya|idya|idiya)\b",
)
_ASKS_EN = _rx(
    r"^\W*(?:(?:hello|hi|hey|ok|okay|so|and|but|yes|no|sir|madam|ma'am|please|well|also|then|excuse\s+me|good\s+(?:morning|afternoon|evening))\W+)*(?:(?:do|does|did|is|are|was|were|has|isn't|aren't)\b(?!\s+(?:not|ok|okay|fine|good|come)\b)"
    r"|(?:can|could|will|would|shall|should|may|have|don't|won't|can't)\s+(?:you|i|we|they|it|he|she|the|this|that|there|your|my|some\w+|any\w+)\b)",
    r"\b(?:do|are|can|will|could|would|did|have)\s+you\b|\b(?:can|may|shall|should|could)\s+(?:i|we)\b|\bany(?:body|one)\s+there\b",
)
_PRESENT = _rx(r"\byou\s+there\b|\bhear\s+me\b|सुनाई\s+दे|सुन\s+रह")   # "are you there?"; the other languages ask it with their question sign
_GREETS = _rx(r"^\W*(?:(?:hello|hi|hey|namaste|namaskaram|good\s+(?:morning|afternoon|evening)|హలో|హాయ్|నమస్తే|నమస్కారం|అండీ|అండి|हेलो|हैलो|हलो|नमस्ते|नमस्कार|जी|ಹಲೋ|ಹಾಯ್|ನಮಸ್ತೆ|ನಮಸ್ಕಾರ|ರೀ|sir|madam)\W*)+$")
# may be a yes/no question that the recogniser wrote without its sign
_PERHAPS_TE = _rx(rf"{_L}ా\s*(?:అండీ|అండి|సార్|మేడం)?\W*$|(?:ఉందండీ|ఉందండి|ఉన్నాయండీ|ఉన్నాయండి|ఉన్నారండీ|ఉన్నారండి)\W*$|^\W*మరి{_E}")
_NO_QUESTION_TE = _rx(rf"(?:స్తా|ప్తా|ంటా|ళ్తా|ళతా|డతా|డుతా|గుతా|{_B}(?:కూడా|ఇంకా|చాలా|బాగా|అలా|ఇలా|మా|అమ్మా|అన్నా|అక్కా)|గా|లా)\s*(?:అండీ|అండి|సార్|మేడం)?\W*$")
_PERHAPS_HI = _rx(r"(?:है|हैं|हो|गा|गे|गी|ता|ते|ती)\s*(?:जी|सर|मैडम)?\s*$")
_THEIRS_HI = _rx(rf"{_B}(?:आप|आपके|आपकी|आपका|तुम{_L}*|सकत{_L}*|मिल{_L}*|खुल{_L}*|दुकान|ओपन|open|available)")
_OWN_HI = _rx(rf"{_B}(?:मैं|मैंने|मुझे|मेरा|मेरी|मेरे|हम|हमें|हमने|हमारा|हमारी|हमारे){_E}")
_PERHAPS_KN = _rx(rf"{_L}ಾ\s*(?:ರೀ|ಸಾರ್|ಮೇಡಂ)?\W*$")
_NO_QUESTION_KN = _rx(rf"{_B}(?:ಹಾ|ಅಮ್ಮಾ|ಅಣ್ಣಾ|ಅಕ್ಕಾ)\W*$")
_PERHAPS_EN = _rx(r"^\W*(?:(?:hello|ok|okay|so|and|but|then)\W+)*(?:you|your|still|open|available|what\s+about|how\s+about|any)\b|\b(?:if|whether)\s+(?:you|it|there|the|i|we)\b|\b(?:right|correct)\W*$")
_NOT_SAID = _rx(rf"{_B}(?:కాదు|లేదు|లేవు|లేను|లేడు|వద్దు|కాలేదు|నేను\s+కాను|नहीं|नही|मत|ಇಲ್ಲ|ಅಲ್ಲ|ಬೇಡ){_L}*\s*(?:అండీ|అండి|है|हैं|हूँ|हूं|जी|ರೀ)?\W*$|\b(?:not|never|don't|didn't|haven't|isn't|no)\b")
_SENTENCES = re.compile(r"(?<=[.?!।])\s+|\s+and\s+(?=(?:do|does|is|are|can|will)\b)|,\s+(?=(?:do|does|is|are|can|will)\s)", re.IGNORECASE)   # (also "when I come on Sunday, will you be open?")


def _one(said: str) -> str:
    """What one sentence of the caller is."""
    plain = _ANY.sub(" ", said)
    wh, asks, asks_en = _WH.search(plain), _ASKS.search(said), _ASKS_EN.search(plain)
    if wh:   # "can you tell me what it costs?" may be answered with a yes, "what do you have?" not
        return UNSURE if asks or asks_en and asks_en.start() < wh.start() or _PERHAPS_EN.search(said) else OTHER
    if asks or asks_en:
        return YES_NO
    if "?" in said:
        return YES_NO
    if _NOT_SAID.search(said):
        return OTHER
    if _PERHAPS_TE.search(said) and not _NO_QUESTION_TE.search(said) or _PERHAPS_KN.search(said) and not _NO_QUESTION_KN.search(said) or _PERHAPS_EN.search(said):
        return UNSURE
    if _PERHAPS_HI.search(said) and _THEIRS_HI.search(said) and not (_OWN_HI.search(said) and "सक" not in said):
        return UNSURE
    return OTHER


def asked(caller: str) -> str:
    """Did the caller ask something a yes can answer? YES_NO, UNSURE or OTHER (a statement, or a question that asks for more than yes or no)."""
    text = _nfc(caller).replace("’", "'").strip()
    if not text or _GREETS.match(text):
        return UNSURE   # "హలో": "అవునండీ, చెప్పండి." is a good answer
    if _PRESENT.search(text) and not _NOT_SAID.search(text) and "नहीं" not in text:
        return YES_NO
    kinds = {_one(s) for s in _SENTENCES.split(text) if s.strip()}
    return next((k for k in (YES_NO, UNSURE) if k in kinds), OTHER)


def _opener(text: str) -> tuple[str, int] | None:
    """(the kind of acknowledgement this text begins with, where the rest begins)."""
    for name, words in _OPENERS:
        if (m := words.match(text)) is None:
            continue
        mark = _MARK.match(text, m.end())
        if mark is not None:
            return name, mark.end()
        if not text[m.end() :].strip():
            return name, len(text)
        if name == "yes" and text[m.end()].isspace():
            return name, m.end() + 1   # "అవునండీ ఉన్నాయ్"; the other words may belong to what follows them ("సరే మరి", "sure thing")
        return None
    return None


class Openers:
    """One per call: remembers the kind of opener of the reply before this one."""

    def __init__(self) -> None:
        self._before: str | None = None
        self._now: str | None = None
        self._spoke = False
        self._asked = UNSURE
        self.taken_out = 0
        self.line: Any = None   # the phone line (set by the call): its `listening_word` is the last listening sound since our last reply

    def heard(self, caller: str) -> None:
        """The caller's turn: a new reply begins."""
        if self._spoke:   # (a turn that nothing was said to does not count as a reply)
            self._before = self._now
        self._now, self._spoke = None, False
        self._asked = asked(caller)

    def said(self, text: str) -> None:
        """What the voice was really given; the first piece of a reply counts."""
        if not self._spoke and text.strip():
            found = _opener(_nfc(text))
            self._now, self._spoke = found[0] if found else None, True
            if self._sound():
                self.line.listening_word = ""

    def _sound(self) -> str:
        word = getattr(self.line, "listening_word", "")
        return word if isinstance(word, str) else ""

    def checked(self, text: str, *, only_yes: bool = False) -> str:
        """The first piece of a reply as it may be spoken. `only_yes`: the other acknowledgements are left alone (an outgoing goal call may say "Okay." and its question again)."""
        out = _nfc(text)
        sound = _opener(_nfc(self._sound()))
        changed = False
        for _ in range(3):   # "అవునండీ, సరేనండీ, ..."
            found = _opener(out)
            if found is None:
                break
            name, end = found
            rest = out[end:].lstrip()
            again = name == self._before
            if name == "yes":
                stays = self._asked == YES_NO or self._asked == UNSURE and not again or _SAYS_AI.search(rest) is not None
            else:
                stays = (only_yes or not again) and not (sound is not None and sound[0] == name)
            if stays or not re.search(r"[^\W_]", rest) or _HANGS.match(rest) or name != "yes" and _CLOSES.search(rest):
                break
            out, changed = rest[:1].upper() + rest[1:], True
            self.taken_out += 1
        return out if changed else text
