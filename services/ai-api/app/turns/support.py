"""The owner wants STACK19's own support: a mail, a call or a meeting with us, or the app itself is broken (25 Dec 2026: "I want to mail to support team" was answered with an offer to write the mail, and "my app is not
working, schedule a Google Meet" with "there is nothing to show for that yet"). One fixed answer that says where to write; decided on the words alone, no model call, nothing is sent and nothing is promised.

Both ways in use it: the written chat (`app/turns/service.py`) and Talk live (`app/browser_voice/session.py`, which sends such a turn through the written chat's path). A customer's phone call never does.

CLOSED on purpose (review of 25 Dec 2026): a sentence is ours only when EVERY word of it is in the small list below. A name, a customer, a company, a thing of the shop, an hour, a reminder: any word that is not in
the list means it is not this, and the turn goes on as before. Missing a request for support costs little; taking the shop's own work for one means that work is not done. So: never add a word that can stand for
somebody else (he, someone, sir, the team, back) or that hands words on (ask, give, say, remind).
The te / hi / kn sentences and word lists are DRAFTS: no native speaker has read them. The names of the screen and the button are the app's own (apps/web/i18n/strings/app.json `help.title`, `help.req.card.t`;
tests/test_support_answer.py fails when they differ)."""

from __future__ import annotations

import re
import uuid
from typing import Any

from app.assistant.language import Language
from app.turns.intent import normalise

SUPPORT_EMAIL = "support@stack19.com"
HELP_LABEL: dict[str, str] = {"en": "Help", "te": "సహాయం", "hi": "मदद", "kn": "ಸಹಾಯ"}
ASK_LABEL: dict[str, str] = {"en": "Ask us a question", "te": "మమ్మల్ని ఒక ప్రశ్న అడగండి", "hi": "हमसे कोई सवाल पूछें", "kn": "ನಮ್ಮನ್ನು ಒಂದು ಪ್ರಶ್ನೆ ಕೇಳಿ"}

# the Owner and an Admin, while the Help page takes questions
SUPPORT_WHERE: dict[str, str] = {
    "en": 'I can\'t send mail to Stack19 support from here, but you can write to them yourself. Open "Help" in the app, press "Ask us a question" and write what is wrong. Or write to support@stack19.com.',
    "te": 'Stack19 సపోర్ట్‌కి నేను ఇక్కడి నుంచి మెయిల్ పంపలేను, కానీ మీరే రాయొచ్చు. యాప్‌లో "సహాయం" తెరిచి, "మమ్మల్ని ఒక ప్రశ్న అడగండి" నొక్కి, సమస్య ఏంటో రాయండి. లేదా support@stack19.com కి మెయిల్ చేయండి.',
    "hi": 'यहाँ से Stack19 सपोर्ट को मेल भेजना मेरे लिए मुमकिन नहीं है, लेकिन आप खुद लिख सकते हैं। ऐप में "मदद" खोलिए, "हमसे कोई सवाल पूछें" दबाइए और लिखिए कि क्या दिक्कत है। या support@stack19.com पर मेल कीजिए।',
    "kn": 'ಇಲ್ಲಿಂದ Stack19 ಸಪೋರ್ಟ್‌ಗೆ ಮೇಲ್ ಕಳುಹಿಸಲು ನನ್ನಿಂದ ಆಗುವುದಿಲ್ಲ, ಆದರೆ ನೀವೇ ಬರೆಯಬಹುದು. ಆ್ಯಪ್‌ನಲ್ಲಿ "ಸಹಾಯ" ತೆರೆಯಿರಿ, "ನಮ್ಮನ್ನು ಒಂದು ಪ್ರಶ್ನೆ ಕೇಳಿ" ಒತ್ತಿ, ಏನು ಸಮಸ್ಯೆ ಎಂದು ಬರೆಯಿರಿ. ಅಥವಾ support@stack19.com ಗೆ ಮೇಲ್ ಮಾಡಿ.',
}
# everybody else (the button is not shown to Sales and Viewers), and an installation with HELP_TICKETS=off
SUPPORT_MAIL_ONLY: dict[str, str] = {
    "en": "I can't send mail to Stack19 support from here, but you can write to them yourself. Write to support@stack19.com and say what is wrong.",
    "te": "Stack19 సపోర్ట్‌కి నేను ఇక్కడి నుంచి మెయిల్ పంపలేను, కానీ మీరే రాయొచ్చు. support@stack19.com కి మెయిల్ చేసి, సమస్య ఏంటో రాయండి.",
    "hi": "यहाँ से Stack19 सपोर्ट को मेल भेजना मेरे लिए मुमकिन नहीं है, लेकिन आप खुद लिख सकते हैं। support@stack19.com पर मेल कीजिए और लिखिए कि क्या दिक्कत है।",
    "kn": "ಇಲ್ಲಿಂದ Stack19 ಸಪೋರ್ಟ್‌ಗೆ ಮೇಲ್ ಕಳುಹಿಸಲು ನನ್ನಿಂದ ಆಗುವುದಿಲ್ಲ, ಆದರೆ ನೀವೇ ಬರೆಯಬಹುದು. support@stack19.com ಗೆ ಮೇಲ್ ಮಾಡಿ, ಏನು ಸಮಸ್ಯೆ ಎಂದು ಬರೆಯಿರಿ.",
}
# added when a call or a meeting was asked for: no call is promised, only that it can be asked for
SUPPORT_NO_MEETING: dict[str, str] = {
    "en": "I can't book a call or a meeting, but you can write there that you want a call.",
    "te": "కాల్ లేదా మీటింగ్ నేను బుక్ చేయలేను, కానీ మీకు కాల్ కావాలని అందులో రాయొచ్చు.",
    "hi": "कॉल या मीटिंग बुक करना मेरे लिए मुमकिन नहीं है, लेकिन आप उसमें लिख सकते हैं कि आपको कॉल चाहिए।",
    "kn": "ಕಾಲ್ ಅಥವಾ ಮೀಟಿಂಗ್ ಬುಕ್ ಮಾಡಲು ನನ್ನಿಂದ ಆಗುವುದಿಲ್ಲ, ಆದರೆ ನಿಮಗೆ ಕಾಲ್ ಬೇಕು ಎಂದು ಅದರಲ್ಲಿ ಬರೆಯಬಹುದು.",
}

