"""What holds on a call of EVERY business, whatever it offers (the owner's rule book, 25 Dec 2026: "we don't work sentence by sentence, we work by rules for all types of businesses"). One short block, so that the prompt stays small.
What a call leaves for a person to do is read after it, for every wording and business (outcome.py: `next_step`); this block only says how the assistant behaves. The te, hi and kn sentences are DRAFTS for a native reader."""

# ruff: noqa: E501
from __future__ import annotations

import re
import unicodedata
from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))

# somebody is in danger. "1 1 2": the voice reads the digits one by one
DANGER_CALL = {
    "en": "Please call 1 1 2 now, or go to the nearest hospital.",
    "te": "వెంటనే 1 1 2 కి call చేయండి, లేదా దగ్గర్లో ఉన్న hospital కి వెళ్ళండి.",
    "hi": "अभी 1 1 2 पर कॉल कीजिए, या सबसे पास के अस्पताल जाइए।",
    "kn": "ಈಗಲೇ 1 1 2 ಗೆ ಕಾಲ್ ಮಾಡಿ, ಅಥವಾ ಹತ್ತಿರದ ಆಸ್ಪತ್ರೆಗೆ ಹೋಗಿ.",
}
DANGER_BACK = {
    "en": "The team will call you back.",
    "te": "మా టీమ్ మీకు కాల్ చేస్తారు.",
    "hi": "हमारी टीम से आपको कॉल आएगा।",
    "kn": "ನಮ್ಮ ಟೀಮ್ ನಿಮಗೆ ಕಾಲ್ ಮಾಡ್ತಾರೆ.",
}
DANGER_SAID = {language: f"{line} {DANGER_BACK[language]}" for language, line in DANGER_CALL.items()}
RULES = (
    "FOR EVERY CALL. Say yes only to what the facts name. Anything else is neither yes nor no: the team will tell them; \"not available\", \"closed\" or \"full\" only if a fact says so. An offer that ended is over. "
    "The free visit times are only for coming here. For a table, room, home service, event or a named person's time, take day, time, name and how many people or where, as a wish, never as free. "
    "Before noting, say day, time and name back once. If they want a certain person, complain, had harm from our work or goods, or it is urgent, say the team will call back. Not understood twice: offer a call back. "
    "No medical or legal advice, medicine or first aid. The owner's rules win, except over danger, privacy, OTP, card or ID. A life in danger: say only \"{danger}\""
)
# an outgoing goal call promises nothing: only the emergency number
GOAL_DANGER = "16. DANGER. No medical or legal advice, no medicine or first aid. If a life is in danger, say only: call 1 1 2 now or go to the nearest hospital."


def rules(language: str) -> str:
    return RULES.replace("{danger}", DANGER_SAID.get(language, DANGER_SAID["en"]))


def today_line(now: datetime | None = None) -> str:
    """For a business without saved hours (their fact says the day and the time): without it the assistant did not know which day it is, nor that an offer is over."""
    local = (now or datetime.now(IST)).astimezone(IST)
    return f"Today is {local.strftime('%A')} {local.day} {local.strftime('%B %Y')} (India)."


# our own words "call 112" (or 108, the ambulance): the assistant itself understood that somebody is in danger, in whatever words the caller said it. The number must be the thing that is CALLED: right beside the call word,
# alone (no digits before or behind it), and no order, token, room, amount or count (26 Dec 2026: "we have 108 designs, the team will call you" cut the reply off and made an urgent task)
_ONE_ONE_TWO = (
    r"1[\s-]?1[\s-]?2|1[\s-]?0[\s-]?8|one[\s-]+one[\s-]+two|one[\s-]+(?:zero|oh?|nought)[\s-]+eight|one[\s-]+twelve|(?:one|a)\s+hundred\s+(?:and\s+)?(?:twelve|eight)"
    r"|एक\s*सौ\s*(?:बारह|आठ)|एक\s+एक\s+दो|एक\s+(?:शून्य|ज़ीरो|जीरो)\s+आठ|वन\s+वन\s+टू|वन\s+(?:ज़ीरो|जीरो)\s+एट"
    r"|నూట\s*(?:పన్నెండు|ఎనిమిది)|ఒకటి\s+ఒకటి\s+రెండు|ఒకటి\s+(?:సున్నా|జీరో)\s+ఎనిమిది|వన్\s+వన్\s+టూ|వన్\s+జీరో\s+ఎయిట్"
    r"|ನೂರಾ?\s*(?:ಹನ್ನೆರಡು|ಹನ್ನೆರಡ|ಎಂಟು|ಎಂಟ)|ಒಂದು\s+ಒಂದು\s+ಎರಡು|ಒಂದು\s+(?:ಸೊನ್ನೆ|ಜೀರೋ)\s+ಎಂಟು|ಒನ್\s+ಒನ್\s+ಟೂ|ಒನ್\s+(?:ಜೀರೋ|ಝೀರೋ)\s+ಎಯ್ಟ್")
