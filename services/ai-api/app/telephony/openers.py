"""How a reply opens (26 Dec 2026, a real Telugu call: every answer began with "అవునండీ" or "సరేనండీ"): the voice's check behind the instruction in persona.py, for Telugu, Hindi, Kannada and English.
  * a yes word goes when the caller clearly asked for more than yes or no ("how much?", "where?");
  * after a clear yes/no question, and whenever the caller named a robot, a machine, an AI or a human being, it always stays;
  * after anything else (a statement, or a question the recogniser wrote without its sign) it stays, unless the model opened the reply before with a yes or an acknowledgement too: heard once, not in every reply;
  * any other acknowledgement ("సరేనండీ", "ठीक है जी", "ಸರಿ ರೀ", "okay") goes when the model opened the reply before with the same one;
  * so does one that the caller heard a moment ago as a listening sound (backchannel.py), also on an outgoing goal call.
It comes after every other check of the voice (talk_training/guard.py): those need the yes to notice that the assistant agreed to something. It looks only at a piece that is spoken now anyway, and leaves no name, title or lone "no"
behind. Whether a yes is true is not judged here (false_yes.py, hours_guard.py). The caller's words are read, never kept here or logged; of our reply only the kind of its opener is remembered."""

# ruff: noqa: E501
from __future__ import annotations

import re
import unicodedata
from typing import Any

YES_NO, UNSURE, MORE = "yes_no", "unsure", "more"
LONGEST = 600   # of a very long turn only its end is read


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def _rx(*parts: str) -> re.Pattern[str]:
    return re.compile(_nfc("|".join(parts)), re.IGNORECASE)


_L = r"[\w\u0900-\u0963\u0c00-\u0c7f\u0c80-\u0cff\u200c\u200d]"   # a letter, or a vowel sign (which \w leaves out)
_B, _E = rf"(?<!{_L})", rf"(?!{_L})"

# ------------------------------------------------------------------------------------------------ our own opener
_TITLES = r"అండీ|అండి|సార్|సర్|మేడం|మేడమ్|जी|सर|मैडम|ರೀ|ಸಾರ್|ಸರ್|ಮೇಡಂ|ಮೇಡಮ್|sir|madam|ma['’]am"
_POLITE = rf"(?:\s*(?:అండీ|అండి)|\s+(?:{_TITLES}))?"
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
_MARK = re.compile(r"\s*[,.!।…;:]+\s*(?:[-–—]+\s+)?|\s+[-–—]+\s+|\s*[–—]+\s*")   # (a word behind a mere space may belong to it: "Yes Bank", "हाँ ना")
_CLOSES = _rx(r"\bthank|\bbye\b|\btake\s+care\b|థాంక్|ధన్యవాద|ఉంటాను|ఉంటానండీ|धन्यवाद|थैंक|शुक्रिया|नमस्ते|ಧನ್ಯವಾದ|ಥ್ಯಾಂಕ್")   # "సరే అండి, thank you.": the calm goodbye is one line
# what cannot stand at the beginning of a reply, or means the opposite without the yes
_HANGS = _rx(rf"^(?:అని|అన్న|అంటే|కానీ|కాని|కదా|లేదు|లేదండీ|లేదండి|కాదు|కాదండీ|వద్దు|लेकिन|मगर|पर|ना|नहीं|नही|मत|ಆದ್ರೆ|ಆದರೆ|ಅಂತ|ಅಂದ್ರೆ|ಇಲ್ಲ|ಅಲ್ಲ|ಬೇಡ|but|and|or|then|no|not|never){_E}")
_ONLY_POLITE = _rx(rf"^\W*(?:(?:{_TITLES}|అమ్మా|please|ప్లీజ్|प्लीज|ಪ್ಲೀಸ್)\W*)+$")
_SAYS_AI = _rx(rf"{_B}(?:AI|ఏఐ|ఎఐ|एआई|ಎಐ|robot|assistant|అసిస్టెంట్\S*|असिस्टेंट|ಅಸಿಸ್ಟೆಂಟ್){_E}")