_BRAND = re.compile(r"(?:\bstack\s*-?\s*(?:19|nineteen)\b(?:'s)?|స్టాక్\s*19|स्टैक\s*19|ಸ್ಟ್ಯಾಕ್\s*19)")

# ---- phrases that count as one word (after the brand is "stack19"). US = the support team: the only way "team", "tell" and "inform" are known at all
_US = "zzsupport"
_TE_END, _KN_END = r"(?:కి|కు|తో|ని|కే)?(?![\u0C00-\u0C7F])", r"(?:ಗೆ|ಗೇ|ನ|ಅನ್ನು)?(?![\u0C80-\u0CFF])"
_PHRASES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(re.escape(SUPPORT_EMAIL)), _US),
    (_BRAND, " stack19 "),
    (re.compile(r"\s+"), " "),
    (re.compile(r"\b(?:the |your )?(?:stack19 )?(?:technical |tech |app )?support(?: team)?\b"), _US),
    (re.compile(r"\b(?:your|(?:the )?stack19) (?:technical |tech )?team\b"), _US),
    (re.compile(r"\b(contact|call|phone|e-?mail|mail|message|reach|with|(?:write|talk|speak|complain) (?:to|with)) (?:the )?stack19\b"), rf"\1 {_US}"),
    (re.compile(rf"\b(?:tell|inform) {_US}\b"), f"contact {_US}"),
    (re.compile(r"\bcall (me|us) back\b"), r"call \1"),
    (re.compile(r"\b(?:google ?|g-?)meet\b|గూగుల్ మీట్|गूगल मीट|ಗೂಗಲ್ ಮೀಟ್"), "meeting"),
    (re.compile(r"\b(to|can|could|we) meet\b"), r"\1 meeting"),   # ("Meet" alone is also a person's name)
    (re.compile(rf"(?:(?:మీ|stack19) )?(?:టెక్నికల్ )?సపోర్టు?్?(?: టీ(?:మ్|ం))?{_TE_END}|(?:మీ|stack19) టీ(?:మ్|ం){_TE_END}"), f" {_US} "),
    (re.compile(r"(?:(?:आपकी|आपके|stack19)(?: की)? )?(?:टेक्निकल )?सपोर्ट(?: टीम)?(?![\u0900-\u097F])|(?:आपकी|stack19)(?: की)? टीम(?![\u0900-\u097F])"), f" {_US} "),
    (re.compile(rf"(?:(?:ನಿಮ್ಮ|stack19) )?(?:ಟೆಕ್ನಿಕಲ್ )?ಸಪೋರ್ಟ್(?: ಟೀ(?:ಮ್|ಂ))?{_KN_END}|(?:ನಿಮ್ಮ|stack19) ಟೀ(?:ಮ್|ಂ){_KN_END}"), f" {_US} "),
)
_OWN_SUPPORT = re.compile(rf"(?:\b(?:my|our)|మా|నా|మన|मेरी|मेरे|हमारी|हमारे|ನಮ್ಮ|ನನ್ನ) +{_US}")


