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


_ALL_NAMES = {language: "(?:" + "|".join(re.escape(n) + (r"(?!ನ(?!ಲ್ಲಿ))" if n == "ಹಿಂದಿ" else "") for n in sorted(named, key=len, reverse=True)) + ")" for language, named in NAMES.items()}
# a language refused: only "not / no / do not speak, know, understand" directly at its name ("I don't understand, please speak Telugu" refuses nothing; "can't you speak Telugu?", "తెలుగు రాదా?" ask for it)
_REFUSED = {language: re.compile(
    r"(?<!you )\b(?:can'?t|cannot|can not|don'?t|do not|not|never)\s+(?:(?!you\b)\w+\s+)?(?:speak|talk|know|understand|want)\s+(?:in\s+|any\s+|much\s+)?" + name + r"|\b(?:not|no)\s+(?:in\s+)?" + name + "|"
    + name + r"[^\s,.;:!?]{0,8}\s+(?:(?:నాకు|మాకు|సరిగా|అసలు|అంతగా|మాట్లాడడం|మాట్లాడటం|మాట్లాడ్డం|మాట్లాడేది|అర్థం)\s+){0,2}(?:రాదు|రావట్లేదు|రావడం లేదు|కాదు|కావట్లేదు|కావడం లేదు|వద్దు|vaddu|మాట్లాడొద్దు|మాట్లాడవద్దు|తెలియదు|తెలీదు)(?![\w\u0c00-\u0c7f])|"
    + name + r"[^\s,.;:!?]{0,8}\s+(?:(?:ನನಗೆ|ನಂಗೆ|ನಮಗೆ|ಸರಿಯಾಗಿ|ಅಷ್ಟು|ಮಾತಾಡೋಕೆ|ಮಾತನಾಡೋಕೆ|ಮಾತಾಡಲು|ಮಾತನಾಡಲು|ಅರ್ಥ)\s+){0,2}(?:ಬರಲ್ಲ|ಬರೋದಿಲ್ಲ|ಬರೋಲ್ಲ|ಬರುವುದಿಲ್ಲ|ಗೊತ್ತಿಲ್ಲ|ಆಗಲ್ಲ|ಆಗ್ತಿಲ್ಲ|ಆಗ್ತಾ ಇಲ್ಲ|ಬೇಡ)(?![\w\u0c80-\u0cff])|"
    + name + r"[^\s,.;:!?]{0,4}\s+(?:(?:मुझे|हमें|में|बोलना|बोलनी|समझ|बात|ठीक|से|अच्छे|अच्छी)\s+){0,3}(?:नहीं|नही|मत|nahi|nahin)(?![\w\u0900-\u097f])", re.IGNORECASE) for language, name in _ALL_NAMES.items()}
# an item named after a language ("కన్నడ చీరలు", "Hindi books") is no wish to speak it
_ITEM = re.compile(r"^(?:చీర|సీరె|సారీ|శారీ|పుస్తక|బుక్|క్లాస్|ట్యూషన్|పాట|సినిమా|పేపర్|టీచర్|మీడియం|ಸೀರೆ|ಸಾರಿ|ಸ್ಯಾರಿ|ಪುಸ್ತಕ|ಬುಕ್|ಕ್ಲಾಸ್|ಟ್ಯೂಷನ್|ಹಾಡು|ಸಿನಿಮಾ|ಟೀಚರ್|साड़|साडी|सारी|किताब|बुक|क्लास|ट्यूशन|गान|फिल्म|टीचर|sarees?$|saris?$|books?$|class|tuition|songs?$|movies?$|films?$|teachers?$|medium$|papers?$)", re.IGNORECASE)


# "speak" said to us, directly at a language's name: of two languages named, that one is asked for ("why are you speaking Hindi, speak Telugu")
_DIRECT = {language: re.compile(
    name + r"[^\s,.;:!?]{0,8}\s+(?:(?:లో|లోనే|మాత్రమే|ಅಲ್ಲಿ|ಮಾತ್ರ|में|मे|ही|lo|mein)\s+)?(?:మాట్లాడండి|మాట్లాడు|మాట్లాడమ్మా|చెప్పండి|చెప్పు|ಮಾತಾಡಿ|ಮಾತನಾಡಿ|ಹೇಳಿ|बोलिए|बोलिये|बोलो|बोलें|बताइए|बताओ|बात (?:करो|करिए|करें|कीजिए)|matladandi|maatladandi|matadi|maatadi|boliye|bolo)"
    r"(?![\w\u0900-\u0963\u0966-\u0d7f])|\b(?:speak|talk|switch)\s+(?:to\s+(?:me\s+)?|with me\s+)?(?:in\s+)?" + name, re.IGNORECASE) for language, name in _ALL_NAMES.items()}


