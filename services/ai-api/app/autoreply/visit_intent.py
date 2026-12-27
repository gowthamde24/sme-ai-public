"""What a customer's message says about their visit (27 Dec 2026). A wrong cancel is far worse than one question more, so "cancel" is an ALLOW-LIST: the whole message has to be a short, clear cancel ("cancel", "please cancel
my visit", "visit వద్దు", "कैंसल कर दीजिए") with nothing else in it but courtesy. Any other message with such a word cancels nothing: "unsure", and the customer hears which visit they have and the two words.
"move" (which only offers times) needs the word reschedule, or a change word with a word for the time or the visit, and no negation. Languages: English, Telugu, Hindi, Kannada, also in Latin letters."""

# ruff: noqa: E501

from __future__ import annotations

import re
import unicodedata
from itertools import product
from typing import Literal

Intent = Literal["cancel", "not_wanted", "move", "unsure"]   # not_wanted: "visit వద్దు": a cancel when they have a visit, an ordinary message when they have none


def _plain(text: str) -> str:
    """Small letters, one space between words; no emoji, no punctuation, no joiners, no nukta: one spelling of what looks the same."""
    text = unicodedata.normalize("NFD", text).casefold()
    text = re.sub("[\u200b-\u200d\u2060\ufeff\u093c'’`´]", "", text)
    return " ".join("".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in text).split())


def _any(words: str) -> str:
    """The words and phrases (separated by "|") as they stand after _plain, longest first."""
    return "(?:" + "|".join(sorted({re.escape(_plain(w)).replace(r"\ ", " ") for w in words.split("|") if w.strip()}, key=len, reverse=True)) + ")"


def _spellings(starts: str, middles: str, vowels: str, end: str) -> list[str]:
    return ["".join(p) + end for p in product(starts.split(), middles.split(), ["", *vowels.split()])]


_CANCEL_WORDS = ["cancel", "cancell", "cancal", "cancle", "cancil", "cansel", "రద్దు", "रद्द", "ರದ್ದು",
                 *_spellings("క్యా కా కే కె", "న్స ంస", "ి ె ే", "ల్"), *_spellings("कै के का", "न्स ंस", "ि े ै", "ल"), *_spellings("ಕ್ಯಾ ಕಾ ಕೇ ಕೆ", "ನ್ಸ ಂಸ", "ಿ ೆ ೇ", "ಲ್")]  # fmt: skip
_CANCEL = _any("|".join(_CANCEL_WORDS))
_HAS_CANCEL = re.compile("(?:(?<![a-z])|(?=[^a-z]))(?:" + "|".join(sorted({re.escape(re.sub("[\u0c4d\u0ccd]$", "", _plain(w))) for w in _CANCEL_WORDS}, key=len, reverse=True)) + ")")

_VISIT = _any("visit|appointment|booking|slot|విజిట్|విజిట్ని|విజిట్ను|అపాయింట్మెంట్|అపాయింట్మెంట్ని|అపాయింట్మెంట్ను|అపాయింట్మెంటు|బుకింగ్|స్లాట్|विज़िट|विजिट|अपॉइंटमेंट|अपॉइन्टमेंट|बुकिंग|स्लॉट"
              "|ವಿಸಿಟ್|ಭೇಟಿ|ಅಪಾಯಿಂಟ್ಮೆಂಟ್|ಬುಕಿಂಗ್|ಸ್ಲಾಟ್")
_OBJECT = _any("ని|ను|को|ಅನ್ನು|ko|ni")
_MY = _any("my|our|the|this|నా|నాకు|మా|मेरी|मेरा|हमारी|मुझे|ನನ್ನ|ನಮ್ಮ|ನನಗೆ|naa|naaku|meri|mera|mujhe|nanna|nange")
_DO = _any("చేయండి|చెయ్యండి|చేయి|చెయ్యి|చేయ్|చెయ్|చేసేయండి|చేసెయ్యండి|చేసేయ్|చేసెయ్|చేయాలి|చెయ్యాలి|cheyandi|cheyyandi|chey|cheyi|cheyyi|cheseyandi|chesey|chesei|cheyali|cheyyali"
           "|कर दीजिए|कर दीजिये|कर दो|कर दें|कर देना|करो|करें|कीजिए|कीजिये|करना है|करनी है|करना|kar dijiye|kar dijie|kar do|kardo|kar den|karo|karein|karen|karna hai|karna|kijiye"
           "|ಮಾಡಿ|ಮಾಡು|ಮಾಡಿಬಿಡಿ|ಮಾಡಬೇಕು|ಮಾಡ್ಬೇಕು|maadi|madi|maadu|madu|maadbeku|madbeku|maadabeku|madabeku")
