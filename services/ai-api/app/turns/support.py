"""The owner wants STACK19's own support: a mail, a call or a meeting with us, or the app itself is broken (25 Dec 2026: "I want to mail to support team" was answered with an offer to write the mail, and "my app is not
working, schedule a Google Meet" with "there is nothing to show for that yet"). One fixed answer that says where to write; decided on the words alone, no model call, nothing is sent and nothing is promised.

Both ways in use it: the written chat (`app/turns/service.py`) and Talk live (`app/browser_voice/session.py`, which sends such a turn through the written chat's path). A customer's phone call never does.

CLOSED on purpose (two reviews, 25 Dec 2026). First a few whole PHRASES are read as one word each: a request that reaches the support team ("mail to support team"), and the app's fault ("the app is not working"). Then every
word that is left must be in a small list of harmless words. A name, a company, a thing of the shop, an hour, a later day, a "not", "set", "when", a bare "call" or "support": any of them means it is not this, and the
turn goes on as before. Missing a request for support costs little; taking the shop's own work for one means that work is not done. So when in doubt, do not add a word.
The te / hi / kn sentences and word lists are DRAFTS: no native speaker has read them. The names of the screen and the button are the app's own (apps/web/i18n/strings/app.json `help.title`, `help.req.card.t`;
tests/test_support_answer.py fails when they differ)."""

from __future__ import annotations

import re
import unicodedata
import uuid
from typing import Any

from app.assistant.language import Language
from app.turns.intent import normalise

HELP_LABEL: dict[str, str] = {"en": "Help", "te": "సహాయం", "hi": "मदद", "kn": "ಸಹಾಯ"}
ASK_LABEL: dict[str, str] = {"en": "Ask us a question", "te": "మమ్మల్ని ఒక ప్రశ్న అడగండి", "hi": "हमसे कोई सवाल पूछें", "kn": "ನಮ್ಮನ್ನು ಒಂದು ಪ್ರಶ್ನೆ ಕೇಳಿ"}

