"""Which language a phone call speaks (owner, 6 Nov 2026, after a Telugu call switched to English because the caller said "hello"):

  1. A call starts in the line's default language and STAYS in it.
  2. Greetings and fillers say nothing about the language: hello, hi, ok, okay, yes, no, haan, hmm, sorry, thank you, thanks (and "can you hear me", the phone's own hello).
  3. Code-mixed speech counts as its MAIN language: any Indian script in the turn wins over English words ("Price ఎంత?" is Telugu); romanised Telugu or Hindi counts as that language.
  4. The call switches only when the caller (a) asks for a language ("English lo matladandi", "please speak English", "हिंदी में बात करो"), or (b) says a full sentence (3 or more words
     after the fillers) in another language TWICE IN A ROW (owner's later rule, 6 Nov 2026).
  5. The assistant never says it cannot speak a supported language (the prompt says so; this rule makes the switch happen).

Pure: text in, a decision out. The turn's words are never logged; the decision is (codes and a reason word)."""

# ruff: noqa: E501

from __future__ import annotations

import re
from dataclasses import dataclass

from app.assistant.language import ROMAN_WORDS, _counts

SUPPORTED = ("te", "kn", "ta", "ml", "hi", "en", "mr")

FILLERS = frozenset({"hello", "hallo", "helo", "hello?", "hi", "hey", "ok", "okay", "okey", "yes", "yeah", "yep", "no", "haan", "ha", "han", "hmm", "hm", "hmmm", "umm", "um", "sorry", "thanks",
                     "హలో", "హాయ్", "ఓకే", "సారీ", "థాంక్స్", "హా", "ఆ", "हेलो", "हैलो", "हाँ", "हां", "ओके", "सॉरी", "थैंक्स", "ಹಲೋ", "ಓಕೆ", "ஹலோ", "ஓகே", "ഹലോ", "ഓക്കെ"})
FILLER_PHRASES = ("thank you", "can you hear me", "are you there", "hello hello")

# a language named, in its own script, in Latin letters, or in the line's language
NAMES: dict[str, tuple[str, ...]] = {
    "te": ("telugu", "తెలుగు", "तेलुगु", "तेलुगू", "ತೆಲುಗ", "தெலுங்கு", "തെലുങ്ക്"),   # (24 Dec 2026: "ತೆಲುಗಲ್ಲಿ" has no "ತೆಲುಗು" in it; "तेलुगू" with the long u)
    "en": ("english", "inglish", "ఇంగ్లీష్", "ఇంగ్లిష్", "అంగ్రేజీ", "अंग्रेजी", "अंग्रेज़ी", "इंग्लिश", "ಇಂಗ್ಲಿಷ್", "ಇಂಗ್ಲೀಷ್", "ಇಂಗ್ಲಿಶ್", "ஆங்கிலம்", "ഇംഗ്ലീഷ്"),
    "hi": ("hindi", "హిందీ", "हिंदी", "हिन्दी", "ಹಿಂದಿ", "இந்தி", "ഹിന്ദി"),
    "kn": ("kannada", "కన్నడ", "कन्नड़", "कन्नड", "ಕನ್ನಡ", "கன்னடம்", "കന്നഡ"),
    "ta": ("tamil", "తమిళం", "తమిళ్", "तमिल", "ತಮಿಳು", "தமிழ்", "തമിഴ്"),
    "ml": ("malayalam", "మలయాళం", "मलयालम", "ಮಲಯಾಳಂ", "மலையாளம்", "മലയാളം"),
    "mr": ("marathi", "మరాఠీ", "मराठी", "ಮರಾಠಿ", "மராத்தி", "മറാഠി"),
}
# words that make a named language a REQUEST ("speak", "talk", "in", "lo", "matladandi", "बात करो", "ಮಾತನಾಡಿ", "பேசுங்க", "സംസാരിക്കൂ")
ASK = re.compile(r"speak|talk|\bin\b|\blo\b|matlad|maatlad|మాట్లాడ|లో\b|baat|bolo|boliye|बात|बोल|में|maatan|ಮಾತನಾಡ|ಮಾತಾಡ|ನಲ್ಲಿ|pesu|பேசு|ல\b|samsar|സംസാര|ൽ\b|please|plz|can you", re.IGNORECASE)
# (24 Dec 2026, a synthetic call: "Telugu ಅಲ್ಲಿ ಮಾತಾಡಿ" was not taken as a request) the "in" written as a word of its own after the language's name. With "tell" and nothing else asked it is a request
# ("Hindi ಅಲ್ಲಿ ಹೇಳಿ", "తెలుగు లో చెప్పండి"); "హిందీ లో పుస్తకాలు ఉన్నాయా" (are there books in Hindi) is not
_IN_WORD = frozenset({"ಅಲ್ಲಿ", "ಲ್ಲಿ", "ದಲ್ಲಿ", "ನಲ್ಲಿ", "లో", "లోనే", "में", "मे", "lo", "in", "mein"})
_TELL = re.compile(r"చెప్ప|చెప్తా|చెబుతా|ಹೇಳ|बताइ|बताओ|बताए|कहिए|\btell\b", re.IGNORECASE)
# "I do not know Telugu", "no Hindi": the language is named, and not asked for ("తెలుగు రాదా?", "can't you speak Telugu?" ask for it)
_CANNOT = re.compile(r"రాదు|రావట్లేదు|రావడం లేదు|వద్దు|ಬರಲ್ಲ|ಬರೋದಿಲ್ಲ|ಬರೋಲ್ಲ|ಬರುವುದಿಲ್ಲ|ಗೊತ್ತಿಲ್ಲ|ಬೇಡ|नहीं आत|नही आत|मत\b|\bi (?:can'?t|cannot|don'?t|do not)\b|^\W*(?:please )?(?:don'?t|do not)\b", re.IGNORECASE)
PREVIOUS = re.compile(r"ಹಿಂದಿನ(?!ಲ್ಲಿ)")   # "the previous (bill)": Kannada writes it with the letters of "Hindi"
# words of address ("Telugu, ma'am", "తెలుగు మేడం", "हिंदी जी"): they do not make a named language less of a request, so they are not counted (21 Dec 2026: "Telugu Ma'am" was answered in English)
_ADDRESS = re.compile(r"(?<!\w)(?:ma['’]?a?m|madam|medam|sir|saar|garu|andi|ji|మేడం|మేడమ్|మేడమ|మాడమ్|సార్|సర్|గారు|గారూ|అండి|అండీ|मैडम|मॅडम|सर|जी|ಮೇಡಂ|ಮೇಡಮ್|ಸರ್|ಸಾರ್|ರೀ|மேடம்|சார்|மாடம்|മാഡം|മേഡം|സാർ|സർ)(?!\w)", re.IGNORECASE)
_WORD = re.compile(r"[^\W\d_]+(?:[ऀ-෿‌‍]*)", re.UNICODE)