_BEFORE = _any("please|pls|plz|kindly|hi|hello|hey|ok|okay|yes|sorry|sir|madam|mam|maam|andi|dayachesi|namaste|garu|ji|haan|anna|bhaiya|ప్లీజ్|దయచేసి|సారీ|సార్|మేడం|హలో|నమస్తే|అవును|సరే|అండి"
               "|प्लीज़|कृपया|जी|नमस्ते|हेलो|हैलो|सॉरी|सर|मैडम|हाँ|हां|ओके|ದಯವಿಟ್ಟು|ಪ್ಲೀಸ್|ಸಾರಿ|ಸರ್|ಮೇಡಂ|ನಮಸ್ಕಾರ|ಹಲೋ|ಹೌದು|ಸರಿ")
_AFTER = _any("please|pls|plz|thanks|thank you|sir|madam|mam|maam|andi|garu|ji|anna|bhaiya|అండి|ప్లీజ్|గారు|సార్|మేడం|ధన్యవాదాలు|థాంక్యూ|थैंक यू|जी|प्लीज़|सर|मैडम|धन्यवाद|शुक्रिया|ಪ್ಲೀಸ್|ಸರ್|ಮೇಡಂ|ಧನ್ಯವಾದ|ಧನ್ಯವಾದಗಳು|ರಿ")
# "na visit cancel cheyandi": "na" is "my" only in a Telugu sentence; in Hindi it is "do not" ("na visit cancel karo")
_NA_VISIT = f"na {_VISIT} (?:{_OBJECT} )?{_CANCEL} " + _any("cheyandi|cheyyandi|chey|cheyi|cheyyi|cheseyandi|chesey|chesei|cheyali|cheyyali|చేయండి|చెయ్యండి|చేసేయండి|చేసెయ్యండి")
_WISH = _any("i want to|i need to|i would like to|id like to|i have to|i wish to|want to|need to")
_NOT_WANTED = _any("వద్దు|వద్దండి|ఒద్దు|ఒద్దండి|vaddu|vaddandi|oddu|नहीं चाहिए|नही चाहिए|nahi chahiye|nahin chahiye|ಬೇಡ|ಬೇಡಿ|ಬೇಡ್ರಿ|beda")
_START, _END = f"^(?:{_BEFORE} )*", f"(?: {_AFTER})*$"

# the WHOLE message
_CLEAR_CANCEL = re.compile(f"{_START}(?:(?:{_WISH} )?(?:{_BEFORE} )*{_CANCEL}(?: {_MY})? {_VISIT}|(?:{_WISH} )(?:{_BEFORE} )*{_CANCEL}|{_NA_VISIT}|(?:(?:{_MY} )?{_VISIT} (?:{_OBJECT} )?)?{_CANCEL}(?: {_DO})?){_END}")
_NO_VISIT = re.compile(f"{_START}(?:{_MY} |na )?{_VISIT} {_NOT_WANTED}{_END}")
_RESCHEDULE_WORD = _any("reschedule|re schedule|రీషెడ్యూల్|रीशेड्यूल|ರೀಶೆಡ್ಯೂಲ್")
_BARE_RESCHEDULE = re.compile(f"{_START}(?:{_WISH} )?(?:{_BEFORE} )*(?:(?:{_MY} )?{_VISIT} )?{_RESCHEDULE_WORD}(?: (?:{_MY} )?{_VISIT})?(?: {_DO})?{_END}")