# {mail} is the support address of this installation (MAIL_REPLY_TO), never written here: apps/web/lib/site/business.test.ts refuses that. In SUPPORT_WHERE it stands in the last sentence, which is left out without an address
# the Owner and an Admin, while the Help page takes questions
SUPPORT_WHERE: dict[str, str] = {
    "en": 'I can\'t send mail to Stack19 support from here, but you can write to them yourself. Open "Help" in the app, press "Ask us a question" and write what is wrong. Or write to {mail}.',
    "te": 'Stack19 సపోర్ట్‌కి నేను ఇక్కడి నుంచి మెయిల్ పంపలేను, కానీ మీరే రాయొచ్చు. యాప్‌లో "సహాయం" తెరిచి, "మమ్మల్ని ఒక ప్రశ్న అడగండి" నొక్కి, సమస్య ఏంటో రాయండి. లేదా {mail} కి మెయిల్ చేయండి.',
    "hi": 'यहाँ से Stack19 सपोर्ट को मेल भेजना मेरे लिए मुमकिन नहीं है, लेकिन आप खुद लिख सकते हैं। ऐप में "मदद" खोलिए, "हमसे कोई सवाल पूछें" दबाइए और लिखिए कि क्या दिक्कत है। या {mail} पर मेल कीजिए।',
    "kn": 'ಇಲ್ಲಿಂದ Stack19 ಸಪೋರ್ಟ್‌ಗೆ ಮೇಲ್ ಕಳುಹಿಸಲು ನನ್ನಿಂದ ಆಗುವುದಿಲ್ಲ, ಆದರೆ ನೀವೇ ಬರೆಯಬಹುದು. ಆ್ಯಪ್‌ನಲ್ಲಿ "ಸಹಾಯ" ತೆರೆಯಿರಿ, "ನಮ್ಮನ್ನು ಒಂದು ಪ್ರಶ್ನೆ ಕೇಳಿ" ಒತ್ತಿ, ಏನು ಸಮಸ್ಯೆ ಎಂದು ಬರೆಯಿರಿ. ಅಥವಾ {mail} ಗೆ ಮೇಲ್ ಮಾಡಿ.',
}
# everybody else (the button is not shown to Sales and Viewers), and an installation with HELP_TICKETS=off
SUPPORT_MAIL_ONLY: dict[str, str] = {
    "en": "I can't send mail to Stack19 support from here, but you can write to them yourself. Write to {mail} and say what is wrong.",
    "te": "Stack19 సపోర్ట్‌కి నేను ఇక్కడి నుంచి మెయిల్ పంపలేను, కానీ మీరే రాయొచ్చు. {mail} కి మెయిల్ చేసి, సమస్య ఏంటో రాయండి.",
    "hi": "यहाँ से Stack19 सपोर्ट को मेल भेजना मेरे लिए मुमकिन नहीं है, लेकिन आप खुद लिख सकते हैं। {mail} पर मेल कीजिए और लिखिए कि क्या दिक्कत है।",
    "kn": "ಇಲ್ಲಿಂದ Stack19 ಸಪೋರ್ಟ್‌ಗೆ ಮೇಲ್ ಕಳುಹಿಸಲು ನನ್ನಿಂದ ಆಗುವುದಿಲ್ಲ, ಆದರೆ ನೀವೇ ಬರೆಯಬಹುದು. {mail} ಗೆ ಮೇಲ್ ಮಾಡಿ, ಏನು ಸಮಸ್ಯೆ ಎಂದು ಬರೆಯಿರಿ.",
}
# added when a call or a meeting was asked for: no call is promised, only that it can be asked for
SUPPORT_NO_MEETING: dict[str, str] = {
    "en": "I can't book a call or a meeting, but you can write there that you want a call.",
    "te": "కాల్ లేదా మీటింగ్ నేను బుక్ చేయలేను, కానీ మీకు కాల్ కావాలని అందులో రాయొచ్చు.",
    "hi": "कॉल या मीटिंग बुक करना मेरे लिए मुमकिन नहीं है, लेकिन आप उसमें लिख सकते हैं कि आपको कॉल चाहिए।",
    "kn": "ಕಾಲ್ ಅಥವಾ ಮೀಟಿಂಗ್ ಬುಕ್ ಮಾಡಲು ನನ್ನಿಂದ ಆಗುವುದಿಲ್ಲ, ಆದರೆ ನಿಮಗೆ ಕಾಲ್ ಬೇಕು ಎಂದು ಅದರಲ್ಲಿ ಬರೆಯಬಹುದು.",
}

_US, _ASKS, _CALLS, _FAULT, _TROUBLE, _MEETING = "zzsupport", "zzasks", "zzcalls", "zzfault", "zztrouble", "zzmeeting"
_BE_TE, _BE_HI, _BE_KN = r"(?![\u0C00-\u0C7F])", r"(?![\u0900-\u097F])", r"(?![\u0C80-\u0CFF])"
_AT_TE, _AT_HI, _AT_KN = r"(?<![\u0C00-\u0C7F])", r"(?<![\u0900-\u097F])", r"(?<![\u0C80-\u0CFF])"
_TEAM_TE = rf"{_AT_TE}(?:(?:మీ |stack19 )?సపోర్ట్(?: టీ(?:మ్|ం))?|(?:మీ|stack19) టీ(?:మ్|ం))"
_TEAM_HI = rf"{_AT_HI}(?:(?:आपकी |stack19 (?:की )?)?सपोर्ट(?: टीम)?|(?:आपकी|stack19)(?: की)? टीम)"
_TEAM_KN = rf"{_AT_KN}(?:(?:ನಿಮ್ಮ |stack19 )?ಸಪೋರ್ಟ್(?: ಟೀ(?:ಮ್|ಂ))?|(?:ನಿಮ್ಮ|stack19) ಟೀ(?:ಮ್|ಂ))"
_DO_TE = r"(?:చేయాలి|చెయ్యాలి|చేయండి|చెయ్యండి)"
_DO_HI = r"(?:करना है|करनी है|करना चाहता हूँ|करना चाहता हूं|करना चाहती हूँ|करना चाहती हूं|करो|करें|कीजिए)"
_DO_KN = r"(?:ಮಾಡಬೇಕು|ಮಾಡಿ)"
_APP_EN = r"(?:\b(?:my|the|this|your|stack19) (?:stack19 )?(?:app|application)|^app|(?<=[.!?,] )app|\bstack19)"