def _set(words: str) -> frozenset[str]:
    return frozenset(normalise(words).split())


# ---- the closed list ------------------------------------------------------------------------------------------------------------------------------------------
_MEETING = _set("call meeting talk speak zoom కాల్ ఫోన్ మీటింగ్ మాట్లాడాలి మాట్లాడండి మాట్లాడాలనుకుంటున్నాను कॉल फोन फ़ोन मीटिंग बात ಕಾಲ್ ಕರೆ ಫೋನ್ ಮೀಟಿಂಗ್ ಮಾತನಾಡಬೇಕು ಮಾತಾಡಬೇಕು ಮಾತನಾಡಿ")
_HAND_ON = _set("send పంపు పంపండి పంపాలి भेजना भेजो भेजें ಕಳುಹಿಸಿ ಕಳುಹಿಸಬೇಕು")
_WRITE = _HAND_ON | _set("mail email e-mail message text write draft మెయిల్ ఇమెయిల్ ఈమెయిల్ రాయాలి రాయండి मेल ईमेल लिखना लिखूँ लिखूं लिखो लिखें ಮೇಲ್ ಇಮೇಲ್ ಬರೆಯಬೇಕು ಬರೆಯಿರಿ")
_NUMBER = _set("number నంబర్ నెంబర్ नंबर ನಂಬರ್")
_REACH = _MEETING | _WRITE | _NUMBER | _set("contact reach phone connect complain complaint raise ticket సంప్రదించాలి సంప్రదించండి కాంటాక్ట్ కనెక్ట్ ఫిర్యాదు संपर्क सम्पर्क कॉन्टैक्ट शिकायत ಸಂಪರ್ಕ ಸಂಪರ್ಕಿಸಬೇಕು ಸಂಪರ್ಕಿಸಿ ಕಾಂಟ್ಯಾಕ್ಟ್ ದೂರು")
_KNOWN = _REACH | _set(
    f"{_US} stack19 "
    # I, we, you (the assistant) and small words
    "i i'm i've im we we're we've me us my our you your a an the this that it it's is are am was be been do does have has had got get gets getting can can't cannot could would should like want wanted wanna need to in on at with "
    "for from about and or so but because since when what what's how why where there something some any just also again still please pls kindly hi hello hey ok okay yes thanks thank uh um uhh umm hmm actually "
    "schedule book arrange set up out sort solve fix resolve help quick "
    # the app and its fault
    "app apps application software mobile whole issue issues problem problems error errors bug bugs trouble report not isn't won't doesn't didn't don't never stopped keeps keep working work works opening open opens loading load loads "
    "responding respond starting start crash crashed crashes crashing hang hangs hanging hung down broken stuck froze frozen freezing suddenly completely properly correctly giving gives showing shows "
    "today yesterday tomorrow now morning evening afternoon night always "
    # Telugu
    "నేను నాకు నా మేము మాకు మా మీరు మీకు మీ ఒక ఈ ఏదో ఏంటి ఏమిటి ఎలా ఎందుకు ఉంది ఉన్నాయి వచ్చింది వస్తోంది వస్తుంది సమస్య సమస్యలు ప్రాబ్లమ్ ప్రాబ్లం ఇష్యూ ఎర్రర్ చేయాలి చెయ్యాలి చేయండి చెయ్యండి చేయి చెయ్యి "
    "చేయాలనుకుంటున్నాను పెట్టండి పెట్టు పెట్టాలి షెడ్యూల్ బుక్ కావాలి యాప్ యాప్లో అప్లికేషన్ పని చేయడం చెయ్యడం చేయట్లేదు చెయ్యట్లేదు పనిచేయడం పనిచేయట్లేదు పనిచెయ్యట్లేదు లేదు ఓపెన్ లోడ్ అవ్వట్లేదు అవ్వడం అవడం కావడం "
    "కావట్లేదు తెరుచుకోవడం తెరుచుకోవట్లేదు క్రాష్ హ్యాంగ్ అవుతోంది అవుతుంది ఆగిపోయింది ఆగిపోతోంది ఈరోజు రోజు నిన్న నిన్నటి నుంచి నుండి ఇప్పుడు ఉదయం పొద్దున రేపు దయచేసి ప్లీజ్ హలో నమస్తే సరే అందుకే కాబట్టి కానీ మళ్ళీ మళ్లీ సహాయం కి తో లో "
    # Hindi
    "मैं मैंने मुझे मुझको मेरा मेरी मेरे हम हमें हमारा हमारी हमारे आप आपको आपका आपकी आपके एक यह ये इस कुछ कोई क्या कैसे क्यों है हैं था रहा रही रहे हो गया गई जाता जाती आ को से में का की के पर और तो इसलिए लेकिन "
    "दिक्कत दिक़्क़त समस्या प्रॉब्लम एरर इश्यू करना करनी करो करें कीजिए करिए कर चाहता चाहती चाहते चाहिए हूँ हूं शेड्यूल बुक रख रखो रखें रखना दो दीजिए ऐप एप ऐप्प एप्लिकेशन काम नहीं ही चल चलता खुल खुलता बंद क्रैश हैंग अटक "
    "खराब ख़राब लोड ओपन आज कल अभी सुबह बार कृपया प्लीज प्लीज़ हेलो हैलो नमस्ते मदद "
    # Kannada
    "ನಾನು ನನಗೆ ನನ್ನ ನಾವು ನಮಗೆ ನಮ್ಮ ನೀವು ನಿಮ್ಮ ಒಂದು ಈ ಏನೋ ಏನು ಹೇಗೆ ಯಾಕೆ ಇದೆ ಇಲ್ಲ ಬರುತ್ತಿದೆ ಬರ್ತಿದೆ ಬಂದಿದೆ ಸಮಸ್ಯೆ ತೊಂದರೆ ಪ್ರಾಬ್ಲಮ್ ಎರರ್ ಮಾಡಬೇಕು ಮಾಡಿ ಮಾಡು ಇಡಿ ಇಡು ಇಡಬೇಕು ಶೆಡ್ಯೂಲ್ ಬುಕ್ ಬೇಕು "
    "ಆ್ಯಪ್ ಆಪ್ ಆ್ಯಪ್ನಲ್ಲಿ ಆಪ್ನಲ್ಲಿ ಅಪ್ಲಿಕೇಶನ್ ಅಪ್ಲಿಕೇಷನ್ ಕೆಲಸ ಮಾಡುತ್ತಿಲ್ಲ ಮಾಡ್ತಿಲ್ಲ ಮಾಡುತ್ತಾ ಮಾಡ್ತಾ ಓಪನ್ ಲೋಡ್ ಆಗುತ್ತಿಲ್ಲ ಆಗ್ತಿಲ್ಲ ಆಗ್ತಾ ತೆರೆಯುತ್ತಿಲ್ಲ ಕ್ರ್ಯಾಶ್ ಹ್ಯಾಂಗ್ ಆಗುತ್ತಿದೆ ಆಗ್ತಿದೆ ಇಂದು ಇವತ್ತು ನಿನ್ನೆ ನಿನ್ನೆಯಿಂದ ಈಗ "
    "ಬೆಳಿಗ್ಗೆ ಬೆಳಿಗ್ಗೆಯಿಂದ ನಾಳೆ ದಯವಿಟ್ಟು ಪ್ಲೀಸ್ ಹಲೋ ನಮಸ್ಕಾರ ಸರಿ ಹಾಗಾಗಿ ಆದರೆ ಮತ್ತೆ ಸಹಾಯ ಜೊತೆ ಗೆ"
)
_CUT = re.compile(r"[\s,;.!?()\"“”‘।/…-]+")