# ------------------------------------------------------------------------------------------------ what the caller said
# a machine or a human being is named, in whatever sentence: the yes may be the honest answer
_AI_NAMED = _rx(
    r"\b(?:AI|A\.\s?I|bots?|humans?|persons?|persona|people|automated|automatic|recorded|recordings?|insaan|insan|aadmi|manishi\w*|manushi\w*|manushya\w*|manishena|yantra\w*)\b|robo|machine|mishin|masheen|comput|artificial",
    r"రోబో|మెషిన్|మెషీన్|మిషన్|మిషిన్|కంప్యూటర|మనిషి|మనిషే|మనుషు|యంత్ర|రికార్డ|ఏఐ|ఎఐ|ఆర్టిఫి",
    r"रोबो|मशीन|कंप्यूटर|कम्प्यूटर|इंसान|इन्सान|आदमी|यंत्र|रिकॉर्ड|एआई|ए\s?आई",
    r"ರೋಬೋ|ರೊಬೊ|ಮೆಷಿನ|ಮೆಷೀನ|ಮಷೀನ|ಮಷಿನ|ಕಂಪ್ಯೂಟರ|ಮನುಷ್ಯ|ಯಂತ್ರ|ರೆಕಾರ್ಡ|ಎಐ|ಏಐ",
)
_GREETS = _rx(r"^\W*(?:(?:hello|hi|hey|namaste|namaskaram|good\s+(?:morning|afternoon|evening)|హలో|హాయ్|నమస్తే|నమస్కారం|అండీ|అండి|हेलो|हैलो|हलो|नमस्ते|नमस्कार|जी|ಹಲೋ|ಹಾಯ್|ನಮಸ್ತೆ|ನಮಸ್ಕಾರ|ರೀ|sir|madam)\W*)+$")
_ASKS = _rx(
    # Telugu: the question vowel on a verb, on "is it so?", on "-is it" ("ఈ నంబరేనా"), or a separate ఆ ("shop ఆ?")
    r"(?:ఉంద|ఉన్నాయ|ఉన్నార|ఉన్నాడ|ఉన్నావ|ఉంటుంద|ఉంటాయ|ంటార|తుంద|తోంద|తాయ|తార|తాడ|తావ|శార|చార|చ్చార|న్నార|గలర|గలన|సింద|దరద|ండద|తెలుస|నిజమ|(?<=[\u0c00-\u0c7f])(?:వచ్చ|ొచ్చ)|కావాల|కోవాల|రావాల|ట్టాల"
    rf"|వచ్చింద|వచ్చాయ|అయ్యింద|అయింద|అయ్యాయ|కాద|అవున|ఓకేన|ేన|యన|పన|ప్పన)ా(?:అండీ|అండి|ండీ|ండి)?{_E}",
    rf"లేదా(?:అండీ|ండీ)?\s*(?:అండీ|అండి)?\s*[?.!]*\s*$|{_B}(?!(?:ఆ|అవును|సరే|హా)\s){_L}+\s+ఆ\s*(?:అండీ|అండి)?\s*[?.!]*\s*$|{_B}(?:కదా|కదండీ|కదండి){_E}",
    # Hindi
    rf"^\W*(?:(?:जी|हेलो|हैलो|नमस्ते|तो|अच्छा|भैया|भाई|सर|मैडम|आप|आपके\s+पास|आपकी\s+दुकान)\W+)*क्या{_E}(?!\s+(?:है|हैं|हुआ|price|rate|time|timings?|प्राइस|रेट|दाम|टाइम|टाइमिंग|समय|नाम){_E})|(?:है|हैं|हो|हूँ|हूं)\s+क्या\s*[?।.]*\s*$|(?:है|हैं)\s+(?:ना|न)\s*[?।.]*\s*$|{_B}सही\s+है\s*\?|सुनाई\s+दे\s+रह[ाीे]\s+(?:है|हूँ|हूं)",
    # Kannada
    rf"(?:ದೆಯ|ದ್ಯ|ದಿಯ|ವೆಯ|ೀರ|ತ್ತ|ತ್ತದ|ಹುದ|ಬೋದ|ಲ್ವ|ಲ್ಲವ|ೌದ|ೇಕ|ತಾರ|ದ್ದಾರ|ದಾರ|ೇನ|ಪನ್ನ|ಯ್ತ|ಉಂಟ)ಾ{_E}|ದೆಯೇ{_E}|{_L}+\s+(?:ನಾ|ಆ)\s*[?.!]*\s*$",
    # written in Latin letters
    r"\b(?:und[h]?aa?|unnaya|unnayaa|unnara|unnaraa|hai\s+kya|ideya|idya|idiya)\b",
)
_ASKS_EN = _rx(
    r"^\W*(?:(?:hello|hi|hey|ok|okay|so|and|but|yes|no|sir|madam|ma'am|please|well|also|then|uh|um|listen|see|actually|one\s+minute|excuse\s+me|good\s+(?:morning|afternoon|evening))\W+)*(?:(?:do|does|did|is|are|was|were|has|isn't|aren't|didn't|wasn't)\b(?!\s+(?:not|ok|okay|fine|good|come)\b)"
    r"|(?:can|could|will|would|shall|should|may|must|am|have|don't|won't|can't)\s+(?:you|i|we|they|it|he|she|the|this|that|there|your|my|some\w+|any\w+)\b)",
    r"\b(?:do|are|can|will|could|would|did|have)\s+you\b|\b(?:can|may|shall|should|could)\s+(?:i|we)\b|\bany(?:body|one)\s+there\b|\byou\s+there\b|\bhear\s+me\b",
)
# "how much?", "where?": the words that ask for more than yes or no
_WH_INDIC = _rx(
    rf"{_B}(?:ఎంత|ఎన్ని|ఎప్పు|ఎప్పటి|ఎక్కడ|ఎవర|ఎందుకు|ఎలా|ఎటు|ఎట్లా|ఏమి|ఏంటి|ఏంది|ఏది|ఏవి){_L}*|{_B}(?:ఏం|ఏ){_E}",
    rf"{_B}(?:कब|कितन{_L}*|कहाँ|कहां|कौन{_L}*|किधर|किस(?!ी){_L}*|किन|कैसे|कैसा|कैसी|क्यों){_E}|(?<=\s)क्या\s+(?:है|हैं|होगा|रहेगा)\s*(?:जी)?\s*[?।.]*\s*$",
    rf"{_B}(?:ಎಷ್ಟ|ಯಾವಾಗ|ಯಾವ|ಎಲ್ಲಿ|ಯಾರ|ಯಾಕ|ಹೇಗ|ಏನ|ಏಕೆ){_L}*",
)
_WH_EN = _rx(
    r"^\W*(?:(?:hello|hi|hey|ok|okay|so|and|but|yes|no|sir|madam|ma'am|please|well|then|excuse\s+me)\W+)*(?:what|whats|what's|when|where|which|who|whose|why|how)\b(?!\s+(?:about|if|not|come|ever|else)\b|\s+(?:i|we|he|she|they|you)\s+(?!are\b|will\b|do\b|can\b))",
    r"\b(?:how\s+(?:much|many|long|far)|where|what\s+time)\W*$",
)
# ... but not here: "anything", "somebody", "nobody", "however", "how much it is" told or repeated, a no, or a guess behind the question ("how much, two thousand?")
_NOT_CLEAR = _rx(
    rf"ైనా|అయినా|{_B}[ఎఏ]{_L}*[ోూ]{_E}|{_L}ో{_E}|{_B}(?:అప్పుడు|అక్కడ|అంత|అంటే|అని|లేదు|లేవు|కాదు|వద్దు|పర్లేదు|తెలియదు|తెలీదు){_L}*|(?<!ల)ా(?:అండీ|అండి)?\s*[?.!]*\s*$|(?:వేల|వేలు|వంద|వందలు|నూర)\s*[?.!]*\s*$",
    rf"{_B}(?:भी|जब|तब|जो|नहीं|नही|मत|अगर|या|पता|ना|न){_E}|(?:हजार|हज़ार|सौ)(?:\s+(?:का|की|के))?(?:\s+है)?\s*[?।.]*\s*$",
    rf"ಾದ(?:್ರೂ|ರೂ|್ರು){_E}|{_B}[ಎಏಯ]{_L}*[ೋೂ]{_E}|{_L}ೋ{_E}|{_B}(?:ಅಂತ|ಅಂದ್ರೆ|ಇಲ್ಲ|ಅಲ್ಲ|ಬೇಡ|ಗೊತ್ತಿಲ್ಲ){_L}*|ಾ(?:\s+(?:ರೀ|ಸರ್|ಸಾರ್|ಮೇಡಂ))?\s*[?.!]*\s*$|(?:ಸಾವಿರ|ನೂರು)\s*[?.!]*\s*$",
    r"\b(?:not|never|no|nobody|if|whether|or|know|right|correct|aa|ah|na|kya)\b|n't\b|\b(?:\d[\d,.]*|hundred|thousand|lakh|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|o'clock|am|pm)\W*$|,\s*\S",
)
_SENTENCES = re.compile(r"(?<=[.?!।])\s+|\s+and\s+(?=(?:do|does|is|are|can|will)\b)|,\s+(?=(?:do|does|is|are|can|will)\s)", re.IGNORECASE)   # (also "when I come on Sunday, will you be open?")


