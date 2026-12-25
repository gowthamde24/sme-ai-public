"""The summary lines of the assistant's cards for actions on one record, in the language of the chat (9 Dec 2026). The frame around them is in `routed.WORDS`.

DRAFT te / hi / kn: the sentences were written on 9 Dec 2026 and no native speaker has read them. The status and label words are the web's own (apps/web/i18n/strings/app.json: lead.status.*, camp.status.*, lp.f.*)."""

# ruff: noqa: E501

from __future__ import annotations

from typing import Any

Row = dict[str, str]

LINES: dict[str, Row] = {
    "lead_status_same": {"en": "{name} is already: {status}", "te": "{name} స్టేటస్ ఇప్పటికే: {status}", "hi": "{name} की स्थिति पहले से है: {status}", "kn": "{name} ಸ್ಥಿತಿ ಈಗಾಗಲೇ: {status}"},
    "lead_status": {"en": "{name}: status {old} -> {new}", "te": "{name}: స్టేటస్ {old} -> {new}", "hi": "{name}: स्थिति {old} -> {new}", "kn": "{name}: ಸ್ಥಿತಿ {old} -> {new}"},
    "lead_archive": {"en": "Archive the lead {name}", "te": "{name} లీడ్‌ను ఆర్కైవ్ చేయడం", "hi": "{name} की लीड को आर्काइव करना", "kn": "{name} ಲೀಡ್ ಅನ್ನು ಆರ್ಕೈವ್ ಮಾಡುವುದು"},
    "visit_book": {"en": "Visit: {name} on {date} at {time} (they get the usual confirmation)", "te": "విజిట్: {name}, {date} {time} కి (వారికి మామూలు కన్ఫర్మేషన్ వెళ్తుంది)",
                   "hi": "विज़िट: {name}, {date} को {time} बजे (उन्हें हमेशा वाला कन्फ़र्मेशन जाएगा)", "kn": "ಭೇಟಿ: {name}, {date} ರಂದು {time} ಗೆ (ಅವರಿಗೆ ಎಂದಿನ ಖಚಿತಪಡಿಸುವಿಕೆ ಹೋಗುತ್ತದೆ)"},
    "visit_of": {"en": "visit of {name}", "te": "{name} విజిట్", "hi": "{name} की विज़िट", "kn": "{name} ಭೇಟಿ"},
    "visit_cancel": {"en": "Cancel the visit of {name} on {date}", "te": "{name} విజిట్ ({date}) క్యాన్సిల్", "hi": "{name} की {date} वाली विज़िट रद्द", "kn": "{name} ಅವರ {date} ಭೇಟಿ ರದ್ದು"},
    "visit_move": {"en": "Move the visit of {name}: {old} -> {new}", "te": "{name} విజిట్ మార్చడం: {old} -> {new}", "hi": "{name} की विज़िट बदलना: {old} -> {new}", "kn": "{name} ಭೇಟಿ ಬದಲಾವಣೆ: {old} -> {new}"},
    "campaign": {"en": "Campaign {name}: {old} -> {new}", "te": "క్యాంపెయిన్ {name}: {old} -> {new}", "hi": "कैंपेन {name}: {old} -> {new}", "kn": "ಕ್ಯಾಂಪೇನ್ {name}: {old} -> {new}"},
    "price_same": {"en": "{name} is already {price}", "te": "{name} ధర ఇప్పటికే {price}", "hi": "{name} की कीमत पहले से {price} है", "kn": "{name} ಬೆಲೆ ಈಗಾಗಲೇ {price}"},
    "no_price": {"en": "no price", "te": "ధర లేదు", "hi": "कोई कीमत नहीं", "kn": "ಬೆಲೆ ಇಲ್ಲ"},
    "consent_whatsapp": {"en": "{name} agreed to WhatsApp messages (your word, recorded)", "te": "{name} WhatsApp మెసేజ్‌లకు ఒప్పుకున్నారు (మీ మాట మీద రికార్డ్ చేశాం)",
                         "hi": "{name} WhatsApp मैसेज के लिए राज़ी हैं (आपके कहने पर दर्ज किया)", "kn": "{name} WhatsApp ಮೆಸೇಜ್‌ಗಳಿಗೆ ಒಪ್ಪಿದ್ದಾರೆ (ನಿಮ್ಮ ಮಾತಿನ ಮೇಲೆ ದಾಖಲಿಸಿದೆ)"},
    "consent_phone": {"en": "{name} agreed to phone calls (your word, recorded)", "te": "{name} ఫోన్ కాల్స్‌కు ఒప్పుకున్నారు (మీ మాట మీద రికార్డ్ చేశాం)",
                      "hi": "{name} फ़ोन कॉल के लिए राज़ी हैं (आपके कहने पर दर्ज किया)", "kn": "{name} ಫೋನ್ ಕರೆಗಳಿಗೆ ಒಪ್ಪಿದ್ದಾರೆ (ನಿಮ್ಮ ಮಾತಿನ ಮೇಲೆ ದಾಖಲಿಸಿದೆ)"},
    "stop": {"en": "Stop messaging {name}", "te": "{name}కి మెసేజ్‌లు పంపడం ఆపడం", "hi": "{name} को मैसेज भेजना बंद", "kn": "{name} ಅವರಿಗೆ ಮೆಸೇಜ್ ಕಳುಹಿಸುವುದನ್ನು ನಿಲ್ಲಿಸುವುದು"},
    "greeting_title": {"en": "What it says first on calls ({language_name})", "te": "కాల్స్‌లో మొదట చెప్పే మాట ({language_name})", "hi": "कॉल पर सबसे पहले क्या बोलता है ({language_name})", "kn": "ಕಾಲ್ಸ್‌ನಲ್ಲಿ ಮೊದಲು ಹೇಳುವುದು ({language_name})"},
    "greeting": {"en": "First sentence on calls ({language_name}), now: \"{old}\" -> new: \"{new}\"", "te": "కాల్స్‌లో మొదటి మాట ({language_name}), ఇప్పుడు: \"{old}\" -> కొత్తది: \"{new}\"",
                 "hi": "कॉल का पहला वाक्य ({language_name}), अभी: \"{old}\" -> नया: \"{new}\"", "kn": "ಕಾಲ್ಸ್‌ನ ಮೊದಲ ವಾಕ್ಯ ({language_name}), ಈಗ: \"{old}\" -> ಹೊಸದು: \"{new}\""},
    "voice_same": {"en": "your {language_name} voice is already {name}", "te": "మీ {language_name} వాయిస్ ఇప్పటికే {name}", "hi": "आपकी {language_name} आवाज़ पहले से {name} है", "kn": "ನಿಮ್ಮ {language_name} ಧ್ವನಿ ಈಗಾಗಲೇ {name}"},
    "voice": {"en": "The assistant's voice ({language_name}): {old} -> {new}", "te": "అసిస్టెంట్ వాయిస్ ({language_name}): {old} -> {new}", "hi": "असिस्टेंट की आवाज़ ({language_name}): {old} -> {new}", "kn": "ಅಸಿಸ್ಟೆಂಟ್ ಧ್ವನಿ ({language_name}): {old} -> {new}"},
    # DRAFT te / hi / kn (owner approved unread, 24 Dec 2026)
    "voice_calls": {"en": "The assistant's voice in {language_name}, the language your calls start in: {old} -> {new}", "te": "మీ కాల్స్ మొదలయ్యే భాష {language_name}లో అసిస్టెంట్ వాయిస్: {old} -> {new}",
                    "hi": "आपकी कॉल जिस भाषा में शुरू होती हैं, {language_name}, उसमें असिस्टेंट की आवाज़: {old} -> {new}", "kn": "ನಿಮ್ಮ ಕಾಲ್ಸ್ ಶುರುವಾಗುವ ಭಾಷೆ {language_name} ನಲ್ಲಿ ಅಸಿಸ್ಟೆಂಟ್ ಧ್ವನಿ: {old} -> {new}"},
    "standard_voice": {"en": "the standard voice", "te": "మామూలు వాయిస్", "hi": "सामान्य आवाज़", "kn": "ಸಾಮಾನ್ಯ ಧ್ವನಿ"},
    "first_call_part": {"en": "{source}: first call within {old} -> {new} minutes", "te": "{source}: మొదటి కాల్ {old} -> {new} నిమిషాల్లో", "hi": "{source}: पहली कॉल {old} -> {new} मिनट में", "kn": "{source}: ಮೊದಲ ಕರೆ {old} -> {new} ನಿಮಿಷಗಳಲ್ಲಿ"},
    "first_call": {"en": "First call to new leads: {parts}", "te": "కొత్త లీడ్స్‌కు మొదటి కాల్: {parts}", "hi": "नई लीड को पहली कॉल: {parts}", "kn": "ಹೊಸ ಲೀಡ್‌ಗಳಿಗೆ ಮೊದಲ ಕರೆ: {parts}"},
    "first_call_same": {"en": "the first call is already within {minutes} minutes", "te": "మొదటి కాల్ ఇప్పటికే {minutes} నిమిషాల్లో", "hi": "पहली कॉल पहले से {minutes} मिनट में है", "kn": "ಮೊದಲ ಕರೆ ಈಗಾಗಲೇ {minutes} ನಿಮಿಷಗಳಲ್ಲಿ"},
    "no_minutes": {"en": "the first call has no minutes yet", "te": "మొదటి కాల్‌కు ఇంకా నిమిషాలు లేవు", "hi": "पहली कॉल के लिए अभी मिनट तय नहीं हैं", "kn": "ಮೊದಲ ಕರೆಗೆ ಇನ್ನೂ ನಿಮಿಷಗಳಿಲ್ಲ"},
    "calling_hours": {"en": "Calling hours: {old} -> {new}", "te": "కాల్స్ చేసే టైమ్: {old} -> {new}", "hi": "कॉल का समय: {old} -> {new}", "kn": "ಕರೆ ಮಾಡುವ ಸಮಯ: {old} -> {new}"},
    "auto_reply": {"en": "Automatic replies: {old} -> {new}", "te": "ఆటోమేటిక్ రిప్లైలు: {old} -> {new}", "hi": "अपने-आप जवाब: {old} -> {new}", "kn": "ಸ್ವಯಂಚಾಲಿತ ಉತ್ತರಗಳು: {old} -> {new}"},
    "auto_reply_same": {"en": "automatic replies {state}", "te": "ఆటోమేటిక్ రిప్లైలు {state}", "hi": "अपने-आप जवाब {state}", "kn": "ಸ್ವಯಂಚಾಲಿತ ಉತ್ತರಗಳು {state}"},
    "source_same": {"en": "{label} is {state}", "te": "{label}: {state}", "hi": "{label}: {state}", "kn": "{label}: {state}"},
    "nobody": {"en": "nobody to send to", "te": "పంపడానికి ఎవరూ లేరు", "hi": "भेजने के लिए कोई नहीं", "kn": "ಕಳುಹಿಸಲು ಯಾರೂ ಇಲ್ಲ"},
    "not_accepted": {"en": "not accepted", "te": "ఒప్పుకోలేదు", "hi": "स्वीकार नहीं हुआ", "kn": "ಸ್ವೀಕರಿಸಲಿಲ್ಲ"},
}