# ---- the app is broken (read only when every word is known) -----------------------------------------------------------------------------------------------------
_NEAR = r"[^.!?।\n]{0,45}?"
_APP_EN = r"(?:\b(?:my|the|this|your|our|whole|stack19)(?: (?:stack19|mobile|whole))? (?:app|application|software)|^app|(?<=[.!?,] )app|\bstack19)"
_BROKEN = (
    re.compile(
        rf"{_APP_EN}\s+(?:(?:is|has been|has|just|still|also|keeps?|suddenly|completely)\s+){{0,3}}(?:(?:not|isn't|won't|doesn't|stopped|never)\s+(?:work(?:ing)?|open(?:ing)?|load(?:ing)?|respond(?:ing)?|start(?:ing)?)"
        r"|crash(?:ed|es|ing)?|hang(?:s|ing)?|hung|down|broken|stuck|froze|frozen|freezing|(?:has|have|got|gives?|giving|shows?|showing)\s+(?:me\s+)?(?:an?|some)\s+(?:issues?|problems?|errors?|bugs?))\b"
    ),
    re.compile(r"\b(?:issues?|problems?|errors?|bugs?|trouble)\s+(?:in|with|on)\s+(?:the|my|this|your|our)\s+(?:stack19 )?(?:app|application|software)\b|\breport (?:a|this) bug\b"),
    re.compile(rf"(?:యాప్|అప్లికేషన్|\bapp\b){_NEAR}(?:పని\s*చ\S*(?:\s+లేదు|లేదు)|(?:ఓపెన్|లోడ్)\s+\S*(?:\s+లేదు|లేదు)|తెరుచుకో\S*(?:\s+లేదు|లేదు)|క్రాష్|హ్యాంగ్|ఆగిపో|ఎర్రర్|సమస్య|ప్రాబ్లమ్|ప్రాబ్లం)"),
    re.compile(rf"(?:ऐप|एप|एप्लिकेशन|\bapp\b){_NEAR}(?:काम\s+(?:ही\s+)?नहीं|नहीं\s+(?:चल|खुल)|(?:चल|खुल)\s+(?:ही\s+)?नहीं|बंद\s+हो|क्रैश|हैंग|अटक|खराब|ख़राब|एरर|दिक्कत|दिक़्क़त|समस्या|प्रॉब्लम)"),
    re.compile(rf"(?:ಆ್ಯಪ್|ಆಪ್|ಅಪ್ಲಿಕೇಶನ್|ಅಪ್ಲಿಕೇಷನ್|\bapp\b){_NEAR}(?:ಕೆಲಸ\s*ಮಾಡ\S*(?:\s+ಇಲ್ಲ|ಿಲ್ಲ)|(?:ಓಪನ್|ಲೋಡ್)\s+ಆಗ\S*(?:\s+ಇಲ್ಲ|ಿಲ್ಲ)|ತೆರೆಯ\S*ಿಲ್ಲ|ಕ್ರ್ಯಾಶ್|ಹ್ಯಾಂಗ್|ಸಮಸ್ಯೆ|ತೊಂದರೆ|ಪ್ರಾಬ್ಲಮ್|ಎರರ್)"),
)