def _one(said: str) -> str:
    """What one sentence of the caller is."""
    asks = _ASKS.search(said) or not _WH_EN.search(said) and _ASKS_EN.search(said)   # ("what do you have")
    if _WH_INDIC.search(said) or _WH_EN.search(said):
        if not asks and not _NOT_CLEAR.search(said):
            return MORE
        return YES_NO if _ANY.search(said) and not _WH_INDIC.search(_ANY.sub(" ", said)) and asks else UNSURE   # "ఏమైనా ఉందా?" asks yes or no; "can you tell me what it costs?" may be answered with a yes
    return YES_NO if asks or "?" in said else UNSURE


_ANY = _rx(rf"{_B}[ఎఏ]{_L}*ైనా{_E}", rf"{_B}[ಎಏಯ]{_L}*ಾದ(?:್ರೂ|ರೂ|್ರು){_E}")


def asked(caller: str) -> str:
    """Did the caller ask something a yes can answer? YES_NO (surely), MORE (surely more than yes or no), else UNSURE."""
    text = _nfc(caller).replace("’", "'").strip()[-LONGEST:]
    if _AI_NAMED.search(text):
        return YES_NO
    kinds = [_one(s) for s in _SENTENCES.split(text) if s.strip() and not _GREETS.match(s)]
    if YES_NO in kinds:
        return YES_NO
    return MORE if kinds and set(kinds) == {MORE} else UNSURE


