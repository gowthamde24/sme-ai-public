"""The owner wants STACK19's own support: a mail, a call or a meeting with us, or the app itself is broken (25 Dec 2026: "I want to mail to support team" was answered with an offer to write the mail, and "my app is not
working, schedule a Google Meet" with "there is nothing to show for that yet"). One fixed answer that says where to write; decided on the words alone, no model call, nothing is sent and nothing is promised.

Both ways in use it: the written chat (`app/turns/service.py`) and Talk live (`app/browser_voice/session.py`, which sends such a turn through the written chat's path). A customer's phone call never does.

NARROW on purpose: when a customer, a member of staff or a named person is in the sentence, or another company's app or helpline, it is not this and the turn goes on as before.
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

_BRAND = r"(?:stack\s*-?\s*(?:19|nineteen)|స్టాక్\s*19|स्टैक\s*19|ಸ್ಟ್ಯಾಕ್\s*19)"

# ---- who else the sentence may be about: then it is never ours -----------------------------------------------------------------------------------------
# "customer care / support" is a helpline, not a customer
_HELPLINE = re.compile(r"customer\s+(?:care|support|service)|కస్టమర్\s*(?:కేర్|సపోర్ట్)|कस्टमर\s*(?:केयर|सपोर्ट)|ಕಸ್ಟಮರ್\s*(?:ಕೇರ್|ಸಪೋರ್ಟ್)")
_PERSON = re.compile(
    r"\b(?:customers?|clients?|buyers?|suppliers?|vendors?|dealers?|patients?|parents?|guests?|staff|employees?|workers?|him|her|them|his|their|customerlu|grahak\w*)\b"
    r"|కస్టమర్|వినియోగదారు|క్లయింట్|సప్లయర్|స్టాఫ్|విద్యార్థ|పేషెంట్|వాళ్ళ|వాళ్ల|అతని|ఆమె"
    r"|ग्राहक|कस्टमर|क्लाइंट|सप्लायर|स्टाफ|छात्र|मरीज|उसको|उसे|उनको|उन्हें"
    r"|ಗ್ರಾಹಕ|ಕಸ್ಟಮರ್|ಕ್ಲೈಂಟ್|ಸಪ್ಲೈಯರ್|ಸಿಬ್ಬಂದಿ|ವಿದ್ಯಾರ್ಥಿ|ಅವನಿಗೆ|ಅವಳಿಗೆ|ಅವರಿಗೆ|ಅವರನ್ನು"
)
# a capitalised word inside the sentence is somebody's or something's name, except these
_NAME = re.compile(r"(?<!^)(?<![.!?]\s)\b[A-Z][a-z]{2,}\b")
_NOT_NAMES = frozenset(
    "Google Meet Zoom Stack Support Team Help Helpdesk Desk App Application Customer Care Service Technical Tech Email Mail Contact Call Video Meeting Please The And But Also Because Since When Can Could How What "
    "Today Tomorrow Yesterday Monday Tuesday Wednesday Thursday Friday Saturday Sunday Android Chrome Billing Settings Calls Leads Reports".split()
)
_OURS = rf"(?:the |your |{_BRAND}(?:'?s)? |customer |technical |tech )*(?:support|help ?desk|customer care|customer service|{_BRAND}|your team)"
_TO_SOMEBODY = (
    # "a pupil says the app is not working", "somebody told me ...": another person's report (what the app or the screen says is the owner's own)
    re.compile(r"\b(?!it\b|app\b|screen\b|page\b|which\b|that\b)[a-z]+\s+(?:says|said|told|is saying|are saying|say that|complain(?:s|ed)?|is complaining|are complaining)\b"),
    # "ask ravi to contact support", "tell him that the app is not working"
    re.compile(rf"\b(?:ask|tell|remind|inform|let)\s+(?!{_OURS}|me\b|us\b|you\b)\S+(?:\s+\S+)?\s+(?:to|that|know|the app|my app)\b"),
    # "call ravi, the app is not working", "send kalyani: my app is not working"
    re.compile(rf"^(?:(?:please|pls|kindly|can you|could you|now|just|and|i want to|i need to)\s+)*(?:call|phone|ring|message|text|whatsapp|mail|email|send|remind)\s+(?:(?:an? |the )?(?:mail|email|message|text)\s+)?(?:to\s+)?(?!{_OURS}|(?:an? |the )?(?:mail|email|message|text|to)\b|me\b|us\b|you\b|back\b|it\b|when\b|if\b)[^\s,.:]+"),
    re.compile(rf"\b(?:mail|email|message|text|whatsapp|call)\s+(?:to\s+)?(?!{_OURS}|me\b|us\b|you\b)[^\s,.:]+\s+(?:that|saying)\b"),
    # "schedule a call with ravi"
    re.compile(rf"\b(?:meet|meeting|call|appointment|visit)\s+with\s+(?!{_OURS}|me\b|us\b|you\b|someone\b|somebody\b|a person\b)\S+"),
)
# "<somebody> కి / को / ಗೆ": the Indian languages mark who a thing is sent to; ours are the support team, the app and the speaker
_DATIVE_TE = re.compile(r"[\u0C00-\u0C7F]+(?:కి|కు|తో)(?![\u0C00-\u0C7F])")
_DATIVE_KN = re.compile(r"[\u0C80-\u0CFF]+(?:ಗೆ|ಕ್ಕೆ|ಜೊತೆ)(?![\u0C80-\u0CFF])")
_DATIVE_HI = re.compile(r"(\S+)\s+(?:को\b|को(?=\s|$)|से\s+(?:बात|मीटिंग|कॉल))")
_DATIVE_OURS = re.compile(r"సపోర్ట్|టీమ్|కేర్|డెస్క్|యాప్|మెయిల్|సమస్య|स्टैक|सपोर्ट|टीम|केयर|डेस्क|ऐप|एप|ಸಪೋರ್ಟ್|ಟೀಮ್|ಕೇರ್|ಡೆಸ್ಕ್|ಆ್ಯಪ್|ಆಪ್|ಸಮಸ್ಯೆ|support|team|19")
_DATIVE_PLAIN = frozenset("నాకు మాకు మీకు మీతో ఎందుకు వరకు దీనికి దానికి అందుకు మళ్లీకి ನನಗೆ ನಮಗೆ ನಿಮಗೆ ಹೇಗೆ ಬಗ್ಗೆ ಬೆಳಿಗ್ಗೆ ಬೆಳಗ್ಗೆ ಹೀಗೆ ಹಾಗೆ ಯಾಕೆ ಅದಕ್ಕೆ ಇದಕ್ಕೆ ಜೊತೆ ನಿಮ್ಮಜೊತೆ आप हम मुझ मुझे इस किस सुबह शाम रात".split())


def _about_somebody_else(text: str, norm: str) -> bool:
    if _PERSON.search(_HELPLINE.sub(" ", norm)) or any(p.search(norm) for p in _TO_SOMEBODY):
        return True
    if any(name not in _NOT_NAMES for name in _NAME.findall(text)):
        return True
    to = [*_DATIVE_TE.findall(norm), *_DATIVE_KN.findall(norm), *_DATIVE_HI.findall(norm)]
    return any(w not in _DATIVE_PLAIN and not _DATIVE_OURS.search(w) for w in to)


# ---- the support team --------------------------------------------------------------------------------------------------------------------------------------
# only these words may stand between "contact / mail / call ..." and "support": "call airtel customer care" is another company's
_FILL = rf"(?:(?:to|the|your|with|a|an|on|and|from|of|at|in|for|by|this|app|app's|mail|email|e-mail|message|call|meeting|meet|google|zoom|video|quick|complaint|ticket|request|someone|somebody|person|technical|tech|customer|{_BRAND}(?:'?s)?)\s+){{0,7}}"
_REACH = r"(?:e-?mail|mail|write|contact|reach(?: out)?|call|phone|ring|talk|speak|message|text|whatsapp|connect(?: me)?|get in touch|meet|meeting|complain|complaint|raise|tell|inform|ask|chat|schedule|book|arrange|set up|send|draft)"
_SUPPORT_NOUN = (
    r"(?:support team|support desk|help ?desk|customer (?:care|support|service)|(?:technical|tech|app) support|your team"
    r"|support(?!\s+(?:my|our|his|her|the|a|an|this|that|their|your|local|small|staff|agent|executive|group|person|job|for my|for our)\b))"
)
_SUPPORT_EN = (
    re.compile(rf"\b{_REACH}\s+{_FILL}{_SUPPORT_NOUN}\b"),
    re.compile(rf"\b(?:contact|reach(?: out to)?|call|phone|e-?mail|mail|e?mail to|write to|talk to|speak (?:to|with)|message|complain to|(?:call|meeting|meet) with)\s+(?:the\s+)?{_BRAND}\b"),
    re.compile(rf"\b{_BRAND}(?:'?s)?\s+(?:support|help ?line|help ?desk|customer (?:care|support|service)|team|contact|phone|e-?mail|mail)\b"),
    re.compile(r"(?<!our )(?<!my )(?<!their )\bsupport(?: team)?(?:'?s)? (?:e-?mail|mail|phone|contact|number|ticket)\b"),
    re.compile(r"\b(?:need|want)\s+(?:the |your |some )?(?:technical|tech|customer) support\b(?!\s+(?:agent|staff|person|executive|job|team|for (?:my|our)))"),
    re.compile(re.escape(SUPPORT_EMAIL)),
)
_OWN_SUPPORT = re.compile(r"\b(?:my|our) (?:own )?(?:shop'?s? |store'?s? )?(?:support|customer (?:care|support|service)|help ?desk)\b|(?:మా|నా|మన)\s+(?:సపోర్ట్|కస్టమర్)|(?:मेरी|मेरे|हमारी|हमारे|अपनी|अपने)\s+(?:सपोर्ट|कस्टमर)|(?:ನಮ್ಮ|ನನ್ನ)\s+(?:ಸಪೋರ್ಟ್|ಕಸ್ಟಮರ್)")
# a question about what already happened reads the records: "did anyone call support?"
_ABOUT_THE_PAST = re.compile(r"^(?:so |and |ok |okay )?(?:did|has|have you|which|how many|how often|when (?:did|was)|show|list|why|who (?!can i|do i|should i|to\b))")

_NEAR = r"[^.!?।\n]{0,45}?"
_SUPPORT_TE = r"(?:సపోర్ట్|సపోర్టు|కస్టమర్\s*కేర్|హెల్ప్\s*డెస్క్|\bsupport\b|" + _BRAND + r"\s*(?:టీమ్|టీం|team))"
_REACH_TE = r"(?:మెయిల్|ఇమెయిల్|ఈమెయిల్|మాట్లాడ|సంప్రదించ|కాల్|ఫోన్|కాంటాక్ట్|మీటింగ్|రాయాలి|రాయండి|రాయొచ్చ|కనెక్ట్|ఫిర్యాదు|కంప్లైంట్|నంబర్|నెంబర్|\be?mail\b|\bcall\b|\bcontact\b|\bmeeting\b)"
_SUPPORT_HI = r"(?:सपोर्ट|कस्टमर\s*केयर|हेल्प\s*डेस्क|\bsupport\b|" + _BRAND + r"\s*(?:की\s+)?(?:टीम|team))"
_REACH_HI = r"(?:मेल|ईमेल|बात\s+कर|संपर्क|सम्पर्क|कॉन्टैक्ट|कांटैक्ट|कॉल|फोन|फ़ोन|मीटिंग|लिखना|लिखूँ|लिखूं|शिकायत|नंबर|\be?mail\b|\bcall\b|\bcontact\b|\bmeeting\b)"
_SUPPORT_KN = r"(?:ಸಪೋರ್ಟ್|ಕಸ್ಟಮರ್\s*ಕೇರ್|ಹೆಲ್ಪ್\s*ಡೆಸ್ಕ್|\bsupport\b|" + _BRAND + r"\s*(?:ಟೀಮ್|ಟೀಂ|team))"
_REACH_KN = r"(?:ಮೇಲ್|ಇಮೇಲ್|ಮಾತನಾಡ|ಮಾತಾಡ|ಸಂಪರ್ಕ|ಕಾಲ್|ಕರೆ|ಫೋನ್|ಕಾಂಟ್ಯಾಕ್ಟ್|ಮೀಟಿಂಗ್|ಬರೆಯ|ದೂರು|ನಂಬರ್|\be?mail\b|\bcall\b|\bcontact\b|\bmeeting\b)"
_SUPPORT_INDIAN = tuple(re.compile(rf"{who}{_NEAR}{how}|{how}{_NEAR}{who}") for who, how in ((_SUPPORT_TE, _REACH_TE), (_SUPPORT_HI, _REACH_HI), (_SUPPORT_KN, _REACH_KN)))
# the same said in Latin letters ("support team ki mail cheyali", "support ko call karna hai", "support ge mail madbeku")
_SUPPORT_ROMAN = re.compile(rf"\bsupport(?: team)?\s+(?:ki|ku|tho|ko|se|ge|jote)\s+{_NEAR}(?:mail|call|contact|meeting|matlad|maatlad|baat|maat|mathad)")

# ---- the app is broken --------------------------------------------------------------------------------------------------------------------------------------
_OTHER_APP = re.compile(
    r"(?:whats ?app|instagram|facebook|youtube|gpay|google pay|phone ?pe|paytm|bank(?:ing)?|payment|upi|tally|వాట్సాప్|పేమెంట్|బ్యాంక్|ఫోన్\s*పే|व्हाट्सऐप|व्हाट्सएप|वॉट्सऐप|पेमेंट|बैंक|फोन\s*पे|ವಾಟ್ಸಾಪ್|ಪೇಮೆಂಟ್|ಬ್ಯಾಂಕ್|ಫೋನ್\s*ಪೇ)\s+(?:app|యాప్|ऐप|एप|ಆ್ಯಪ್|ಆಪ್)"
)
_APP_EN = rf"(?:(?:my|the|this|your|our|whole|{_BRAND})(?: (?:{_BRAND}|mobile|whole))? (?:app|application|software)|^app|(?<=[.!?,] )app|{_BRAND})"
_BROKEN_EN = (
    r"(?:(?:is|are|was|has been|just|still|also|keeps?|suddenly|completely)\s+){0,3}"
    r"(?:(?:not|isn'?t|is not|won'?t|doesn'?t|does not|will not|stopped|never)\s+(?:be(?:en)?\s+)?(?:work(?:ing)?|open(?:ing)?|load(?:ing)?|respond(?:ing)?|start(?:ing)?)|crash(?:ed|es|ing)?|hang(?:s|ing)?|hung|down|broken|stuck|froze|frozen|freez(?:es|ing)"
    r"|(?:has|have|got|gives?|giving|shows?|showing)\s+(?:me\s+)?(?:an?|some)\s+(?:issues?|problems?|errors?|bugs?))\b"
)
_BROKEN = (
    re.compile(rf"{_APP_EN}\s+{_BROKEN_EN}"),
    re.compile(rf"\b(?:issues?|problems?|errors?|bugs?|trouble)\s+(?:in|with|on)\s+(?:the|my|this|your|our)\s+(?:{_BRAND} )?(?:app|application|software)\b|\breport (?:a|this) bug\b"),
    re.compile(rf"(?:(?<![\u0C00-\u0C7F])యాప్|అప్లికేషన్|\bapp\b){_NEAR}(?:పని\s*చ\S*(?:\s+లేదు|లేదు)|(?:ఓపెన్|లోడ్)\s+\S*(?:\s+లేదు|లేదు)|తెరుచుకో\S*(?:\s+లేదు|లేదు)|క్రాష్|హ్యాంగ్|ఆగిపో|ఎర్రర్|సమస్య|ప్రాబ్లమ్|ప్రాబ్లం)"),
    re.compile(rf"(?:(?<![\u0900-\u097F])(?:ऐप|एप|ऐप्प)(?![\u0900-\u097F])|एप्लिकेशन|\bapp\b){_NEAR}(?:काम\s+(?:ही\s+)?नहीं|नहीं\s+(?:चल|खुल)|(?:चल|खुल)\s+(?:ही\s+)?नहीं|बंद\s+हो|क्रैश|हैंग|अटक|खराब|ख़राब|एरर|दिक्कत|दिक़्क़त|समस्या|प्रॉब्लम)"),
    re.compile(rf"(?:(?<![\u0C80-\u0CFF])(?:ಆ್ಯಪ್|ಆಪ್|ಅಪ್ಲಿಕೇಶನ್|ಅಪ್ಲಿಕೇಷನ್)|\bapp\b){_NEAR}(?:ಕೆಲಸ\s*ಮಾಡ\S*(?:\s+ಇಲ್ಲ|ಿಲ್ಲ)|(?:ಓಪನ್|ಲೋಡ್)\s+ಆಗ\S*(?:\s+ಇಲ್ಲ|ಿಲ್ಲ)|ತೆರೆಯ\S*(?:\s+ಇಲ್ಲ|ಿಲ್ಲ)|ಕ್ರ್ಯಾಶ್|ಹ್ಯಾಂಗ್|ನಿಂತು\s*ಹೋ|ಸಮಸ್ಯೆ|ತೊಂದರೆ|ಪ್ರಾಬ್ಲಮ್|ಎರರ್)"),
    re.compile(r"\bapp\s+(?:pani\s*che\w*(?:ledu|\s+ledu)|(?:kaam|kam)\s+nahi|nahi\s+(?:chal|khul)|kelasa\s+m\w*(?:illa|\s+illa))"),
)
# words to be written for somebody ("translate: the app is not working") are help with words, not a report
_WORDS_WANTED = re.compile(r"^(?:(?:please|pls|can you|could you|kindly)\s+)*(?:write|draft|compose|translate|rewrite|rephrase|explain)\b|\bhow (?:do|to|can)(?: i| we)? (?:say|write)\b|అనువదించ|अनुवाद|ಅನುವಾದ")

_MEETING = re.compile(
    rf"\b(?:google ?meet|g-?meet|zoom|meeting|video call|call ?back|phone call|call (?:me|us|you)|(?:a|quick) call|(?:can|could) call|talk (?:to|with)|speak (?:to|with)|(?:call|phone|ring)\s+{_OURS})\b"
    r"|మీటింగ్|కాల్(?!్స)|ఫోన్|మాట్లాడ|मीटिंग|कॉल|फोन|फ़ोन|बात\s+कर|ಮೀಟಿಂಗ್|ಕಾಲ್(?!್ಸ)|ಕರೆ|ಫೋನ್|ಮಾತನಾಡ|ಮಾತಾಡ|\bsupport(?: team)?\s+(?:ki|ko|ge)\s+call\b"
)


def is_support_request(text: str) -> bool:
    """Does the owner ask for Stack19's own support, or say that the app itself is broken? Words only; False whenever somebody else is in the sentence."""
    norm = normalise(text or "").replace("’", "'")
    if not norm or _about_somebody_else(text, norm) or _OWN_SUPPORT.search(norm):
        return False
    if not _ABOUT_THE_PAST.match(norm) and (any(p.search(norm) for p in (*_SUPPORT_EN, *_SUPPORT_INDIAN)) or _SUPPORT_ROMAN.search(norm)):
        return True
    return not _OTHER_APP.search(norm) and not _WORDS_WANTED.search(norm) and any(p.search(norm) for p in _BROKEN)


def wants_meeting(text: str) -> bool:
    """A call or a meeting was asked for (only read after `is_support_request`)."""
    return bool(_MEETING.search(normalise(text)))


def support_words(text: str, language: Language, *, help_page: bool) -> str:
    """The fixed answer. `help_page`: this person can write to us on the Help page (Owner or Admin, and the page takes questions); else only the address. A language without its own words gets the English ones."""
    lang = language if language in SUPPORT_WHERE else "en"
    where = (SUPPORT_WHERE if help_page else SUPPORT_MAIL_ONLY)[lang]
    return f"{where} {SUPPORT_NO_MEETING[lang]}" if wants_meeting(text) else where


def help_card(language: Language) -> dict[str, Any]:
    """The link to the Help page: the chat's own "done by a person, on its screen" card."""
    lang = language if language in HELP_LABEL else "en"
    return {"kind": "cant_do", "id": str(uuid.uuid4()), "reason": "screen_only", "what": ASK_LABEL[lang], "screen": {"label": HELP_LABEL[lang], "href": "/help"}}