# read in this order; each becomes one word. "support" that is left over (a support call, the support number, my support) is no known word
_PHRASES: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(unicodedata.normalize("NFC", pattern)), word)
    for pattern, word in (
        (r"\bsupport@stack19\.[a-z]+\b", _US),
        (r"\bstack\s*-?\s*(?:19|nineteen)\b(?:'s)?|స్టాక్\s*19|स्टैक\s*19|ಸ್ಟ್ಯಾಕ್\s*19", " stack19 "),
        (r"\s+", " "),
        # English: the team, then what reaches it
        (r"\b(?:(?:the |your |the stack19 |stack19 )?support team|(?:the )?(?:stack19 )?support|(?:your|(?:the )?stack19) team)\b", _US),
        (r"\b(contact|call|mail to|e-?mail to|e-?mail|mail|write to|talk to|speak to|speak with|call with|meeting with) (?:the )?stack19\b", rf"\1 {_US}"),
        (rf"^(?:(?:hi|hello|please) )?what(?:'s| is) {_US} (?:e-?mail|mail|e-?mail address|mail address|number|phone number|contact number)(?= ?\??$)", _ASKS),
        (rf"\b(?:call|phone|(?:talk|speak) (?:to|with)|(?:a |quick |phone |video )*(?:call|meeting) with|(?:google ?|g-?)?meet with) {_US}(?! (?:call|mail|e-?mail|message|meeting|number)\b)", _CALLS),
        (rf"\b(?:contact|reach|reach out to|connect me (?:to|with)|tell|(?:e-?mail|mail|message)(?: to)?|write to|(?:write|send) (?:a |an )?(?:e-?mail|mail|message) to|(?:i|we) (?:need|want)) {_US}(?! (?:call|mail|e-?mail|message|meeting|number)\b)", _ASKS),
        (r"\b(?:google ?|g-?)meet\b|\bmeeting\b|\bcall (?:me|us)\b|\b(?:we|you) can call\b|\ba (?:quick |phone |video )?call\b", _MEETING),
        # English: the app and its fault, always together
        (
            rf"{_APP_EN} (?:(?:is|has|just|still|also|keeps|suddenly|completely) ){{0,3}}(?:(?:not|isn't|won't|doesn't|stopped) (?:working|work|opening|open|loading|load|responding|respond|starting|start)(?: properly)?"
            r"|crashed|crashes|crashing|hangs|hanging|hung|down|broken|stuck|frozen|freezing|(?:has|got|gives|giving|shows|showing) (?:me )?(?:an?|some) (?:issues?|problems?|errors?|bugs?))\b", _FAULT,
        ),
        (r"\b(?:issues?|problems?|errors?|bugs?|trouble) (?:in|with) (?:the|my|this|your) (?:stack19 )?(?:app|application)\b", _FAULT),
        # Telugu, Hindi, Kannada: the team WITH its "to / with" ending, then what is to be done
        (rf"{_TEAM_TE}(?:కి|కు|తో) (?:(?:కాల్|ఫోన్) {_DO_TE}|మాట్లాడాలి){_BE_TE}", _CALLS),
        (rf"{_TEAM_TE}(?:కి|కు) (?:(?:మెయిల్|ఇమెయిల్|ఈమెయిల్) (?:{_DO_TE}|పంపాలి)|రాయాలి){_BE_TE}|{_TEAM_TE}ని (?:కాంటాక్ట్ {_DO_TE}|సంప్రదించాలి){_BE_TE}|{_AT_TE}సపోర్ట్ కావాలి{_BE_TE}", _ASKS),
        (rf"{_TEAM_HI} (?:को|से) (?:(?:कॉल|फोन|फ़ोन) {_DO_HI}|बात {_DO_HI}){_BE_HI}", _CALLS),
        (rf"{_TEAM_HI} (?:को|से) (?:(?:मेल|ईमेल|संपर्क|सम्पर्क) {_DO_HI}|लिखना है){_BE_HI}|{_AT_HI}सपोर्ट चाहिए{_BE_HI}", _ASKS),
        (rf"{_TEAM_KN}(?:ಗೆ| ಜೊತೆ|ಜೊತೆ) (?:(?:ಕಾಲ್|ಕರೆ|ಫೋನ್) {_DO_KN}|ಮಾತನಾಡಬೇಕು|ಮಾತಾಡಬೇಕು){_BE_KN}", _CALLS),
        (rf"{_TEAM_KN}ಗೆ (?:(?:ಮೇಲ್|ಇಮೇಲ್) {_DO_KN}|ಬರೆಯಬೇಕು){_BE_KN}|{_AT_KN}ಸಪೋರ್ಟ್ ಬೇಕು{_BE_KN}", _ASKS),
        (rf"(?:{_AT_TE}(?:గూగుల్ మీట్|మీటింగ్) కావాలి{_BE_TE}|{_AT_HI}(?:गूगल मीट|मीटिंग) चाहिए{_BE_HI}|{_AT_KN}(?:ಗೂಗಲ್ ಮೀಟ್|ಮೀಟಿಂಗ್) ಬೇಕು{_BE_KN})", _MEETING),
        # the fault and the trouble (they count only beside the word for the app)
        (rf"{_AT_TE}(?:పని ?(?:చేయడం|చెయ్యడం) లేదు|పని ?(?:చేయట్లేదు|చెయ్యట్లేదు)|(?:ఓపెన్|లోడ్) (?:(?:అవ్వడం|అవడం|కావడం) లేదు|అవ్వట్లేదు|కావట్లేదు)|(?:క్రాష్|హ్యాంగ్) (?:అవుతోంది|అవుతుంది)|ఆగిపోయింది|ఆగిపోతోంది){_BE_TE}", _TROUBLE),
        (rf"{_AT_TE}(?:సమస్య|ప్రాబ్లమ్|ప్రాబ్లం|ఎర్రర్) (?:ఉంది|వస్తోంది){_BE_TE}", _TROUBLE),
        (rf"{_AT_HI}(?:काम (?:ही )?नहीं कर (?:रहा|रही)|नहीं (?:चल|खुल) (?:रहा|रही)|(?:चल|खुल) (?:ही )?नहीं (?:रहा|रही)|(?:बंद|क्रैश|हैंग) हो (?:गया|जाता|रहा)|अटक (?:गया|जाता|रहा))(?: है)?{_BE_HI}", _TROUBLE),
        (rf"{_AT_HI}(?:दिक्कत|दिक़्क़त|समस्या|प्रॉब्लम|एरर) (?:आ (?:रही|रहा) )?है{_BE_HI}", _TROUBLE),
        (rf"{_AT_KN}(?:ಕೆಲಸ (?:ಮಾಡುತ್ತಿಲ್ಲ|ಮಾಡ್ತಿಲ್ಲ|ಮಾಡ್ತಾ ಇಲ್ಲ|ಮಾಡುತ್ತಾ ಇಲ್ಲ)|(?:ಓಪನ್|ಲೋಡ್) (?:ಆಗುತ್ತಿಲ್ಲ|ಆಗ್ತಿಲ್ಲ|ಆಗ್ತಾ ಇಲ್ಲ)|(?:ಕ್ರ್ಯಾಶ್|ಹ್ಯಾಂಗ್) (?:ಆಗುತ್ತಿದೆ|ಆಗ್ತಿದೆ)){_BE_KN}", _TROUBLE),
        (rf"{_AT_KN}(?:ಸಮಸ್ಯೆ|ತೊಂದರೆ|ಪ್ರಾಬ್ಲಮ್|ಎರರ್) (?:ಇದೆ|ಬರುತ್ತಿದೆ|ಬರ್ತಿದೆ){_BE_KN}", _TROUBLE),
    )
)