def _opener(text: str) -> tuple[str, int] | None:
    """(the kind of acknowledgement this text begins with, where the rest begins); only when a mark, or nothing, follows it."""
    for name, words in _OPENERS:
        if (m := words.match(text)) is None:
            continue
        mark = _MARK.match(text, m.end())
        if mark is not None:
            return name, mark.end()
        return (name, len(text)) if not text[m.end() :].strip() else None
    return None


def _capital(rest: str) -> str:
    return rest[:1].upper() + rest[1:] if re.match(r"[a-z]+(?![A-Za-z])", rest) else rest   # (never "IPhone")


class Openers:
    """One per call: remembers how the model opened the reply before this one."""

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

    def unheard(self) -> None:
        """The reply in progress was not heard: it does not count."""
        self._now, self._spoke = None, False

    def wrote(self, text: str) -> None:
        """The first piece of a reply as the model wrote it. Its opener counts for the next reply also when it is taken out here: else a model that opens every reply with a yes would be heard doing so every second time."""
        if not self._spoke and self._now is None and (found := _opener(_nfc(text))):
            self._now = found[0]

    def said(self, text: str) -> None:
        """What the voice was really given; the first piece of a reply counts."""
        if not self._spoke and text.strip():
            self.wrote(text)
            self._spoke = True
            if self._sound():
                self.line.listening_word = ""

    def _sound(self) -> str:
        word = getattr(self.line, "listening_word", "")
        return word if isinstance(word, str) else ""

    def _stays(self, name: str, rest: str, only_yes: bool) -> bool:
        if name == "yes":
            return self._asked == YES_NO or self._asked == UNSURE and self._before is None or _SAYS_AI.search(rest) is not None
        sound = _opener(_nfc(self._sound()))
        return (only_yes or name != self._before) and not (sound is not None and sound[0] == name)

    def checked(self, text: str, *, only_yes: bool = False) -> str:
        """The first piece of a reply as it may be spoken. `only_yes`: the other acknowledgements are left alone (an outgoing goal call may say "Okay." and its question again)."""
        out = _nfc(text)
        changed = False
        for _ in range(3):   # "అవునండీ, సరేనండీ, ..."
            found = _opener(out)
            if found is None:
                break
            name, end = found
            rest = out[end:].lstrip()
            if self._stays(name, rest, only_yes) or not re.search(r"[^\W_]", rest) or _HANGS.match(rest) or _ONLY_POLITE.match(rest) or name != "yes" and _CLOSES.search(rest):
                break
            out, changed = _capital(rest), True
            self.taken_out += 1
        return out if changed else text