@dataclass(frozen=True)
class Decision:
    switch_to: str | None   # the language to switch to now, or None (stay)
    why: str                # request | two_sentences | "" (stayed)
    heard: str | None       # the turn's main language after fillers (None: only fillers, or nothing)
    streak: tuple[str | None, int]   # (another language heard, how many turns in a row) to carry to the next turn


def without_address(text: str) -> str:
    """The words without "ma'am", "సార్", "ji" ..."""
    return _ADDRESS.sub(" ", text.casefold())


def content_words(text: str) -> list[str]:
    low = " ".join(text.casefold().split())
    for phrase in FILLER_PHRASES:
        low = low.replace(phrase, " ")
    return [w for w in _WORD.findall(low) if w not in FILLERS]


def requested(text: str) -> str | None:
    """A language the caller asked for ("please speak English", "Telugu lo matladandi", "हिंदी में बात करो"), else None."""
    low = PREVIOUS.sub(" ", text.casefold())
    named = [lang for lang, names in NAMES.items() if any(n in low for n in names)]
    if len(named) != 1 or _CANNOT.search(low):
        return None   # none, or two named ("not English, Telugu") is not a clear request: the sentence rule decides
    words = content_words(without_address(low))
    if ASK.search(low) or len(words) <= 2:
        return named[0]
    rest = [w for w in words if not any(n in w for n in NAMES[named[0]])]
    if any(w in _IN_WORD for w in rest) and all(w in _IN_WORD or _TELL.search(w) for w in rest):
        return named[0]
    return None


def names(text: str, language: str) -> bool:
    """Is this language named in the text?"""
    low = PREVIOUS.sub(" ", text.casefold())
    return any(n in low for n in NAMES[language])


def names_one(text: str) -> bool:
    return any(names(text, language) for language in NAMES)