def _set(words: str) -> frozenset[str]:
    return frozenset(normalise(words).split())


_APP_INDIAN = _set("app యాప్ యాప్లో ऐप एप ऐप्प ಆ್ಯಪ್ ಆಪ್ ಆ್ಯಪ್ನಲ್ಲಿ ಆಪ್ನಲ್ಲಿ")
# the closed list: words that can stand for nobody and ask for nothing by themselves
_KNOWN = _APP_INDIAN | _set(
    f"{_ASKS} {_CALLS} {_FAULT} {_TROUBLE} {_MEETING} "
    "i i'm we my you a an the this that it is do have got can could would like want need to with about and or so but because since how why there something some just also again still please pls kindly hi hello hey ok okay "
    "yes thanks uh um schedule book arrange sort out solve fix resolve help me us issue issues problem problems error today yesterday now morning "
    "నేను నాకు నా మేము మాకు మీ ఒక ఈ ఏదో ఎందుకు ఎలా ఈరోజు రోజు నిన్న నిన్నటి నుంచి నుండి ఇప్పుడు ఉదయం పొద్దున దయచేసి ప్లీజ్ హలో నమస్తే సరే అందుకే కానీ మళ్ళీ మళ్లీ సహాయం "
    "मैं मुझे मेरा मेरे हम हमें एक यह ये इस कुछ कोई क्यों कैसे में से और इसलिए लेकिन आज अभी सुबह कृपया प्लीज प्लीज़ हेलो हैलो नमस्ते मदद "
    "ನಾನು ನನಗೆ ನನ್ನ ನಾವು ನಮಗೆ ಒಂದು ಈ ಏನೋ ಯಾಕೆ ಹೇಗೆ ಇಂದು ಇವತ್ತು ನಿನ್ನೆ ನಿನ್ನೆಯಿಂದ ಈಗ ಬೆಳಿಗ್ಗೆ ಬೆಳಿಗ್ಗೆಯಿಂದ ದಯವಿಟ್ಟು ಪ್ಲೀಸ್ ಹಲೋ ನಮಸ್ಕಾರ ಸರಿ ಹಾಗಾಗಿ ಆದರೆ ಮತ್ತೆ ಸಹಾಯ"
)
_LAST_SENTENCE = re.compile(r"(?<=[.।]) [^.।]*\{mail\}.*$")
_CUT = re.compile(r"[\s,;.!?()\"“”‘।/…-]+")