# anywhere in the message (it only offers times: nothing is changed until a number comes back)
_CHANGE = re.compile(r"(\breschedule\b|\bre-schedule\b|\bpostpone\b|\bchange (the |my )?(time|date|slot|visit|appointment)|మార్చ(?![ి్])|(?:టైమ్|టైం|సమయం)\S*\s+మార్చి\s.*పెట్ట|बदल|ಬದಲ"
                     r"|\b(?:time|date|day|slot|visit|appointment)\s+(?:change|marpu)\s*(?:చే|కావ|कर|ಮಾಡ|ಬೇಕ|chey|chei|kar|maad|mad)|(?:టైమ్|టైం|విజిట్)\s*(?:ని\s*)?(?:చేంజ్|ఛేంజ్)|(?:टाइम|विज़िट)\s*चेंज|(?:ಟೈಮ್|ವಿಸಿಟ್)\s*ಚೇಂಜ್|\btime\s+(?:ni\s+)?maa?r?ch(?:andi|ali|aali|u|agalara)\b)", re.IGNORECASE)
# (మార్చి is the month of March: only మార్చు, మార్చండి, మార్చాలి ... mean "change", and "టైమ్ మార్చి ... పెట్టండి": change the time and set ...)
_RESCHEDULE_ANYWHERE = re.compile(f"(?:^| ){_RESCHEDULE_WORD}(?: |$)")
_WHEN = re.compile("(?:^| )(?:time|timing|date|day|slot|visit|appointment|booking)(?: |$)|" + _any("టైమ్|టైం|సమయ|తేదీ|డేట్|విజిట్|అపాయింట్|బుకింగ్|टाइम|समय|तारीख|डेट|विज़िट|अपॉइंटमेंट|बुकिंग|ಟೈಮ್|ಸಮಯ|ದಿನಾಂಕ|ಡೇಟ್|ವಿಸಿಟ್|ಭೇಟಿ|ಅಪಾಯಿಂಟ್|ಬುಕಿಂಗ್"))
# "I can't come, change the time" is a wish: its "can't" is no negation of the change
_CANNOT_COME = re.compile("(?:^| )(?:i |we )?(?:cant|cannot|can not|unable to|wont be able to|will not be able to|not able to|could not|couldnt)(?= |$)|" + _any("नहीं आ सक|नही आ सक|नहीं आ पा|nahi aa sak|nahi aa pa"))
_NEGATION = re.compile(unicodedata.normalize("NFD", "(?:^| )(?:" + _any("dont|do not|does not|not|never|wont|no need|did you|have you|వద్దు|ఒద్దు|లేదు|కూడదు|vaddu|oddu|ledu|मत|नहीं|नही|ना|न|mat|nahi|nahin|na|ಬೇಡ|ಬೇಡಿ|beda|bedi")
                       + r")(?= |$)|(?:మార్చ|చేయ|చెయ్య|చెయ|పెట్ట)\S*(?:కండి|కు|ద్దు|ను|లేదు)(?= |$)|మార్చార|(?:^| )(?:ma+rch|chey)[a-z]*(?:kandi|oddu|vaddu|anu|aku)(?= |$)|\S(?:ಬೇಡ|ಬ್ಯಾಡ)|[a-z](?:beda|bedi|byada)(?= |$)"))