# OUR sentence that says which language we speak from now on ("ఇప్పుడు తెలుగులో మాట్లాడతాను", "ಕನ್ನಡದಲ್ಲೇ ಮಾತಾಡ್ತೀನಿ", "अब हिंदी में बात करूँगी", "I will speak in English"): the name, "in", and "I / we will speak" close behind it.
# "The owner speaks Telugu", "I can speak Telugu" and a question ("shall we speak Telugu?") announce nothing
_IN_SHAPE = r"\S{0,8}?\s*(?:లో(?:నే)?|ಲ್ಲಿ|ಲ್ಲೇ|ಲ್ಲಿಯೇ|ಅಲ್ಲಿ|में|मे|lo|mein)(?:\s+(?:ही|మాత్రమే|ಮಾತ್ರ))?"
_WE_SPEAK = (r"(?:మాట్లాడతా(?:ను|ము|ం)?|మాట్లాడుతా(?:ను|ము|ం)?|మాట్లాడదాం|(?:జవాబు|సమాధానం) (?:ఇస్తా|చెప్తా|చెబుతా)(?:ను|ము|ం)?|చెప్తా(?:ను|ము|ం)?|చెబుతా(?:ను|ము|ం)?"
             r"|ಮಾತಾಡ್ತ(?:ೀನಿ|ೇನೆ|ೀವಿ|ೇವೆ)|ಮಾತನಾಡ್ತ(?:ೀನಿ|ೇನೆ|ೀವಿ|ೇವೆ)|ಮಾತನಾಡುತ್ತ(?:ೇನೆ|ೇವೆ)|ಮಾತಾಡುತ್ತ(?:ೇನೆ|ೇವೆ)|ಮಾತಾಡೋಣ|ಮಾತನಾಡೋಣ|ಉತ್ತರ ಕೊಡ್ತ(?:ೀನಿ|ೇನೆ|ೀವಿ)|ಹೇಳ್ತ(?:ೀನಿ|ೇನೆ|ೀವಿ)|ಹೇಳುತ್ತ(?:ೇನೆ|ೇವೆ)"
             r"|(?:बात कर|बोल|जवाब द|बता)(?:ूँगी|ूंगी|ूँगा|ूंगा|ऊँगी|ऊंगी|ऊँगा|ऊंगा|ेंगे|एँगे|एंगे|ती हूँ|ती हूं|ता हूँ|ता हूं|ते हैं))(?:న?ండీ|న?ండి)?(?![\w\u0900-\u0963\u0966-\u0d7f])")
_NOW_SPEAKING = {language: re.compile(r"(?:" + "|".join(sorted((re.escape(n) for n in named), key=len, reverse=True)) + r")" + _IN_SHAPE + r"\s*(?:\S+\s+)?" + _WE_SPEAK
                                      + r"|\b(?:i['’]?ll|i will|i['’]?m going to|we['’]?ll|we will|let me|let['’]?s)\s+(?:now\s+|continue\s+|just\s+)?(?:speak|talk|answer|reply|continue|switch|respond)\w*\s+(?:to you\s+|with you\s+|over\s+)?(?:in\s+|to\s+)?(?:"
                                      + "|".join(n for n in named if n.isascii()) + r")\b", re.IGNORECASE)
                 for language, named in NAMES.items()}


def announced(sentence: str) -> str | None:
    """The language OUR sentence says we speak from now on, else None."""
    if "?" in sentence:
        return None
    low = PREVIOUS.sub(" ", sentence.casefold())
    return next((language for language, said in _NOW_SPEAKING.items() if said.search(low)), None)


def main_language(words: list[str]) -> str | None:
    """The turn's main language: an Indian script wins (code-mixed counts as it); else romanised words of one language; else English. None when nothing is left."""
    if not words:
        return None
    text = " ".join(words)
    per, _letters = _counts(text)
    indian = {lang: n for lang, n in per.items() if lang != "en" and n > 0}
    if indian:
        return max(indian, key=lambda k: indian[k])   # (Devanagari counts as Hindi; Marathi is reached by asking for it)
    latin = [w for w in words if w.isascii()]
    hits = {lang: sum(1 for w in latin if w in lexicon) for lang, lexicon in ROMAN_WORDS.items()}
    lang, n = max(hits.items(), key=lambda kv: kv[1])
    if n >= 1 and n / max(1, len(latin)) >= 0.25:
        return lang
    return "en"


def decide(current: str, text: str, streak: tuple[str | None, int] = (None, 0)) -> Decision:
    asked = requested(text)
    if asked is not None and asked in SUPPORTED:
        return Decision(asked if asked != current else None, "request" if asked != current else "", asked, (None, 0))
    words = content_words(text)
    heard = main_language(words)
    if heard is None:
        return Decision(None, "", None, streak)   # only greetings or fillers: says nothing, changes nothing
    if heard == current or heard not in SUPPORTED:
        return Decision(None, "", heard, (None, 0))   # the call's own language (code-mixed included): stay, and a run of another language ends
    if len(words) < 3:
        return Decision(None, "", heard, streak)   # a few words in another language are not a switch, and do not count towards one
    run = streak[1] + 1 if streak[0] == heard else 1
    if run >= 2:
        return Decision(heard, "two_sentences", heard, (None, 0))
    return Decision(None, "", heard, (heard, run))