def told_to_speak(low: str, named: list[str]) -> str | None:
    """Of several languages named, the one that stands directly at "speak". None: at none, at two, or two languages side by side ("speak Hindi or Telugu")."""
    found = []
    for language in named:
        for m in _DIRECT[language].finditer(low):
            verb_first = m.group().startswith(("speak", "talk", "switch"))
            if (re.match(r"[^\s,]{0,4}\s*(?:,|and\b|or\b)?\s*" + _ANY_NAME, low[m.end():]) if verb_first else _LISTED.search(low[: m.start()])) is None:
                found.append(language)
    return found[0] if len(set(found)) == 1 else None


def only_an_item(low: str, language: str) -> bool:
    """The name is followed by an item ("కన్నడ చీరలు", "Kannada silk sarees") and nothing says speak, tell or "in": the sentence asks for goods."""
    after = re.search(_ALL_NAMES[language] + r"[^\s,.;:!?]*\s+((?:[^\s,.;:!?]+\s*){1,2})", low, re.IGNORECASE)
    if after is None or not any(_ITEM.search(w) for w in after.group(1).split()):
        return False
    return not (SPEAK.search(low) or _TELL.search(low) or re.search(_ALL_NAMES[language] + _IN_SHAPE + r"(?!\S)", low, re.IGNORECASE) or re.search(r"\bin\s+" + _ALL_NAMES[language], low, re.IGNORECASE))


SPEAK = re.compile(r"\bspeak|\btalk|matlad|maatlad|మాట్లాడ|\bbaat\b|\bbolo\b|\bboliye|बात|बोल|maatan|mathad|ಮಾತನಾಡ|ಮಾತಾಡ", re.IGNORECASE)


def refused(text: str) -> frozenset[str]:
    """The languages somebody says they do not speak, do not understand or do not want."""
    low = text.casefold()
    return frozenset(language for language, said in _REFUSED.items() if said.search(low))


def requested(text: str) -> str | None:
    """A language the caller asked for ("please speak English", "Telugu lo matladandi", "हिंदी में बात करो"), else None."""
    low = PREVIOUS.sub(" ", text.casefold())
    not_these = refused(low)
    named = [lang for lang, names in NAMES.items() if any(n in low for n in names) and lang not in not_these]
    if len(named) != 1:
        return told_to_speak(low, named)   # none, or two named is not a clear request (unless one of them stands at "speak"): the sentence rule decides
    if not_these:
        return None if only_an_item(low, named[0]) else named[0]   # "I do not know Hindi, tell me in Telugu", "not English, Telugu"
    words = content_words(without_address(low))
    rest = [w for w in words if not any(n in w for n in NAMES[named[0]])]
    item = any(_ITEM.search(w) for w in rest)
    if ASK.search(re.sub(r"\b(?:please|plz)\b", " ", low) if item else low) or (len(words) <= 2 and not item):
        return named[0]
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
_NOW_WORD = r"(?:(?:ఇప్పుడు|ఇకపై|ఇక|మీతో|నేను|మాత్రమే|ಈಗ|ಇನ್ನು|ನಿಮ್ಮ ಜೊತೆ|ನಾನು|अब|आपसे|मैं|ही)\s+)?"
_ANY_NAME = "(?:" + "|".join(_ALL_NAMES.values()) + ")"
# "we speak Telugu, Kannada ...": which languages we speak, not the one we go on in
_LISTED = re.compile(_ANY_NAME + r"[^\s,]{0,4}\s*(?:,|\band\b|\bor\b|&|మరియు|ఇంకా|లేదా|లేదంటే|ಮತ್ತು|ಅಥವಾ|और|या|\s)\s*(?:(?:and|మరియు|ಮತ್ತು|और)\s+)?$", re.IGNORECASE)
_NOW_SPEAKING = {language: re.compile(name + _IN_SHAPE + r"\s*" + _NOW_WORD + _WE_SPEAK
                                      + r"|\b(?:i['’]?ll|i will|i['’]?m going to|we['’]?ll|we will|let me|let['’]?s)\s+(?:now\s+|continue\s+|just\s+)?(?:speak|talk|answer|reply|continue|switch|respond)\w*\s+(?:to you\s+|with you\s+|over\s+)?(?:in\s+|to\s+)?"
                                      + name + r"\b(?!\s*(?:,|and|or|&)\s*" + _ANY_NAME + r")(?=\s*(?:$|[,.;!\u0964—–-]|now\b|from\b|only\b|with\b|for\b|and\b|so\b|then\b|please\b|instead\b))(?:\s+(?:now|from now on|only|instead)\b)?", re.IGNORECASE)
                 for language, name in _ALL_NAMES.items()}