def _read(text: str) -> frozenset[str]:
    """The words of the sentence, each phrase as one word."""
    norm = normalise(text or "").replace("’", "'")
    for pattern, word in _PHRASES:
        norm = pattern.sub(word, norm).strip()
    return frozenset(w for w in _CUT.split(norm) if w)


def is_support_request(text: str) -> bool:
    """Does the owner ask for Stack19's own support, or say that the app itself is broken? Words only; False as soon as one word is not in the closed list."""
    said = _read(text)
    if not said <= _KNOWN:
        return False
    return bool(said & {_ASKS, _CALLS, _FAULT}) or (_TROUBLE in said and bool(said & _APP_INDIAN))


def wants_meeting(text: str) -> bool:
    """A call or a meeting was asked for (only read after `is_support_request`)."""
    return bool(_read(text) & {_CALLS, _MEETING})


def support_words(text: str, language: Language, *, help_page: bool, mail: str | None) -> str | None:
    """The fixed answer. `help_page`: this person can write to us on the Help page (Owner or Admin, and the page takes questions); else only the address `mail`. A language without its own words gets the English ones.
    None: neither the page nor an address, so there is nowhere to send them."""
    lang = language if language in SUPPORT_WHERE else "en"
    if help_page:
        where = SUPPORT_WHERE[lang]
        where = where.replace("{mail}", mail) if mail else _LAST_SENTENCE.sub("", where)
    elif mail:
        where = SUPPORT_MAIL_ONLY[lang].replace("{mail}", mail)
    else:
        return None
    return f"{where} {SUPPORT_NO_MEETING[lang]}" if wants_meeting(text) else where


def help_card(language: Language) -> dict[str, Any]:
    """The link to the Help page: the chat's own "done by a person, on its screen" card."""
    lang = language if language in HELP_LABEL else "en"
    return {"kind": "cant_do", "id": str(uuid.uuid4()), "reason": "screen_only", "what": ASK_LABEL[lang], "screen": {"label": HELP_LABEL[lang], "href": "/help"}}