_NUMBER = re.compile(rf"(?<![\w,.])(?:{_ONE_ONE_TWO})(?:\s*(?:/|,|\bor\b|\band\b|या|లేదా|ಅಥವಾ)\s*(?:{_ONE_ONE_TWO})(?!\d))?(?!\d|[\s,.-]*\d)", re.IGNORECASE)
_CALL = r"(?:call|dial|phone|ring|కాల్|ఫోన్|డయల్|कॉल|काल|फोन|फ़ोन|डायल|ಕಾಲ್|ಕರೆ|ಫೋನ್|ಡಯಲ್|संपर्क|సంప్రదింపు|ಸಂಪರ್ಕ)"
# what may stand between the number and the call word: "108 ambulance को", "112 నంబర్‌కి"
_ITS_NAME = r"(?:number|నంబర్|నెంబర్|नंबर|नम्बर|ನಂಬರ್|ambulance|అంబులెన్స్|అంబులెన్సు|एम्बुलेंस|एंबुलेंस|ऐम्बुलेंस|ಆಂಬ್ಯುಲೆನ್ಸ್|ಆಂಬುಲೆನ್ಸ್|emergency|ఎమర్జెన్సీ|इमरजेंसी|आपातकालीन|ಎಮರ್ಜೆನ್ಸಿ|ತುರ್ತು)"
_TO = r"(?:కి|కు|ని|కే|లో|पर|को|ಗೆ|ಕ್ಕೆ|ಗೇ)"
_PLEASE = r"(?:చేయండి|చెయ్యండి|చేయాలి|చెయ్యాలి|చేసి|కొట్టండి|करें|करे|करो|कीजिए|कीजिये|करिए|करिये|करना|करके|कर\W|लगाइए|लगाएँ|लगाएं|लगाओ|मिलाइए|मिलाएँ|मिलाएं|ಮಾಡಿ|ಮಾಡಬೇಕು|ಮಾಡು\W|ಹಚ್ಚಿ)"
_BEFORE_EN = re.compile(r"\b(?:call|calling|dial|dialling|dialing|phone|ring|contact)(?:[\s:,-]+(?:up|for|now|immediately|right|away|straight|at|once|first|the|an|your|ambulance|ambulances|emergency|medical|services?|police|helpline|number|on|to))*[\s:,-]*$", re.IGNORECASE)
_AFTER_EN = re.compile(r"^\s*(?:$|[^\w\s%₹]|(?:now|right|immediately|straight|at|or|and|first|as|if|please|without|before|to|quickly|urgently|so|because|while|directly|from|this|then|also|yourself|today|again|sir|madam|emergency|ambulance)\b|for\s+(?:(?:an?|the|any)\s+)?(?:immediate|urgent|emergency|medical|ambulance|help|police|assistance)\b)", re.IGNORECASE)
_AFTER_IN = re.compile(rf"^[\s\u200c]*{_TO}?\s*(?:{_ITS_NAME}[\s\u200c]*{_TO}?\s*){{0,3}}(?:(?:వెంటనే|ఇప్పుడే|తక్షణమే|తక్షణం|ముందు|తప్పకుండా|ఒకసారి|तुरंत|तुरन्त|फौरन|फ़ौरन|अभी|जल्दी|पहले|ज़रूर|ಈಗಲೇ|ತಕ್ಷಣವೇ|ತಕ್ಷಣ|ಕೂಡಲೇ|ಬೇಗ|ಮೊದಲು|now|immediately|please|प्लीज़|ప్లీజ్|ಪ್ಲೀಸ್)\s*,?\s*){{0,3}}(?:{_CALL}\s*{_PLEASE}|సంప్రదించండి|ಸಂಪರ್ಕಿಸಿ)", re.IGNORECASE)
_BEFORE_IN = re.compile(rf"{_CALL}\s*{_PLEASE}\s*[:,-]?\s*$", re.IGNORECASE)
# "112 is the emergency number, call it now" and "the emergency number is 112, please call"
_IS_THE_NUMBER = re.compile(r"^\s*is\s+(?:(?:the|an|our|your|india's)\s+)?(?:national\s+)?(?:emergency|ambulance)\b.*\b(?:call|dial|phone|ring)\b", re.IGNORECASE)
_THE_NUMBER_IS = re.compile(r"\b(?:emergency|ambulance)\s+(?:number|helpline)\s+is\s*$", re.IGNORECASE)
_THEN_IN = re.compile(r"^\s*(?:కి|కు|पर|को|ಗೆ|ಕ್ಕೆ|\W*$)")
_A_NAME = re.compile(
    r"(?:\b(?:room|flat|plot|shop|door|house|order|token|bus|extension|ext|bill|invoice|ticket|seat|table|rs|size|code|counter)|₹|రూమ్|గది|ఆర్డర్|టోకెన్|బస్|ఎక్స్\u200c?టెన్షన్|రూ|టేబుల్|रूम|कमरा|कमरे|ऑर्डर|टोकन|बस|एक्सटेंशन|टेबल|रु"
    r"|ರೂಮ್|ಕೊಠಡಿ|ಆರ್ಡರ್|ಟೋಕನ್|ಬಸ್|ಎಕ್ಸ್\u200c?ಟೆನ್ಷನ್|ಟೇಬಲ್|ರೂ)\W*(?:number|no|నంబర్|నెంబర్|नंबर|नम्बर|ನಂಬರ್)?\W*$", re.IGNORECASE)