def announcement(sentence: str) -> tuple[str, int, int] | None:
    """The language OUR sentence says we speak from now on, and where it says so; None when it says no such thing."""
    if "?" in sentence:
        return None
    for language, said in _NOW_SPEAKING.items():
        for found in said.finditer(sentence):
            if _LISTED.search(sentence[: found.start()]) is None:
                return language, found.start(), found.end()
    return None


def announced(sentence: str) -> str | None:
    found = announcement(sentence)
    return found[0] if found is not None else None


_CLAUSE = re.compile(r"[,;:—–]\s+|\s+(?:and|but|so|కానీ|అయితే|కాబట్టి|ಆದರೆ|लेकिन|और)\s+", re.IGNORECASE)
_LEFT_OVER = re.compile(r"^\s*(?:[,;:—–]\s*)?(?:(?:and|but|so|then|కానీ|కాబట్టి|ಆದರೆ|लेकिन|और)\s+)?", re.IGNORECASE)


_MONEY = re.compile(r"\d|రూపాయ|వంద|వేల|వెయ్యి|ರೂಪಾಯಿ|ನೂರು|ಸಾವಿರ|रुप|सौ|हज़ार|हजार|\brupees?\b|\brs\b", re.IGNORECASE)
_BEFORE_IT = re.compile(r"(?:\s+(?:ఇప్పుడు|ఇకపై|ఇక|మీతో|మీకు|నేను|ಈಗ|ಇನ್ನು|ನಾನು|ನಿಮಗೆ|अब|मैं|आपसे|आपको|now))+\s*$", re.IGNORECASE)


def without_announcement(sentence: str) -> str:
    """The sentence without the clause that announces a language: "తెలుగులో మాట్లాడతాను, ధర 900 అండీ." keeps its price; "" when nothing but polite words is left."""
    from app.telephony.closing import has_substance

    found = announcement(sentence)
    if found is None:
        return sentence
    _, start, end = found
    before = list(_CLAUSE.finditer(sentence, 0, start))
    head, tail = sentence[: before[-1].start()] if before else "", _LEFT_OVER.sub("", sentence[end:], count=1)
    middle = _BEFORE_IT.sub("", sentence[before[-1].end() if before else 0 : start]).strip()
    if _MONEY.search(middle):   # no comma between: "పట్టు చీర 900 రూపాయలు తెలుగులో చెప్తాను."
        head = (head.rstrip(" ,;:") + ", " if head.strip() else "") + middle
    if not has_substance(tail):
        return head.rstrip(" ,;:") + "." + (sentence[len(sentence.rstrip()):] or " ") if has_substance(head) else ""
    return (head.rstrip(" ,;:") + ", " if head.strip() else "") + tail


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


def other_indian_sentence(text: str, current: str) -> bool:
    """Three words or more, mainly in another Indian language than the call's, as the call's own recogniser wrote them (English says nothing: every caller mixes it in)."""
    words = content_words(text)
    heard = main_language(words)
    return len(words) >= 3 and heard not in (None, "en", current) and {heard, current} != {"hi", "mr"}   # (Marathi is written in the letters of Hindi)


# "which language do you speak?", "did you understand me?" in the languages of the phone (stems: in doubt it is about that)
_ABOUT_LANGUAGE = re.compile(r"\blanguage|\bunderst|\bbhasha|\bbhaasha|\bsamajh|\bsamjh|\bartha|భాష|అర్థ|అర్ధ|भाषा|समझ|समज|ಭಾಷೆ|ಭಾಷ|ಅರ್ಥ|ತಿಳಿ|மொழி|புரி|ഭാഷ|മനസ്സില|മനസില", re.IGNORECASE)


def about_language(text: str) -> bool:
    """Does the caller name a language, or ask about language or being understood?"""
    return names_one(text) or _ABOUT_LANGUAGE.search(text) is not None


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
