"""The fixed words of the messages a visit makes (job AS, ADR 0067): a confirmation, a reminder and "we would be happy to see you" (the offer on a call request). They name no PLACE (4 Nov 2026:
"our shop" reached a school's parents and a builder's customers): every business type is visited, so the words fit them all.

These are TEMPLATES, not model output: the same visit gives the same words. The money rule is not here: the outbox policy (job AT) decides what happens to the words, and a message that
mentions an amount (an advance) is held for a person by it. English is the shop's own; every other language is a MACHINE DRAFT that no native reader has read. Telugu, Hindi and Kannada may be
sent all the same: owner approved unread, 24 Dec 2026. In a language that is not in APPROVED_LANGUAGES (Tamil, Malayalam) the outbox is told the words are uncertain, and the message waits for a
person (reason `uncertain`). Consent, STOP, quiet hours and the 24-hour rule are the outbox's and are the same for every language. Dates are written in the language's own weekday and month names; the time is 12-hour in English and 24-hour (HH:MM) elsewhere."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal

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
        "confirmation": "మీ సందర్శన {when} నిర్ధారించబడింది. మిమ్మల్ని కలవడానికి ఎదురుచూస్తున్నాము. మీ ప్లాన్లు మారితే దయచేసి మాకు తెలియజేయండి.",
        "reminder": "గుర్తుచేస్తున్నాము: మీ సందర్శన {when} ఉంది. మిమ్మల్ని కలవడానికి ఎదురుచూస్తున్నాము.",
        "offer": "మీ ఆసక్తికి ధన్యవాదాలు. మిమ్మల్ని స్వాగతించడానికి సంతోషిస్తాము. మీకు అనుకూలమైన రోజు, సమయం మాకు చెప్పండి.",
        "advance": " స్లాట్ కోసం {amount} అడ్వాన్స్ అవసరం.",
        "when": "{weekday}, {day} {month}, సమయం {time}",
    },
    "hi": {
        "confirmation": "आपकी विज़िट {when} के लिए पक्की हो गई है। हमें आपका इंतज़ार रहेगा। अगर आपका कार्यक्रम बदले तो कृपया हमें बताएँ।",
        "reminder": "याद दिलाना: आपकी विज़िट {when} है। हमें आपका इंतज़ार रहेगा।",
        "offer": "आपकी रुचि के लिए धन्यवाद। हमें आपका स्वागत करके खुशी होगी। कृपया बताएँ कि आपके लिए कौन सा दिन और समय ठीक रहेगा।",
        "advance": " स्लॉट के लिए {amount} एडवांस चाहिए।",
        "when": "{weekday}, {day} {month}, समय {time}",
    },
    "kn": {
        "confirmation": "ನಿಮ್ಮ ಭೇಟಿ {when} ದೃಢಪಟ್ಟಿದೆ. ನಿಮ್ಮನ್ನು ಭೇಟಿಯಾಗಲು ಕಾಯುತ್ತಿದ್ದೇವೆ. ನಿಮ್ಮ ಭೇಟಿಯಲ್ಲಿ ಬದಲಾವಣೆ ಇದ್ದಲ್ಲಿ ದಯವಿಟ್ಟು ನಮಗೆ ತಿಳಿಸಿ.",
        "reminder": "ಜ್ಞಾಪನೆ: ನಿಮ್ಮ ಭೇಟಿ {when} ಇದೆ. ನಿಮ್ಮನ್ನು ನಿರೀಕ್ಷಿಸುತ್ತಿದ್ದೇವೆ.",
        "offer": "ನಿಮ್ಮ ಆಸಕ್ತಿಗೆ ಧನ್ಯವಾದಗಳು. ನಿಮ್ಮನ್ನು ಸ್ವಾಗತಿಸಲು ಸಂತೋಷ. ನಿಮಗೆ ಅನುಕೂಲವಾದ ದಿನ ಮತ್ತು ಸಮಯವನ್ನು ತಿಳಿಸಿ.",
        "advance": " ಸ್ಲಾಟ್‌ಗಾಗಿ {amount} ಮುಂಗಡ ಬೇಕು.",
        "when": "{weekday}, {day} {month}, ಸಮಯ {time}",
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


def _time(language: str, at: datetime) -> str:
    if language == "en":
        hour = at.hour % 12 or 12
        return f"{hour}:{at.minute:02d} {'am' if at.hour < 12 else 'pm'}"
    return f"{at.hour:02d}:{at.minute:02d}"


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
    local = starts_at.astimezone(IST)
    when = words["when"].format(
        weekday=WEEKDAYS[language][local.weekday()],
        day=local.day,
        month=MONTHS[language][local.month - 1],
        monthnum=f"{local.month:02d}",
        year=local.year,
        time=_time(language, local),
    )
    text = words[kind].format(when=when)
    if kind == "confirmation" and advance_paise:
        text += words["advance"].format(amount=format_rupees(advance_paise))
    return text