def _read(text: str) -> tuple[str, frozenset[str]]:
    """The sentence with its phrases as single words, and its words."""
    norm = normalise(text or "").replace("’", "'")
    for pattern, word in _PHRASES:
        norm = pattern.sub(word, norm)
    norm = " ".join(norm.split())
    return norm, frozenset(w.strip("'") for w in _CUT.split(norm) if w.strip("'"))


def is_support_request(text: str) -> bool:
    """Does the owner ask for Stack19's own support, or say that the app itself is broken? Words only; False as soon as one word is not in the closed list (a colon too: what follows it is for somebody)."""
    norm, said = _read(text)
    if not said or ":" in norm or not said <= _KNOWN or _OWN_SUPPORT.search(norm):
        return False
    if said & _NUMBER and said & _HAND_ON:   # "send the support number": to somebody
        return False
    if _US in said:
        if said & _REACH:
            return True
    elif said & _WRITE:   # "send a message that the app is not working": to somebody, nobody said it is us
        return False
    return any(p.search(norm) for p in _BROKEN)


def wants_meeting(text: str) -> bool:
    """A call or a meeting was asked for (only read after `is_support_request`)."""
    return bool(_read(text)[1] & _MEETING)


def support_words(text: str, language: Language, *, help_page: bool) -> str:
    """The fixed answer. `help_page`: this person can write to us on the Help page (Owner or Admin, and the page takes questions); else only the address. A language without its own words gets the English ones."""
    lang = language if language in SUPPORT_WHERE else "en"
    where = (SUPPORT_WHERE if help_page else SUPPORT_MAIL_ONLY)[lang]
    return f"{where} {SUPPORT_NO_MEETING[lang]}" if wants_meeting(text) else where


def help_card(language: Language) -> dict[str, Any]:
    """The link to the Help page: the chat's own "done by a person, on its screen" card."""
    lang = language if language in HELP_LABEL else "en"
    return {"kind": "cant_do", "id": str(uuid.uuid4()), "reason": "screen_only", "what": ASK_LABEL[lang], "screen": {"label": HELP_LABEL[lang], "href": "/help"}}
