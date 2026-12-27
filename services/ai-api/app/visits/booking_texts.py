"""The words the assistant says when it books a visit for a customer in a chat (appointment booking, 14 Nov 2026). Fixed templates, like app/visits/texts.py: the same situation gives the same words, so
nothing a model wrote reaches a customer about a time or a date. They name no place and no price. English is the business's own; Telugu, Hindi and Kannada, in everyday spoken words
since 27 Dec 2026, are MACHINE DRAFTS no native reader has read; they may be sent all the same (owner approved unread, 24 Dec 2026; texts.APPROVED_LANGUAGES). The owner read the Telugu "offer", "cancelled", "team_told" and
the first sentence of "taken" (owner approved, 27 Dec 2026). NOT READ BY THE OWNER: "moved" as it stands here, "request_passed", the day and time added to "cancelled" later that day, "which" (somebody with two visits), and "too_near".
Another language gets the English words.
{list} is one line per free time: "1) Tuesday, 3 November, 11:00 am"; {when} is one time written the same way (texts.render's own `when`)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from app.visits import texts

Kind = Literal["offer", "booked", "moved", "cancelled", "taken", "too_near", "none", "request_passed", "team_told", "not_passed", "no_visit", "have_visit", "which"]

TEMPLATES: dict[str, dict[str, str]] = {
    "en": {
        "offer": "These times are free:\n{list}\nReply with the number to book (for example 1).",
        "booked": "Done. Your visit is booked for {when}. We will confirm it by message. To change it reply RESCHEDULE, to cancel reply CANCEL.",
        "moved": "Done. Your visit is moved to {when}. We will confirm it by message.",
        "cancelled": "Your visit is cancelled:\n{when}.\nTo book another time just say you would like to book.",
        "taken": "Sorry, that time was just taken. These times are free:\n{list}\nReply with the number to book.",
        "too_near": "Sorry, that time can no longer be booked. These times are free:\n{list}\nReply with the number to book.",
        "none": "Sorry, there is no free time in the next few days. Someone will message you to find a time.",
        "request_passed": "I've passed your visit request to our team. They will confirm the day and time.",
        "team_told": "I've told our team.",
        "not_passed": "Sorry, I could not pass that on just now. Please send it again in a little while.",
        "no_visit": "I could not find a visit to change. Say you would like to book and I will show the free times.",
        "have_visit": "You already have a visit on {when}. To change it reply RESCHEDULE, to cancel reply CANCEL.",
        "which": "You have more than one visit:\n{list}\nReply with the number of the visit you mean (for example 1).",
    },
    "te": {
        "offer": "ఈ timings ఖాళీగా ఉన్నాయి:\n{list}\nBook చేయాలంటే number పంపండి (ఉదాహరణకి 1).",
        "booked": "మీ visit book అయింది అండి 👍\n{when}. Message లో confirm చేస్తాం. Time మార్చాలంటే RESCHEDULE అని, వద్దనుకుంటే CANCEL అని reply చేయండి.",
        "moved": "మీ visit time మార్చాం అండి 👍\n{when}. Message లో confirm చేస్తాం.",
        "cancelled": "మీ visit cancel అయింది అండి.\n{when}.\nఇంకో time కి book చేయాలంటే, book చేయాలి అని చెప్పండి.",
        "taken": "Sorry అండి, ఆ time ఇప్పుడే వేరే వాళ్ళు తీసుకున్నారు. ఈ timings ఖాళీగా ఉన్నాయి:\n{list}\nBook చేయాలంటే number పంపండి.",
        "too_near": "Sorry అండి, ఆ time కి ఇప్పుడు book చేయలేం. ఈ timings ఖాళీగా ఉన్నాయి:\n{list}\nBook చేయాలంటే number పంపండి.",
        "none": "Sorry అండి, వచ్చే కొన్ని రోజుల్లో ఖాళీ time లేదు. ఏ time కుదురుతుందో చూడటానికి మా వాళ్ళు మీకు message చేస్తారు.",
        "request_passed": "మీ visit గురించి మా team కి చెప్పాను అండి. రోజు, time వాళ్ళు confirm చేస్తారు.",
        "team_told": "మా team కి చెప్పాను అండి.",
        "not_passed": "Sorry అండి, ఇప్పుడు మా వాళ్ళకి చెప్పలేకపోయాను. కాసేపాగి మళ్ళీ పంపండి.",
        "no_visit": "మార్చడానికి మీ visit ఏదీ కనిపించలేదు అండి. Book చేయాలి అని చెప్పండి, ఖాళీ timings చూపిస్తాను.",
        "have_visit": "మీకు ఇప్పటికే visit ఉంది అండి:\n{when}. Time మార్చాలంటే RESCHEDULE అని, వద్దనుకుంటే CANCEL అని reply చేయండి.",
        "which": "మీకు ఒకటి కంటే ఎక్కువ visits ఉన్నాయి అండి:\n{list}\nఏ visit గురించో దాని number పంపండి (ఉదాహరణకి 1).",
    },
    "hi": {
        "offer": "ये टाइम खाली हैं:\n{list}\nबुक करना हो तो नंबर भेजिए (जैसे 1)।",
        "booked": "आपकी विज़िट बुक हो गई है 👍\n{when}। हम मैसेज से कन्फ़र्म करेंगे। टाइम बदलना हो तो RESCHEDULE, कैंसल करना हो तो CANCEL लिखकर भेजिए।",
        "moved": "आपकी विज़िट का टाइम बदल दिया है 👍\n{when}। हम मैसेज से कन्फ़र्म करेंगे।",
        "cancelled": "आपकी विज़िट कैंसल हो गई है।\n{when}।\nदूसरे टाइम पर बुक करना हो तो लिखिए, बुक करना है।",
        "taken": "सॉरी, वह टाइम अभी-अभी किसी और ने ले लिया। ये टाइम खाली हैं:\n{list}\nबुक करना हो तो नंबर भेजिए।",
        "too_near": "सॉरी, वह टाइम अब बुक नहीं हो सकता। ये टाइम खाली हैं:\n{list}\nबुक करना हो तो नंबर भेजिए।",
        "none": "सॉरी, अगले कुछ दिनों में कोई टाइम खाली नहीं है। टाइम तय करने के लिए हमारी टीम से कोई आपको मैसेज करेगा।",
        "request_passed": "आपकी विज़िट के बारे में हमारी टीम को बता दिया है। दिन और टाइम वे कन्फ़र्म करेंगे।",
        "team_told": "हमारी टीम को बता दिया है।",
        "not_passed": "सॉरी, यह अभी टीम तक नहीं पहुँच पाया। थोड़ी देर में फिर से भेजिए।",
        "no_visit": "बदलने के लिए आपकी कोई विज़िट नहीं मिली। लिखिए, बुक करना है, तो खाली टाइम दिखा दिए जाएँगे।",
        "have_visit": "आपकी विज़िट पहले से बुक है:\n{when}। टाइम बदलना हो तो RESCHEDULE, कैंसल करना हो तो CANCEL लिखकर भेजिए।",
        "which": "आपकी एक से ज़्यादा विज़िट बुक हैं:\n{list}\nकौन सी विज़िट, उसका नंबर भेजिए (जैसे 1)।",
    },
    "kn": {
        "offer": "ಈ ಟೈಮ್‌ಗಳು ಖಾಲಿ ಇವೆ:\n{list}\nಬುಕ್ ಮಾಡಬೇಕು ಅಂದ್ರೆ ನಂಬರ್ ಕಳಿಸಿ (ಉದಾಹರಣೆಗೆ 1).",
        "booked": "ನಿಮ್ಮ ವಿಸಿಟ್ ಬುಕ್ ಆಗಿದೆ 👍\n{when}. ಮೆಸೇಜ್‌ನಲ್ಲಿ ಕನ್ಫರ್ಮ್ ಮಾಡ್ತೀವಿ. ಟೈಮ್ ಬದಲಿಸಬೇಕು ಅಂದ್ರೆ RESCHEDULE ಅಂತ, ಬೇಡ ಅಂದ್ರೆ CANCEL ಅಂತ ರಿಪ್ಲೈ ಮಾಡಿ.",
        "moved": "ನಿಮ್ಮ ವಿಸಿಟ್ ಟೈಮ್ ಬದಲಿಸಿದ್ದೀವಿ 👍\n{when}. ಮೆಸೇಜ್‌ನಲ್ಲಿ ಕನ್ಫರ್ಮ್ ಮಾಡ್ತೀವಿ.",
        "cancelled": "ನಿಮ್ಮ ವಿಸಿಟ್ ಕ್ಯಾನ್ಸಲ್ ಆಗಿದೆ.\n{when}.\nಬೇರೆ ಟೈಮ್‌ಗೆ ಬುಕ್ ಮಾಡಬೇಕು ಅಂದ್ರೆ, ಬುಕ್ ಮಾಡಬೇಕು ಅಂತ ಹೇಳಿ.",
        "taken": "ಸಾರಿ, ಆ ಟೈಮ್ ಈಗಷ್ಟೇ ಬೇರೆಯವರು ತಗೊಂಡಿದ್ದಾರೆ. ಈ ಟೈಮ್‌ಗಳು ಖಾಲಿ ಇವೆ:\n{list}\nಬುಕ್ ಮಾಡಬೇಕು ಅಂದ್ರೆ ನಂಬರ್ ಕಳಿಸಿ.",
        "too_near": "ಸಾರಿ, ಆ ಟೈಮ್ ಈಗ ಬುಕ್ ಮಾಡೋಕೆ ಆಗಲ್ಲ. ಈ ಟೈಮ್‌ಗಳು ಖಾಲಿ ಇವೆ:\n{list}\nಬುಕ್ ಮಾಡಬೇಕು ಅಂದ್ರೆ ನಂಬರ್ ಕಳಿಸಿ.",
        "none": "ಸಾರಿ, ಮುಂದಿನ ಕೆಲವು ದಿನ ಯಾವ ಟೈಮೂ ಖಾಲಿ ಇಲ್ಲ. ಟೈಮ್ ನೋಡೋಕೆ ನಮ್ಮ ಟೀಮ್‌ನವರು ನಿಮಗೆ ಮೆಸೇಜ್ ಮಾಡ್ತಾರೆ.",
        "request_passed": "ನಿಮ್ಮ ವಿಸಿಟ್ ಬಗ್ಗೆ ನಮ್ಮ ಟೀಮ್‌ಗೆ ಹೇಳಿದ್ದೀನಿ. ದಿನ ಮತ್ತು ಟೈಮ್ ಅವರು ಕನ್ಫರ್ಮ್ ಮಾಡ್ತಾರೆ.",
        "team_told": "ನಮ್ಮ ಟೀಮ್‌ಗೆ ಹೇಳಿದ್ದೀನಿ.",
        "not_passed": "ಸಾರಿ, ಈಗ ನಮ್ಮ ಟೀಮ್‌ಗೆ ಹೇಳೋಕೆ ಆಗಲಿಲ್ಲ. ಸ್ವಲ್ಪ ಹೊತ್ತಾದ ಮೇಲೆ ಮತ್ತೆ ಕಳಿಸಿ.",
        "no_visit": "ಬದಲಿಸೋಕೆ ನಿಮ್ಮ ವಿಸಿಟ್ ಯಾವುದೂ ಕಾಣಿಸಲಿಲ್ಲ. ಬುಕ್ ಮಾಡಬೇಕು ಅಂತ ಹೇಳಿ, ಖಾಲಿ ಇರೋ ಟೈಮ್ ತೋರಿಸ್ತೀನಿ.",
        "have_visit": "ನಿಮಗೆ ಈಗಾಗಲೇ ವಿಸಿಟ್ ಇದೆ:\n{when}. ಟೈಮ್ ಬದಲಿಸಬೇಕು ಅಂದ್ರೆ RESCHEDULE ಅಂತ, ಬೇಡ ಅಂದ್ರೆ CANCEL ಅಂತ ರಿಪ್ಲೈ ಮಾಡಿ.",
        "which": "ನಿಮಗೆ ಒಂದಕ್ಕಿಂತ ಹೆಚ್ಚು ವಿಸಿಟ್ ಇವೆ:\n{list}\nಯಾವ ವಿಸಿಟ್ ಅಂತ ನಂಬರ್ ಕಳಿಸಿ (ಉದಾಹರಣೆಗೆ 1).",
    },
}  # fmt: skip


def language_of(language: str) -> str:
    return language if language in TEMPLATES else "en"


def is_approved(language: str) -> bool:
    return texts.is_approved(language_of(language))


def when_text(language: str, starts_at: datetime) -> str:
    """One time, the same words the confirmation uses."""
    return texts.when_text(language, starts_at)


def render(kind: Kind, language: str, *, starts_at: datetime | None = None, slots: list[datetime] | None = None) -> str:
    language = language_of(language)
    template = TEMPLATES[language][kind]
    when = when_text(language, starts_at) if starts_at is not None else ""
    lines = "\n".join(f"{n}) {when_text(language, at)}" for n, at in enumerate(slots or [], start=1))
    return template.format(when=when, list=lines)