DAYS: dict[str, list[str]] = {
    "en": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"], "te": ["సోమ", "మంగళ", "బుధ", "గురు", "శుక్ర", "శని", "ఆది"],
    "hi": ["सोम", "मंगल", "बुध", "गुरु", "शुक्र", "शनि", "रवि"], "kn": ["ಸೋಮ", "ಮಂಗಳ", "ಬುಧ", "ಗುರು", "ಶುಕ್ರ", "ಶನಿ", "ಭಾನು"],
}
OWN_HOURS: Row = {"en": "the assistant's own hours", "te": "అసిస్టెంట్ సొంత టైమ్", "hi": "असिस्टेंट का अपना समय", "kn": "ಅಸಿಸ್ಟೆಂಟ್‌ನ ಸ್ವಂತ ಸಮಯ"}
ON_OFF: dict[str, Row] = {"on": {"en": "on", "te": "ఆన్", "hi": "चालू", "kn": "ಆನ್"}, "off": {"en": "off", "te": "ఆఫ్", "hi": "बंद", "kn": "ಆಫ್"}}
SOURCE_STATE: dict[str, Row] = {"active": {"en": "active", "te": "నడుస్తోంది", "hi": "चालू", "kn": "ಸಕ್ರಿಯ"}, "paused": {"en": "paused", "te": "ఆపి ఉంది", "hi": "रुका हुआ", "kn": "ನಿಲ್ಲಿಸಲಾಗಿದೆ"}}
VOICE_LANGUAGES: dict[str, Row] = {
    "en": {"en": "English", "te": "ఇంగ్లీష్", "hi": "अंग्रेज़ी", "kn": "ಇಂಗ್ಲಿಷ್"},
    "te": {"en": "Telugu", "te": "తెలుగు", "hi": "तेलुगु", "kn": "ತೆಲುಗು"},
    "hi": {"en": "Hindi", "te": "హిందీ", "hi": "हिन्दी", "kn": "ಹಿಂದಿ"},
    "kn": {"en": "Kannada", "te": "కన్నడ", "hi": "कन्नड़", "kn": "ಕನ್ನಡ"},
}