_END = re.compile(r"[.!?।\n]")


def _digits(text: str) -> str:
    """Every script's digits as 0-9, one for one (the places in the text stay the same)."""
    return "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in text)


def _the_number(sentence: str) -> int | None:
    """Where the emergency number ends in a sentence that tells the caller to call it; None in every other sentence."""
    text = _digits(sentence)
    for found in _NUMBER.finditer(text):
        before, after = text[: found.start()], text[found.end() :]
        if re.search(r"\d[\s,.-]*$", before) or _A_NAME.search(before):   # the end of a longer number, or the name of a thing
            continue
        if (_BEFORE_EN.search(before) and _AFTER_EN.search(after)) or _AFTER_IN.search(after) or (_BEFORE_IN.search(before) and _THEN_IN.search(after)) or _IS_THE_NUMBER.search(after) or (_THE_NUMBER_IS.search(before) and re.search(r"\b(?:call|dial)\b", after, re.IGNORECASE)):
            return found.end()
    return None


def says_emergency(sentence: str) -> bool:
    """Does this sentence of the assistant tell the caller to call the emergency number?"""
    return _the_number(sentence) is not None


_NEXT_PART = re.compile(r"[,;]\s*|\s+(?:and|then)\s+|\s+(?:और|फिर|మరియు|ಮತ್ತು)\s+", re.IGNORECASE)
_HOSPITAL = re.compile(r"hospital|ambulance|doctor|emergency|ఆసుపత్రి|ఆస్పత్రి|హాస్పిటల్|డాక్టర్|అంబులెన్స్|अस्पताल|हॉस्पिटल|डॉक्टर|एम्बुलेंस|ಆಸ್ಪತ್ರೆ|ಹಾಸ್ಪಿಟಲ್|ಡಾಕ್ಟರ್|ಆಂಬ್ಯುಲೆನ್ಸ್", re.IGNORECASE)
_STILL_THE_CALL = re.compile(rf"^\W*(?:or\s+)?(?:now|immediately|{_CALL})", re.IGNORECASE)


def _without_advice(sentence: str) -> str:
    """The emergency sentence up to the first part behind the number that is not about a hospital, a doctor or the ambulance ("call 112, and give an aspirin")."""
    parts = list(_NEXT_PART.finditer(sentence, _the_number(sentence) or 0))
    for i, part in enumerate(parts):
        said = sentence[part.end() : parts[i + 1].start() if i + 1 < len(parts) else len(sentence)]
        if re.search(r"\w", said) and not _HOSPITAL.search(said) and not _STILL_THE_CALL.search(said):
            return sentence[: part.start()].rstrip(" ,;") + "."
    return sentence


async def only_the_emergency(pieces: AsyncIterator[str], back: str) -> AsyncIterator[str]:
    """After the sentence that sends the caller to the emergency number nothing else of the model is spoken (25 Dec 2026: it went on to recommend a tablet and first aid), only `back`: that somebody calls back ("" = nothing).
    A sentence in which such a number stands is held until it is whole; every other reply streams as it comes."""
    sentence, given = "", 0   # `given`: how much of this sentence was already passed on
    async for piece in pieces:
        start = 0
        for end in _END.finditer(piece):
            sentence += piece[start : end.end()]
            if says_emergency(sentence):
                yield _without_advice(sentence)[given:]
                if back:
                    yield f" {back}"
                return
            yield sentence[given:]
            sentence, given, start = "", 0, end.end()
        sentence += piece[start:]
        if len(sentence) > given and not _NUMBER.search(_digits(sentence)):
            yield sentence[given:]
            given = len(sentence)
    if says_emergency(sentence):
        kept = _without_advice(sentence)
        yield kept[given:]
        if back:
            yield f" {back}" if kept.endswith(".") else f". {back}"
    elif len(sentence) > given:
        yield sentence[given:]
