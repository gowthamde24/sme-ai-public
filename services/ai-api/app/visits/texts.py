"""The fixed words of the messages a visit makes (job AS, ADR 0067): a confirmation, a reminder and "we would be happy to see you" (the offer on a call request). They name no PLACE (4 Nov 2026:
"our shop" reached a school's parents and a builder's customers): every business type is visited, so the words fit them all.

These are TEMPLATES, not model output: the same visit gives the same words. The money rule is not here: the outbox policy (job AT) decides what happens to the words, and a message that
mentions an amount (an advance) is held for a person by it. English is the shop's own; every other language is a MACHINE DRAFT that no native reader has read. Telugu, Hindi and Kannada may be
sent all the same: owner approved unread, 24 Dec 2026. In a language that is not in APPROVED_LANGUAGES (Tamil, Malayalam) the outbox is told the words are uncertain, and the message waits for a
person (reason `uncertain`). Consent, STOP, quiet hours and the 24-hour rule are the outbox's and are the same for every language. Telugu, Hindi and Kannada are written the way people
talk (27 Dec 2026): Telugu keeps the everyday English words in English letters, day and month too; Hindi and Kannada write them in their own letters. The time is 12-hour with the part of the day
("ఉదయం 11 గంటలకి"); Tamil and Malayalam keep 24-hour (HH:MM). The Telugu reminder: owner approved, 27 Dec 2026; the other te, hi and kn words, the longer Telugu
confirmation here too, are owner approved unread, 24 Dec 2026 (the owner read the automatic one, confirm_texts.py)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal

from app.telephony.clock_words import part_of_day
from app.today.service import format_rupees

IST = timezone(timedelta(hours=5, minutes=30))
Language = Literal["en", "te", "hi", "kn", "ta", "ml", "mr"]
Kind = Literal["confirmation", "reminder", "offer"]

# languages whose templates may be sent without a person looking at each message. te, hi, kn: owner approved unread, 24 Dec 2026 (NOT read by a native reader).
APPROVED_LANGUAGES: frozenset[str] = frozenset({"en", "te", "hi", "kn"})

WEEKDAYS: dict[str, tuple[str, ...]] = {  # Monday first (datetime.weekday())
    "en": ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
    "te": ("సోమవారం", "మంగళవారం", "బుధవారం", "గురువారం", "శుక్రవారం", "శనివారం", "ఆదివారం"),
    "hi": ("सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार"),
    "kn": ("ಸೋಮವಾರ", "ಮಂಗಳವಾರ", "ಬುಧವಾರ", "ಗುರುವಾರ", "ಶುಕ್ರವಾರ", "ಶನಿವಾರ", "ಭಾನುವಾರ"),
    "ta": ("திங்கள்", "செவ்வாய்", "புதன்", "வியாழன்", "வெள்ளி", "சனி", "ஞாயிறு"),
    "ml": ("തിങ്കൾ", "ചൊവ്വ", "ബുധൻ", "വ്യാഴം", "വെള്ളി", "ശനി", "ഞായർ"),
}
MONTHS: dict[str, tuple[str, ...]] = {
    "en": ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"),
    "te": ("జనవరి", "ఫిబ్రవరి", "మార్చి", "ఏప్రిల్", "మే", "జూన్", "జూలై", "ఆగస్టు", "సెప్టెంబర్", "అక్టోబర్", "నవంబర్", "డిసెంబర్"),
    "hi": ("जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"),
    "kn": ("ಜನವರಿ", "ಫೆಬ್ರವರಿ", "ಮಾರ್ಚ್", "ಏಪ್ರಿಲ್", "ಮೇ", "ಜೂನ್", "ಜುಲೈ", "ಆಗಸ್ಟ್", "ಸೆಪ್ಟೆಂಬರ್", "ಅಕ್ಟೋಬರ್", "ನವೆಂಬರ್", "ಡಿಸೆಂಬರ್"),
    "ta": ("ஜனவரி", "பிப்ரவரி", "மார்ச்", "ஏப்ரல்", "மே", "ஜூன்", "ஜூலை", "ஆகஸ்ட்", "செப்டம்பர்", "அக்டோபர்", "நவம்பர்", "டிசம்பர்"),
    "ml": ("ജനുവരി", "ഫെബ്രുവരി", "മാർച്ച്", "ഏപ്രിൽ", "മേയ്", "ജൂൺ", "ജൂലൈ", "ഓഗസ്റ്റ്", "സെപ്റ്റംബർ", "ഒക്ടോബർ", "നവംബർ", "ഡിസംബർ"),
}  # fmt: skip

# {when} = "<weekday>, <day> <month> at <time>" in the language's order; {amount} = "₹500.00".
# The word lists of the outbox policy match Indic words as substrings, so a template can trip them by accident (Tamil "உறுதி", "confirmed", holds the word for a guarantee; the Tamil months ஜனவரி and
# பிப்ரவரி end in "வரி", tax; Kannada "ಬದಲಾದರೆ", "if it changes", holds "ದರ", rate). Those words are avoided here (Tamil dates are numbers), and tests/integration/test_visits_api.py runs every
# template, in every language and for many dates, through the database's own word check and requires that none is flagged.
TEMPLATES: dict[str, dict[str, str]] = {
    "en": {
        "confirmation": "Your visit is confirmed for {when}. We look forward to seeing you. If your plans change, please let us know.",
        "reminder": "A reminder: your visit is on {when}. We look forward to seeing you.",
        "offer": "Thank you for your interest. We would be happy to welcome you. Please tell us a day and time that suits you.",
        "advance": " An advance of {amount} is requested to hold the slot.",
        "when": "{weekday}, {day} {month} at {time}",
    },
    "te": {
        "confirmation": "మీ visit confirm అయింది అండి 👍\n{when}.\nమీ కోసం ఎదురుచూస్తుంటాం. Plan ఏమైనా మారితే మాకు చెప్పండి.",
        "reminder": "గుర్తు చేస్తున్నాం అండి, మీ visit ఉంది:\n{when}.\nమీ కోసం ఎదురుచూస్తుంటాం.",
        "offer": "Interest చూపించినందుకు thanks అండి. మీరు వస్తే మాకు సంతోషం. మీకు ఏ రోజు, ఏ time వీలవుతుందో చెప్పండి.",
        "advance": " Slot కోసం {amount} advance కావాలి.",
        "when": "{weekday}, {day} {month}, {time}",
    },
    "hi": {
        "confirmation": "आपकी विज़िट कन्फ़र्म हो गई है 👍\n{when}।\nहम आपका इंतज़ार करेंगे। प्लान बदले तो हमें बता दीजिए।",
        "reminder": "याद दिला रहे हैं, आपकी विज़िट है:\n{when}।\nहम आपका इंतज़ार करेंगे।",
        "offer": "इंटरेस्ट दिखाने के लिए थैंक्यू। आप आएँगे तो हमें खुशी होगी। बताइए, आपके लिए कौन सा दिन और टाइम ठीक रहेगा।",
        "advance": " स्लॉट के लिए {amount} एडवांस चाहिए।",
        "when": "{weekday}, {day} {month}, {time}",
    },
    "kn": {
        "confirmation": "ನಿಮ್ಮ ವಿಸಿಟ್ ಕನ್ಫರ್ಮ್ ಆಗಿದೆ 👍\n{when}.\nನಿಮಗಾಗಿ ಕಾಯ್ತಾ ಇರ್ತೀವಿ. ಪ್ಲಾನ್‌ನಲ್ಲಿ ಚೇಂಜ್ ಇದ್ರೆ ನಮಗೆ ಹೇಳಿ.",
        "reminder": "ನೆನಪಿಸ್ತಾ ಇದ್ದೀವಿ, ನಿಮ್ಮ ವಿಸಿಟ್ ಇದೆ:\n{when}.\nನಿಮಗಾಗಿ ಕಾಯ್ತಾ ಇರ್ತೀವಿ.",
        "offer": "ಇಂಟರೆಸ್ಟ್ ತೋರಿಸಿದ್ದಕ್ಕೆ ಥ್ಯಾಂಕ್ಸ್. ನೀವು ಬಂದ್ರೆ ನಮಗೆ ಖುಷಿ. ನಿಮಗೆ ಯಾವ ದಿನ, ಯಾವ ಟೈಮ್ ಸರಿ ಹೋಗುತ್ತೆ ಹೇಳಿ.",
        "advance": " ಸ್ಲಾಟ್‌ಗೆ {amount} ಅಡ್ವಾನ್ಸ್ ಬೇಕು.",
        "when": "{weekday}, {day} {month}, {time}",
    },
    "ta": {
        "confirmation": "உங்கள் வருகை {when} பதிவு செய்யப்பட்டுள்ளது. உங்களை சந்திக்க காத்திருக்கிறோம். உங்கள் திட்டம் மாறினால் தயவுசெய்து எங்களுக்குத் தெரிவிக்கவும்.",
        "reminder": "நினைவூட்டல்: உங்கள் வருகை {when}. உங்களை எதிர்பார்க்கிறோம்.",
        "offer": "உங்கள் ஆர்வத்திற்கு நன்றி. உங்களை வரவேற்க மகிழ்ச்சி. உங்களுக்கு வசதியான நாள் மற்றும் நேரத்தை தெரிவிக்கவும்.",
        "advance": " இடத்திற்காக {amount} முன்பணம் தேவை.",
        "when": "{weekday}, {day}-{monthnum}-{year}, நேரம் {time}",
    },
    "ml": {
        "confirmation": "നിങ്ങളുടെ സന്ദർശനം {when} ന് സ്ഥിരീകരിച്ചിരിക്കുന്നു. നിങ്ങളെ കാണാൻ കാത്തിരിക്കുന്നു. നിങ്ങളുടെ പദ്ധതി മാറിയാൽ ദയവായി ഞങ്ങളെ അറിയിക്കുക.",
        "reminder": "ഓർമ്മപ്പെടുത്തൽ: നിങ്ങളുടെ സന്ദർശനം {when} ന് ആണ്. നിങ്ങളെ പ്രതീക്ഷിക്കുന്നു.",
        "offer": "താൽപര്യം കാണിച്ചതിന് നന്ദി. നിങ്ങളെ സ്വാഗതം ചെയ്യാൻ സന്തോഷമുണ്ട്. നിങ്ങൾക്ക് സൗകര്യമുള്ള ദിവസവും സമയവും അറിയിക്കുക.",
        "advance": " ഈ സമയം മാറ്റിവെക്കാൻ {amount} മുൻകൂർ വേണം.",
        "when": "{weekday}, {day} {month}, സമയം {time}",
    },
}  # fmt: skip


def is_approved(language: str) -> bool:
    return language in APPROVED_LANGUAGES


# "at 1", "at 11", "at 11:30" after the part of the day
_CLOCK: dict[str, tuple[str, str, str]] = {
    "te": ("{h} గంటకి", "{h} గంటలకి", "{h}:{m} కి"),
    "hi": ("{h} बजे", "{h} बजे", "{h}:{m} बजे"),
    "kn": ("{h} ಗಂಟೆಗೆ", "{h} ಗಂಟೆಗೆ", "{h}:{m} ಕ್ಕೆ"),
}


def _time(language: str, at: datetime) -> str:
    if language == "en":
        hour = at.hour % 12 or 12
        return f"{hour}:{at.minute:02d} {'am' if at.hour < 12 else 'pm'}"
    if language in _CLOCK:
        hour, sharp = at.hour % 12 or 12, at.minute == 0
        one, many, minutes = _CLOCK[language]
        return f"{part_of_day(at.hour * 60 + at.minute, language)} " + ((one if hour == 1 else many) if sharp else minutes).format(h=hour, m=f"{at.minute:02d}")
    return f"{at.hour:02d}:{at.minute:02d}"


def when_text(language: str, starts_at: datetime) -> str:
    """One time in the language's own order: "Tuesday, 3 November at 11:00 am", "Tuesday, 3 November, ఉదయం 11 గంటలకి" (India time)."""
    language = language if language in TEMPLATES else "en"
    local = starts_at.astimezone(IST)
    spelled = "en" if language == "te" else language   # Telugu says the day and the month in English
    return TEMPLATES[language]["when"].format(
        weekday=WEEKDAYS[spelled][local.weekday()],
        day=local.day,
        month=MONTHS[spelled][local.month - 1],
        monthnum=f"{local.month:02d}",
        year=local.year,
        time=_time(language, local),
    )


def render(
    kind: Kind, language: str, starts_at: datetime | None = None, advance_paise: int | None = None
) -> str:
    """The words. A confirmation and a reminder need the visit's start; the offer does not. An advance (confirmation only) adds the amount, which makes the outbox hold the message."""
    language = language if language in TEMPLATES else "en"   # job M1: a language with no words here yet (Marathi) gets the English ones (and is not an approved language either)
    words = TEMPLATES[language]
    if kind == "offer":
        return words["offer"]
    if starts_at is None:
        raise ValueError("a confirmation or a reminder needs the visit's start")
    text = words[kind].format(when=when_text(language, starts_at))
    if kind == "confirmation" and advance_paise:
        text += words["advance"].format(amount=format_rupees(advance_paise))
    return text