# "change the delivery date", "order date మార్చండి": another date than the visit's, unless the visit is named too
_ORDER = re.compile("(?<![a-z])(?:order|deliver|delivar|diliver|parcel|courier|shipment|shipping|dispatch)|" + _any("డెలివర|డెలివెర|ఆర్డర|పార్సిల|పార్సెల|కొరియర|डिलीवर|डिलिवर|डिलेवर|डेलिवर|ऑर्डर|आर्डर|ओर्डर|पार्सल|कूरियर|कोरियर|ಡೆಲಿವರ|ಡೆಲಿವೆರ|ಆರ್ಡರ|ಪಾರ್ಸೆಲ|ಪಾರ್ಸಲ|ಕೊರಿಯರ"))
_VISIT_NAMED = re.compile("(?<![a-z])(?:visit|appointment)|" + _any("విజిట|అపాయింట|विज़िट|अपॉइंट|अपॉइन्ट|ವಿಸಿಟ|ಭೇಟಿ|ಅಪಾಯಿಂಟ"))
_ORDER_DATE = re.compile(f"(?:{_ORDER.pattern})\\S* (?:\\S+ )?(?:time|timing|date|day|slot|" + _any("టైమ్|టైం|సమయ|తేదీ|డేట్|स्लॉट|टाइम|समय|तारीख|डेट|ಟೈಮ್|ಸಮಯ|ದಿನಾಂಕ|ಡೇಟ್") + f")|(?:time|date|day|slot) (?:of|for) (?:\\S+ )?(?:{_ORDER.pattern})")
_CANCEL_IT = re.compile(f"{_START}(?:{_WISH} )?(?:{_BEFORE} )*{_CANCEL} (?:it|this){_END}")
_THANKS = _any("thanks|thank you|thankyou|thank u|thanku|thnx|thanx|tnx|thx|dhanyavadalu|dhanyavaadalu|dhanyavad|dhanyavaad|dhanyavadagalu|shukriya|ధన్యవాదాలు|థాంక్యూ|థాంక్స్|థ్యాంక్స్|థ్యాంక్యూ|धन्यवाद|शुक्रिया|थैंक यू|थैंक्यू|थैंक्स"
               "|ಧನ್ಯವಾದ|ಧನ್ಯವಾದಗಳು|ಥ್ಯಾಂಕ್ಸ್|ಥ್ಯಾಂಕ್ಯೂ")
_COURTESY = _any("ok|okay|sir|madam|mam|maam|andi|garu|ji|anna|bhaiya|so much|very much|a lot|అండి|గారు|సార్|మేడం|సరే|जी|सर|मैडम|ओके|बहुत|ಸರ್|ಮೇಡಂ|ರಿ|ಸರಿ")
_ONLY_THANKS = re.compile(f"^(?:{_COURTESY} )*{_THANKS}(?: (?:{_THANKS}|{_COURTESY}))*$")


def cancels_it(text: str) -> bool:
    """"cancel it", "please cancel this": it may be an order; the database looks at what was said before (cancel_wish)."""
    return "?" not in text and "？" not in text and _CANCEL_IT.match(_plain(text)) is not None


def cancel_wish(text: str) -> Literal["cancel", "cancel_it", "cancel_visit"]:
    """How a clear cancel is put to public.scheduler_visit_wish. Only words that name the visit are clear by themselves: "cancel" and "cancel it" have to stand right behind a message about the visit, and the database decides that."""
    return "cancel_it" if cancels_it(text) else "cancel_visit" if _VISIT_NAMED.search(_plain(text)) else "cancel"


def only_thanks(text: str) -> bool:
    """Nothing but a thank-you ("thank you", "ok thanks andi", "🙏"): it takes back nothing that was written before it."""
    return "?" not in text and (_ONLY_THANKS.match(_plain(text)) is not None or re.fullmatch("[🙏🏻-🏿\\s]+", text.strip()) is not None and "🙏" in text)


def read(text: str) -> Intent | None:
    plain = _plain(text)
    if _NO_VISIT.match(plain) and "?" not in text and "？" not in text:
        return "not_wanted"
    if _HAS_CANCEL.search(plain):
        return "cancel" if (_CLEAR_CANCEL.match(plain) or _CANCEL_IT.match(plain)) and "?" not in text and "？" not in text else "unsure"
    if _BARE_RESCHEDULE.match(plain):
        return "move"
    word = _RESCHEDULE_ANYWHERE.search(plain) is not None
    if not word and not (_CHANGE.search(text) and _WHEN.search(plain)):
        return None
    if _ORDER.search(plain) and not _VISIT_NAMED.search(plain):   # the date of an order or a delivery: no visit times
        return None if _ORDER_DATE.search(plain) and not word else "unsure"
    return "unsure" if _NEGATION.search(_CANNOT_COME.sub(" ", plain)) else "move"