LEAD_STATUS: dict[str, Row] = {
    "new": {"en": "New", "te": "కొత్తది", "hi": "नया", "kn": "ಹೊಸದು"},
    "in_review": {"en": "Being looked at", "te": "చూస్తున్నాము", "hi": "देखा जा रहा है", "kn": "ನೋಡುತ್ತಿದ್ದೇವೆ"},
    "qualified": {"en": "Good fit", "te": "సరైనది", "hi": "सही है", "kn": "ಸರಿಯಾದದ್ದು"},
    "disqualified": {"en": "Not a fit", "te": "సరిపోదు", "hi": "सही नहीं", "kn": "ಸರಿಹೊಂದುವುದಿಲ್ಲ"},
}
CAMPAIGN_STATUS: dict[str, Row] = {
    "draft": {"en": "Draft", "te": "డ్రాఫ్ట్", "hi": "मसौदा", "kn": "ಕರಡು"},
    "approved": {"en": "Approved", "te": "ఓకే చేశారు", "hi": "मंज़ूर", "kn": "ಒಪ್ಪಿಗೆ ಆಗಿದೆ"},
    "running": {"en": "Running", "te": "నడుస్తోంది", "hi": "चल रहा है", "kn": "ನಡೆಯುತ್ತಿದೆ"},
    "paused": {"en": "Paused", "te": "ఆపారు", "hi": "रुका हुआ", "kn": "ನಿಲ್ಲಿಸಲಾಗಿದೆ"},
    "done": {"en": "Done", "te": "పూర్తయింది", "hi": "पूरा हुआ", "kn": "ಮುಗಿದಿದೆ"},
    "cancelled": {"en": "Cancelled", "te": "రద్దు చేశారు", "hi": "रद्द", "kn": "ರದ್ದಾಗಿದೆ"},
}
CAMPAIGN_AFTER = {"pause": "paused", "resume": "running", "cancel": "cancelled", "approve": "approved"}   # what each action leaves the campaign as
FIELDS: dict[str, Row] = {
    "name": {"en": "name", "te": "పేరు", "hi": "नाम", "kn": "ಹೆಸರು"},
    "city": {"en": "town", "te": "ఊరు", "hi": "शहर", "kn": "ಊರು"},
    "interest": {"en": "wants", "te": "ఉత్పత్తి లేదా సేవ", "hi": "उत्पाद या सेवा", "kn": "ಉತ್ಪನ್ನ ಅಥವಾ ಸೇವೆ"},
    "notes": {"en": "note", "te": "నోట్", "hi": "नोट", "kn": "ನೋಟ್"},
    "quantity": {"en": "how much", "te": "ఎంత", "hi": "कितना", "kn": "ಎಷ್ಟು"},
    "area": {"en": "area", "te": "ప్రాంతం", "hi": "इलाका", "kn": "ಪ್ರದೇಶ"},
    "budget": {"en": "budget", "te": "బడ్జెట్", "hi": "बजट", "kn": "ಬಜೆಟ್"},
    "timeline": {"en": "when", "te": "ఎప్పుడు", "hi": "कब", "kn": "ಯಾವಾಗ"},
    "urgency": {"en": "how urgent", "te": "ఎంత అత్యవసరం", "hi": "कितना जरूरी", "kn": "ಎಷ್ಟು ತುರ್ತು"},
}
URGENCY: dict[str, Row] = {
    "low": {"en": "low", "te": "తక్కువ", "hi": "कम", "kn": "ಕಡಿಮೆ"},
    "normal": {"en": "normal", "te": "మామూలు", "hi": "सामान्य", "kn": "ಸಾಮಾನ್ಯ"},
    "high": {"en": "high", "te": "ఎక్కువ", "hi": "ज़्यादा", "kn": "ಹೆಚ್ಚು"},
}


def _of(row: Row, language: str) -> str:
    return row.get(language, row["en"])


def say(key: str, language: str, **kw: Any) -> str:
    return _of(LINES[key], language).format(**kw)


def word(table: dict[str, Row], value: object, language: str) -> str:
    """The person's word for an internal value; a value we have no word for is shown with its underscores as spaces."""
    key = str(value or "")
    row = table.get(key)
    return _of(row, language) if row else (key.replace("_", " ") or "?")


def changes(fields: dict[str, Any], language: str) -> str:
    return "; ".join(f"{word(FIELDS, k, language)} -> {word(URGENCY, v, language) if k == 'urgency' else v}" for k, v in fields.items())
