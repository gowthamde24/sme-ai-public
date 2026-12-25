"""No promise the assistant cannot keep (owner, 11 Nov 2026, after his brother's test calls: "my team will call you", "I'll note that down", "should they call this number?").

On an OUTBOUND goal call the assistant cannot do anything after the call: nothing is noted, passed on, sent or arranged, no team calls back, no number is shared. So a spoken line that PROMISES such an action is never spoken: it is replaced by one
short true line, and only a closed word (never the text) is logged. This is code, not a request to the model; the prompt says the same (persona.outbound_goal_prompt), and the tests scan every fixed line we ship for the same words.

`find(text)` returns the closed word of the first promise it finds, else None: `callback` (a team / someone / I will call, contact, get back), `note` (I will note / write down / take a note), `pass_on` (I will pass / forward / share / give / send your number, details, message),
`arrange` (I will arrange / book / confirm / make sure). English, Telugu, Hindi and Kannada, as people say them on the phone (English words inside the script are matched too). A question ("should they call this number?") is also caught
as `ask_number`: the assistant does not offer a callback at all."""

# ruff: noqa: E501

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from typing import Any

from app.telephony import tone as tone_mod
from app.text_rules import hindi_spellings

SAFE_EN = "I can't arrange that on this call."
SAFE = {
    "en": {t: SAFE_EN for t in tone_mod.TONES},
    "te": {"respectful": "అది నేను ఈ కాల్ లో చేయలేనండీ.", "friendly": "అది నేను ఈ కాల్ లో చేయలేను.", "casual": "అది నేను ఈ కాల్ లో చేయలేను."},
    "hi": {t: "यह मैं इस कॉल में नहीं कर सकती।" for t in tone_mod.TONES},
    "kn": {t: "ಅದನ್ನು ನಾನು ಈ ಕಾಲ್‌ನಲ್ಲಿ ಮಾಡಲಾಗುವುದಿಲ್ಲ." for t in tone_mod.TONES},
    "ta": {t: "அதை இந்த கால்ல என்னால செய்ய முடியாது." for t in tone_mod.TONES},
    "ml": {t: "അത് ഈ കോളിൽ എനിക്ക് ചെയ്യാൻ കഴിയില്ല." for t in tone_mod.TONES},
    "mr": {t: "ते मी या कॉलमध्ये करू शकत नाही." for t in tone_mod.TONES},
}

_TEAM_EN = r"(?:our|the|my)\s+(?:team|staff|people|colleagues?|manager|owner|sales\s*team)|someone|somebody|a\s+(?:person|colleague|team\s*member)|we|they|he|she"
_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (word, re.compile(rx, re.IGNORECASE | re.DOTALL))
    for word, rx in (
        # ---- English
        ("callback", rf"\b(?:{_TEAM_EN})\b[^.?!]{{0,30}}\b(?:will|shall|'ll|going\s+to|gonna)\b[^.?!]{{0,25}}\b(?:call|ring|contact|reach\s+out|get\s+back|talk\s+to|speak\s+to|message|whatsapp|follow\s*up)\b"),
        ("callback", r"\bI(?:'ll|\s+will|\s+shall)\s+(?:call|ring|contact|get\s+back\s+to|follow\s+up\s+with)\s+you\b"),
        ("note", r"\bI(?:'ll|\s+will|\s+shall|'m\s+going\s+to)\s+(?:make\s+a\s+note|take\s+a\s+note|note|jot|write|put)\b[^.?!]{0,12}\b(?:down|that|it|this|your)\b"),
        ("note", r"\bI(?:'ll|\s+will)\s+note\b"),
        ("pass_on", r"\bI(?:'ll|\s+will|\s+shall)\s+(?:pass|forward|share|give|send|hand|relay|convey|tell|inform|let)\b[^.?!]{0,30}\b(?:number|details|message|request|info|information|them|team|owner|manager)\b"),
        ("arrange", r"\bI(?:'ll|\s+will|\s+shall)\s+(?:arrange|book|schedule|confirm|make\s+sure|take\s+care|organi[sz]e|set\s+up)\b"),
        ("ask_number", r"\b(?:should|shall|can|may|do)\b[^.?!]{0,12}\b(?:they|we|our\s+team|someone)\b[^.?!]{0,25}\b(?:call|contact|reach|ring)\b[^.?!]{0,25}\b(?:you|this\s+number|your\s+number|here)\b"),
        # ---- Telugu (script and the Latin words people mix in)
        ("callback", r"(?:మా\s*(?:టీమ్|team|స్టాఫ్|వాళ్ళు|వాళ్లు|ఓనర్|owner)|team|టీమ్|వాళ్ళు|వాళ్లు|ఎవరైనా)[^.?!]{0,40}(?:call|కాల్|ఫోన్|సంప్రదిస్|మాట్లాడ|మెసేజ్|message)[^.?!]{0,20}(?:చేస్తా|చేస్తారు|చేస్తాం|చేస్తాడు|చేస్తుంది|చేయిస్తా|పెడతా|పెడతారు|చేస్తాను|చేయిస్తాను|మాట్లాడతా|సంప్రదిస్తా)"),
        ("callback", r"(?:తిరిగి|మళ్ళీ|మళ్లీ|call\s*back|కాల్\s*బ్యాక్)[^.?!]{0,25}(?:call|కాల్|ఫోన్)?[^.?!]{0,15}(?:చేస్తా|చేస్తారు|చేస్తాం|చేస్తాను)"),
        ("note", r"(?:note|నోట్|రాసు|రాస్తా|రాసుకు)[^.?!]{0,25}(?:చేసుకుంటా|చేసుకుంటాను|చేసుకుంటాం|చేస్తా|చేస్తాను|పెట్టుకుంటా|పెట్టుకుంటాను|కుంటా|చేసి\s*పెడతా|వేసుకుంటా)"),
        ("pass_on", r"(?:మీ\s*(?:నంబర్|number|నెంబర్|details|డిటైల్స్|పేరు|message|మెసేజ్)|ఆ\s*విషయం|ఈ\s*విషయం|ఈ\s*details)[^.?!]{0,30}(?:(?:ఇస్తా|పంపిస్తా|పంపుతా|చెప్తా|చెబుతా|చెప్పేస్తా)(?:ను|ం|ము)?(?![\u0C00-\u0C7F])|షేర్|share|పాస్|pass|ఫార్వర్డ్|forward)"),   # (1 Dec 2026: not the question forms "చెప్తారా?", "ఇస్తారా?": asking for a name or a number is no promise)
        ("pass_on", r"(?:టీమ్|team|ఓనర్|owner)(?:కి|కు|తో|ke)?[^.?!]{0,25}(?:చెప్తా|చెబుతా|చెప్తాను|చెప్పేస్తా|ఇస్తా|పంపిస్తా|పాస్\s*చేస్తా|తెలియజేస్తా)"),
        ("arrange", r"(?:arrange|book|confirm|ఏర్పాటు|బుక్|కన్ఫర్మ్|confirm)[^.?!]{0,20}(?:చేస్తా|చేయిస్తా|చేసి\s*పెడతా)(?:ను|ం|ము)?(?![\u0C00-\u0C7F])"),   # (1 Dec 2026: not "చేస్తారా?")
        ("ask_number", r"(?:ఈ\s*నంబర్|ఈ\s*number|ఈ\s*నెంబర్|మీ\s*నంబర్)[^.?!]{0,20}(?:కి|కే|లో|కు)?[^.?!]{0,15}(?:call|కాల్|ఫోన్)[^.?!]{0,15}(?:చేయమంటారా|చేయమంటావా|చేయొచ్చా|చేయాలా|చేయమంటారు|చేయనా)"),
        # ---- giving up the goal (owner, 11 Nov 2026: "మీ సౌకర్యం ఎలాగో అలాగే ఉండండి"): not a promise, but a goal call never tells the person to carry on as they please
        ("gives_up", r"(?:మీ\s*సౌకర్యం|మీ\s*ఇష్టం|మీకు\s*ఎలా\s*వీలైతే)[^.?!]{0,20}(?:ఉండండి|చేయండి|ఉండొచ్చు|చేసుకోండి)"),
        ("gives_up", r"\b(?:as\s+you\s+(?:wish|like|please)|whatever\s+(?:is\s+)?(?:convenient|comfortable)|just\s+(?:stay|carry\s+on)\s+as\s+you\s+are|do\s+as\s+you\s+please)\b"),
        # ---- Hindi
        ("callback", r"(?:हमारी\s*टीम|हमारे\s*लोग|टीम|कोई)[^.?!।]{0,30}(?:कॉल|फोन|संपर्क|बात|मैसेज)[^.?!।]{0,15}(?:करेगी|करेंगे|करेगा|करेंगी|करवा\s*दूँगी|करवाऊँगी)"),
        ("note", r"(?:नोट|लिख)[^.?!।]{0,15}(?:कर\s*लूँगी|कर\s*लेती\s*हूँ|कर\s*लूँगा|कर\s*लूंगी|लूँगी|लूंगी|लूँगा)"),
        ("pass_on", r"(?:आपका\s*नंबर|आपकी\s*जानकारी|यह\s*बात|ये\s*बात)[^.?!।]{0,25}(?:दे\s*दूँगी|दे\s*दूंगी|भेज\s*दूँगी|भेज\s*दूंगी|बता\s*दूँगी|बता\s*दूंगी|शेयर)"),
        # ---- Kannada
        ("callback", r"(?:ನಮ್ಮ\s*ಟೀಮ್|ಟೀಮ್|ಯಾರಾದರೂ)[^.?!]{0,30}(?:ಕಾಲ್|ಫೋನ್|ಸಂಪರ್ಕ|ಮಾತಾಡ|ಮೆಸೇಜ್)[^.?!]{0,15}(?:ಮಾಡ್ತಾರೆ|ಮಾಡುತ್ತಾರೆ|ಮಾಡ್ತಾರ|ಮಾಡ್ತೀನಿ|ಮಾಡುತ್ತೇವೆ)"),
        ("note", r"(?:ನೋಟ್|ಬರೆ)[^.?!]{0,15}(?:ಮಾಡ್ಕೊಳ್ತೀನಿ|ಮಾಡಿಕೊಳ್ಳುತ್ತೇನೆ|ಮಾಡ್ಕೋತೀನಿ|ಕೊಳ್ತೀನಿ)"),
        ("pass_on", r"(?:ನಿಮ್ಮ\s*ನಂಬರ್|ನಿಮ್ಮ\s*ವಿವರ)[^.?!]{0,25}(?:ಕೊಡ್ತೀನಿ|ಕೊಡುತ್ತೇನೆ|ಕಳಿಸ್ತೀನಿ|ಶೇರ್)"),
    )
)


def _norm(text: str) -> str:
    return unicodedata.normalize("NFC", text).replace("‌", "").replace("‍", "")


# "I'll ask and tell you", "they will get back to you": what an INCOMING call may say about a question it cannot answer. Saying it creates a to-do for the business (follow_up_owed below).
_ASK_AND_TELL = tuple(re.compile(rx, re.IGNORECASE | re.DOTALL) for rx in (
    r"\b(?:ask|check\s+with|confirm\s+with)\b[^.?!]{0,30}\b(?:and|then)\b[^.?!]{0,20}\b(?:tell|let\s+you\s+know|get\s+back|inform)\b",
    r"\b(?:will|'ll|shall)\b[^.?!]{0,20}\b(?:get\s+back\s+to\s+you|let\s+you\s+know)\b",
    r"(?:అడిగి|కనుక్కుని|తెలుసుకుని|చూసి)\s*(?:మీకు\s*)?(?:చెప్తా|చెబుతా|చెప్తాం|చెబుతాం|చెప్తాను|చెబుతాను|చెప్తారు|చెబుతారు)",
    r"(?:పూछ|पूछ|पता)\s*(?:कर|के)[^.?!।]{0,20}(?:बता|बताऊ|बताएं|बताएँ|बताएंगे)",
    r"(?:ಕೇಳಿ|ತಿಳಿದುಕೊಂಡು)\s*(?:ನಿಮಗೆ\s*)?(?:ಹೇಳ|ತಿಳಿಸ)",
    r"(?:கேட்டு|விசாரித்து)[^.?!]{0,15}(?:சொல்|தெரிவிக்)",
    r"(?:ചോദിച്ച്|ചോദിച്ചിട്ട്|അന്വേഷിച്ച്)[^.?!]{0,15}(?:പറയ|അറിയിക്)",
    r"(?:विचारून)[^.?!।]{0,15}(?:सांग|कळव)",
    # "the team / the owner / somebody will call, tell or get in touch" said ABOUT somebody (the forms the patterns above do not have; kept here so an outbound goal call's own guard is unchanged). § stands for a typed name.
    r"(?:§|\bowner\b)[^.?!]{0,30}(?:\bwill\b|\bshall\b|'ll\b)[^.?!]{0,25}\b(?:call|ring|contact|get\s+back|message|tell|let\s+you\s+know)\b",
    r"(?:§|\b(?:team|owner|someone|somebody|we|they)\b)[^.?!]{0,20}\bcan\s+(?:get\s+back\s+to\s+you|call\s+you(?:\s+back)?)",
    r"(?:§|owner|ఓనర్|गारు)[^.?!]{0,40}(?:call|కాల్|ఫోన్)\s*(?:చేస్తారు|చేస్తుంది|చేస్తాడు)",
    r"(?:§|owner|team|ओनर)[^.?!।]{0,30}(?:कॉल|फोन|call)\s*(?:करेंगे|करेगा|करेगी)",
    r"(?:§|owner|team|ಓನರ್)[^.?!]{0,30}(?:ಕಾಲ್|ಫೋನ್|call)\s*(?:ಮಾಡ್ತಾರೆ|ಮಾಡುತ್ತಾರೆ)",
    r"(?:§|owner|ஓனர்)[^.?!]{0,40}(?:கூப்பிடுவா|கால்\s*பண்ணுவா)",
    r"(?:§|owner|ഓണർ)[^.?!]{0,40}വിളിക്കും",
    r"(?:§|owner|team|ओनर)[^.?!।]{0,40}(?:कॉल|फोन|call)\s*(?:करेल|करतील)",
    r"(?:టీమ్|team|ఓనర్|owner|ఎవరైనా|వాళ్ళు|వాళ్లు|గారు)[^.?!]{0,40}(?:చెప్తారు|చెబుతారు|తెలియజేస్తారు|సంప్రదిస్తారు|సంప్రదిస్తుంది|తిరిగి\s*చేస్తుంది|మాట్లాడతారు|మాట్లాడుతారు)",
    r"(?:टीम|कोई|ओनर|मालिक|owner)[^.?!।]{0,30}(?:बताएगा|बताएगी|बताएंगे|बताएँगे|संपर्क\s*करेगी|संपर्क\s*करेंगे)",
    r"(?:ಟೀಮ್|ಯಾರಾದರೂ|ಓನರ್|owner)[^.?!]{0,30}(?:ತಿಳಿಸುತ್ತಾರೆ|ತಿಳಿಸ್ತಾರೆ|ಹೇಳ್ತಾರೆ|ಹೇಳುತ್ತಾರೆ|ಸಂಪರ್ಕಿಸುತ್ತಾರೆ|ಸಂಪರ್ಕಿಸುತ್ತದೆ|ಮಾಡ್ತಾರೆ|ಮಾಡುತ್ತಾರೆ)",
    r"(?:டீம்|team|ஓனர்|owner|யாராவது|அவங்க)[^.?!]{0,40}(?:கூப்பிடுவா|கூப்பிடுவார்|கால்\s*பண்ணுவா|பேசுவா|சொல்வா|சொல்லுவா|தொடர்பு\s*கொள்)(?![^.?!]{0,12}(?:மாட்ட))",
    r"(?:ടീം|ടീമി|ഓണർ|owner|team|ആരെങ്കിലും|അവർ)[^.?!]{0,40}(?:വിളിക്കും|അറിയിക്കും|പറയും|ബന്ധപ്പെടും)",
    r"(?:टीम|कोणीतरी|ओनर|मालक|owner)[^.?!।]{0,40}(?:(?:कॉल|फोन|संपर्क)\s*(?:करेल|करतील)|कळवेल|कळवतील|सांगतील|सांगेल)",
    # "the team / the owner / <name> will CONFIRM" (1 Dec 2026): the call's own instructions tell the model to say it for a visit, and it opened no item. A promise by somebody, never a question to the caller
    # ("can you confirm?"). Drafts for Kannada, Tamil, Malayalam and Marathi: no native speaker has read them. "§" is the typed name of who follows up.
    r"(?:§|\b(?:team|owner|manager|someone|somebody|we|they)\b)[^.?!,]{0,25}(?:\bwill\b|\bshall\b|'ll\b)[^.?!,]{0,20}\bconfirm\b",
    r"(?:§|team|టీమ్|owner|ఓనర్|గారు|ఎవరైనా|వాళ్ళు|వాళ్లు)[^.?!]{0,40}(?:confirm|కన్ఫర్మ్|కన్‌ఫర్మ్|నిర్ధారణ)\s*(?:చేస్తారు|చేస్తారండీ|చేస్తారండి|చేస్తాం|చేస్తాము|చేస్తుంది|చేస్తాడు|చేసి\s*(?:చెప్తారు|చెబుతారు))",
    r"(?:§|team|टीम|owner|ओनर|मालिक|कोई)[^.?!।]{0,40}(?:confirm|कन्फर्म|कन्फ़र्म|कंफर्म|कंफ़र्म|पक्का)\s*(?:करेगी|करेंगे|करेगा|करेंगी|कर\s*देंगे|कर\s*देगी|कर\s*देगा)",
    r"(?:§|team|ಟೀಮ್|owner|ಓನರ್|ಯಾರಾದರೂ)[^.?!]{0,40}(?:confirm|ಕನ್ಫರ್ಮ್|ಖಚಿತ)\s*(?:ಪಡಿಸ್ತಾರೆ|ಪಡಿಸುತ್ತಾರೆ|ಮಾಡ್ತಾರೆ|ಮಾಡುತ್ತಾರೆ|ಮಾಡುತ್ತೇವೆ|ಮಾಡ್ತೀವಿ)",
    r"(?:§|team|டீம்|owner|ஓனர்|யாராவது|அவங்க)[^.?!]{0,40}(?:confirm|கன்ஃபர்ம்|கன்பர்ம்|உறுதி)\s*(?:பண்ணுவாங்க|பண்ணுவார்|செய்வார்|செய்வாங்க|பண்ணுவோம்|செய்வோம்)",
    r"(?:§|team|ടീം|owner|ഓണർ|ആരെങ്കിലും|അവർ)[^.?!]{0,40}(?:confirm|കൺഫേം|ഉറപ്പ്)\s*(?:ചെയ്യും|വരുത്തും|ആക്കും)",
    r"(?:§|team|टीम|owner|ओनर|मालक|कोणीतरी)[^.?!।]{0,40}(?:confirm|कन्फर्म|निश्चित)\s*(?:करेल|करतील|करू)",
    # "I will ask the owner to call you" and the other everyday ways to say that a call will come (24 Dec 2026: likely lines made no to-do). An offer ("shall I ...?", "... if you like") is none.
    # Used only for incoming calls; a wrong match costs one extra to-do. No native speaker has read them.
    r"\b(?:I|we)(?:'ll|\s+will|'m|\s+am|\s+are|'re)\s+(?:\w+\s+){0,2}(?:ask|asking|tell|telling|have|having|get|getting|request|requesting)\b[^.?!]{0,30}\b(?:call|ring|phone|contact|speak\s+to|talk\s+to)\s+you\b(?![^.?!]*\bif\s+you\b)",
    r"\byou(?:'ll|\s+will)\s+(?:get|receive|have)\s+a\s+(?:call|phone\s+call)\b",
    r"(?:\bwill\b|'ll\b)[^.?!]{0,15}\bgive\s+you\s+a\s+(?:call|ring)\b",
    r"\b(?:I|we)(?:'ll|\s+will)\s+(?:arrange|request|set\s+up|organi[sz]e)\b[^.?!]{0,12}\bcall[\s-]*back\b",
    r"(?:call|కాల్|ఫోన్)\s*(?:చేయిస్తా|చేపిస్తా)(?:ను|ం|ము)?(?![\u0C00-\u0C7F])",
    r"(?:call|కాల్|ఫోన్)\s*(?:చేయమని|చెయ్యమని)\s*(?:[^\s.?!]+\s+){0,2}(?:చెప్తా|చెబుతా|అడుగుతా)(?:ను|ం|ము)?(?![\u0C00-\u0C7F])",
    r"(?:యజమాని|మేనేజర్|manager|బాస్|గారు|వాళ్ళు|వాళ్లు)[^.?!]{0,20}మీకు[^.?!]{0,15}(?:call|కాల్|ఫోన్)\s*చేస్తారు(?![\u0C00-\u0C7F])",
    r"మీకు[^.?!]{0,15}(?:call|కాల్|ఫోన్)\s*వస్తుంది(?![\u0C00-\u0C7F])",
    r"తో\s*మాట్లాడిస్తా(?:ను|ం|ము)?(?![\u0C00-\u0C7F])",
    r"(?:§|owner|ओनर|मालिक|मैनेजर|manager|(?<![\u0900-\u097F])(?:वो|वे|कोई))[^.?!।]{0,30}(?:कॉल|फोन|call|phone)\s*(?:करेंगे|करेंगी|करेगा|करेगी|कर\s*(?:लेंगे|लेंगी|लेगा|लेगी|देंगे|देंगी|देगा|देगी))",
    r"(?:कॉल|फोन|call|phone)\s*(?:करवा|करा)\s*(?:दूँग|दूंग|देत|देंग|ऊँग|ऊंग)",
    r"(?:कॉल|फोन|call|phone)\s*करने\s*(?:को|के\s*लिए)\s*(?:कह|बोल|बता)[^.?!।]{0,4}(?:ूँग|ूंग|दूँग|दूंग|देत|देंग|ता\s*हूँ|ती\s*हूँ)",
    r"(?:कह|बोल|बता)\s*(?:ूँग|ूंग|दूँग|दूंग|देत|देंग)[^.?!।]{0,30}(?:कॉल|फोन|call|phone)\s*कर",
    r"आपको[^.?!।]{0,20}(?:कॉल|फोन|call)\s*(?:आएगा|आएगी|आयेगा|आ\s*जाएगा|आ\s*जायेगा)",
    r"(?:§|ಮಾಲೀಕ|ಮಾಲಿಕ|ಮ್ಯಾನೇಜರ್|manager|ಅವರು)[^.?!]{0,30}(?:ಕಾಲ್|ಫೋನ್|call|phone)\s*(?:ಮಾಡ್ತಾರೆ|ಮಾಡುತ್ತಾರೆ)",
    r"(?:ಕಾಲ್|ಫೋನ್|call|phone)\s*(?:ಮಾಡೋಕೆ|ಮಾಡಕ್ಕೆ|ಮಾಡಲು|ಮಾಡುವಂತೆ|ಮಾಡಿ\s*ಅಂತ)\s*(?:[^\s.?!]+\s+)?(?:ಹೇಳ್ತೀನಿ|ಹೇಳ್ತೀವಿ|ಹೇಳುತ್ತೇನೆ|ಹೇಳ್ತೇನೆ|ತಿಳಿಸ್ತೀನಿ)",
    r"(?:ಕಾಲ್|ಫೋನ್|call|phone)\s*(?:ಮಾಡಿಸ್ತೀನಿ|ಮಾಡಿಸ್ತೀವಿ|ಮಾಡಿಸುತ್ತೇನೆ)",
    r"ನಿಮಗೆ[^.?!]{0,20}(?:ಕಾಲ್|ಫೋನ್|call)\s*(?:ಬರುತ್ತೆ|ಬರುತ್ತದೆ)",
    # "the team / the owner / <name> will tell you on WhatsApp (or with a call)" (25 Dec 2026: what is said about a visit on a later date, app/telephony/visit_week.py)
    r"(?:§|team|టీమ్|owner|ఓనర్|గారు)[^.?!]{0,30}(?:whatsapp|వాట్సాప్|వాట్సప్)[^.?!]{0,30}(?:చెప్తారు|చెబుతారు|తెలియజేస్తారు|చేస్తారు|పెడతారు|పంపిస్తారు)",
    r"(?:§|team|टीम|owner|ओनर|मालिक)[^.?!।]{0,30}(?:whatsapp|व्हाट्सएप|व्हाट्सऐप|वॉट्सऐप)[^.?!।]{0,30}(?:बताएगी|बताएगा|बताएंगे|बताएँगे|करेगी|करेगा|करेंगे|(?:बता|कर|भेज)\s*(?:देगी|देगा|देंगे))",
    r"(?:§|team|ಟೀಮ್|owner|ಓನರ್)[^.?!]{0,30}(?:whatsapp|ವಾಟ್ಸಾಪ್|ವಾಟ್ಸಪ್|ವಾಟ್ಸ್‌?ಆಪ್)[^.?!]{0,30}(?:ಹೇಳ್ತಾರೆ|ಹೇಳುತ್ತಾರೆ|ತಿಳಿಸ್ತಾರೆ|ತಿಳಿಸುತ್ತಾರೆ|ಮಾಡ್ತಾರೆ|ಮಾಡುತ್ತಾರೆ|ಕಳಿಸ್ತಾರೆ)",
))
# "someone from the clinic will be in touch", "I have noted it" (25 Dec 2026: such lines made no to-do). What is noted is a wish somebody must answer. For incoming calls only, whatever the business is; a wrong match costs one extra to-do
_SAID_NOTED = tuple(re.compile(rx, re.IGNORECASE | re.DOTALL) for rx in (
    r"(?:\bwill\b(?!\s+you\b)|\bshall\b(?!\s+(?:I|we)\b)|'ll\b|\bgoing\s+to\b)[^.?!]{0,25}\b(?:be\s+in\s+touch|get\s+in\s+touch|reach\s+(?:out|you)|follow\s*up|revert|come\s+back\s+to\s+you|call\s+(?:you|back)|contact\s+you|get\s+back)\b",
    r"\b(?:I|we)(?:'ve|\s+have|'ll|\s+will|'m|\s+am)?\s+(?:just\s+|now\s+)?(?:not(?:ed|ing|e)\b(?!\s+that\s+(?:we|the\s+shop)\b)|written?\s+(?:it|that|this)\s+down|wr(?:ote|ite)\s+(?:it|that|this)\s+down|(?:made|taken|took|make|take)\s+a\s+note)|\bis\s+noted\b|^\W*noted\b",
    r"(?:note|నోట్)\s*(?:చేసు|చేశా|చేసా|చేస్త|చేస్తున్న|పెట్టుకు)|రాసుకు(?:న్నా|ంటా|ంటున్నా)|రాశా(?:ను|ం)|రాసి\s*పెట్ట",
    r"(?:note|नोट)\s*(?:कर|किया|हो\s*गया)|लिख\s*(?:लिया|ली|लेत|लूँ|लूं|रह|दिया)",
    r"(?:note|ನೋಟ್)\s*(?:ಮಾಡ|ಆಯ್ತು)|ಬರೆದು\s*ಕೊ|ಬರ್ಕೊ|ಬರೆದಿದ್ದ",
))
# WHO of the business + WHAT they will do for the caller, in one sentence, whatever stands between: "the team will call this number and tell you" was heard by none of the patterns above in Hindi and Kannada (25 Dec 2026)
_WHO_EN = r"\bowner\b|\bteam\b|\bstaff\b|\bmanager\b|§"
_THEY_WILL = tuple(re.compile(rf"(?:{who})[^.?!।]{{0,60}}?(?:{does})", re.IGNORECASE | re.DOTALL) for who, does in (
    (_WHO_EN, r"(?:\b(?:will|can|shall|must|should|has\s+to|have\s+to)\b|'ll\b)[^.?!]{0,25}?\b(?:call|check|confirm|tell|let\s+you|get\s+back|advise|reply|contact|message|find\s+out)\b"),
    (_WHO_EN + r"|ఓనర్|టీమ్|సిబ్బంది|స్టాఫ్|వాళ్ళు|వాళ్లు|వారు|వారే|వాళ్ళే|వాళ్లే", r"(?:కాల్|call|ఫోన్|phone|మెసేజ్|message|confirm|కన్ఫర్మ్|check|చెక్)\s*చేస్తారు|చెప్తారు|చెబుతారు|చెప్పాలి|మాట్లాడతారు|మాట్లాడుతారు|తెలియజేస్తారు"),
    (_WHO_EN + r"|ओनर|टीम|मालिक|स्टाफ|कर्मचारी|(?<![\u0900-\u097f])(?:वो|वे|वही)(?![\u0900-\u097f])", r"(?:बता|कॉल|call|फ़ोन|फोन|phone|बात|संपर्क|confirm|कन्फर्म|check|चेक|message|मैसेज)[^.?!।]{0,15}?(?<!िए)(?<!िये)(?<!इए)(?<!इये)(?<!हो)(?:गी|गे|गा)(?![\u0900-\u0963\u0966-\u097f])"),
    (_WHO_EN + r"|ಓನರ್|ಟೀಮ್|ಮಾಲೀಕ|ಸಿಬ್ಬಂದಿ|ಸ್ಟಾಫ್|ಅವರು|ಅವರೇ", r"(?:ಕಾಲ್|ಕರೆ|call|ಫೋನ್|phone|ಮೆಸೇಜ್|message|confirm|ಕನ್ಫರ್ಮ್|check|ಚೆಕ್)\s*(?:ಮಾಡ್ತಾರೆ|ಮಾಡುತ್ತಾರೆ)|ಹೇಳ್ತಾರೆ|ಹೇಳುತ್ತಾರೆ|ಹೇಳಬೇಕು|ಮಾತಾಡ್ತಾರೆ|ಮಾತನಾಡುತ್ತಾರೆ|ತಿಳಿಸ್ತಾರೆ|ತಿಳಿಸುತ್ತಾರೆ"),
    (_WHO_EN + r"|ओनर|टीम|मालिक|स्टाफ", r"(?:तक|को)[^.?!।]{0,30}(?:पहुँचा|पहुंचा|बता|भेज|बोल)\s*(?:दूँग|दूंग|देत|दी\b|दिया|रही|रहा)"),   # "I will pass it on to the owner"
    (_WHO_EN + r"|ఓనర్|టీమ్|సిబ్బంది", r"(?:కి|కు)(?![\u0c00-\u0c7f])[^.?!।]{0,30}(?:చెప్తా|చెబుతా|చేరవేస్తా|తెలియజేస్తా)(?:ను|ం|మ)"),
    (_WHO_EN + r"|ಓನರ್|ಟೀಮ್|ಮಾಲೀಕ|ಸಿಬ್ಬಂದಿ", r"(?:ಗೆ|ಅವರಿಗೆ)(?![\u0c80-\u0cff])[^.?!।]{0,30}(?:ಹೇಳ್ತೀ|ಹೇಳುತ್ತೇ|ತಿಳಿಸ್ತೀ|ತಿಳಿಸುತ್ತೇ|ತಲುಪಿಸ್ತೀ)"),
))
# told when the caller is there, or done every day: nothing to do for THIS caller (a call or a message still is)
_THERE = re.compile(r"\bwhen\s+you\s+(?:visit|come|arrive|are\s+here)\b|\bat\s+the\s+(?:counter|desk|reception)\b|వచ్చినప్పుడు|కౌంటర్|काउंटर|आने\s*पर|ಬಂದಾಗ|ಕೌಂಟರ್", re.IGNORECASE)
_REACH = re.compile(r"\b(?:call|phone|contact|message|get\s+back)\b|కాల్|ఫోన్|మెసేజ్|कॉल|फोन|फ़ोन|मैसेज|संपर्क|ಕಾಲ್|ಕರೆ|ಫೋನ್|ಮೆಸೇಜ್", re.IGNORECASE)
_DAILY = re.compile(r"రోజూ|ఎప్పుడూ|ప్రతి\s*రోజు|\b(?:every\s+day|daily|always)\b|रोज़|रोज|हमेशा|ಪ್ರತಿ\s*ದಿನ|ದಿನಾ|ಯಾವಾಗಲೂ", re.IGNORECASE)


# "Shall I note the details for the team?": it is offered; what is said when they agree counts
_OFFERED = re.compile(r"\b(?:shall|should|may|can|do\s+you\s+want\s+me\s+to|would\s+you\s+like\s+me\s+to)\b(?:\s+(?:i|we))?[^.?!,]*$", re.IGNORECASE)
_ENDS_AS_QUESTION = re.compile(r"^[^.?!।]*\?")


def _nothing_to_do(line: str, found: re.Match[str]) -> bool:
    sentence = found.group(0) + re.split(r"[.?!।]", line[found.end() :], maxsplit=1)[0]
    return bool(_DAILY.search(found.group(0)) or (_THERE.search(sentence) and not _REACH.search(sentence)))


# "I" or "we" and what follows without a name: "I'll check the details and let you know", "I'll pass it on", "we will arrange that for you" (our own fixed line for a listed item was not heard)
_WE_WILL = (re.compile(r"\b(?:i|we)(?:'ll|\s+will|\s+shall)\s+(?:[a-z']+\s+){0,5}?(?:let\s+you\s+know|get\s+back\s+to\s+you|pass\s+(?:it|this|that|your\s+\w+)\s+on|arrange\s+(?:it|this|that|one|for)\b|find\s+out|check\s+(?:and|with)\b)", re.IGNORECASE),)
# a match that says it will NOT happen ("we will not call you again") is no promise
_NEGATED = re.compile(r"\b(?:not|never|nobody|no\s+one|cannot)\b|n't\b|नहीं|नाही|முடியாது|மாட்ட|ಇಲ್ಲ|కాదు", re.IGNORECASE)
_NEGATED_JUST_BEFORE = re.compile(r"(?:can't|cannot|can\s+not|won't|will\s+not|not\s+able\s+to|unable\s+to)\s+(?:\w+\s+){0,2}$", re.IGNORECASE)


_QUESTION_MARK = re.compile(r"\W*\?")   # "Will the owner give you a call?": it is asked, not promised ("..., okay?" behind a promise is still one)


# "Shall the owner call you back about it?" is an offer: a promise only when the caller says yes to it (25 Dec 2026)
_OFFER_EN = re.compile(r"^\W*(?:(?:so|then|or|okay|ok|sorry)\W+)*(?:shall|should|may|can|could|would\s+you\s+(?:like|want)|do\s+you\s+want)\b", re.IGNORECASE)
_OFFER_REACHES_EN = re.compile(r"\b(?:call|ring|message|contact)\s+you\b|\bget\s+back\b|\blet\s+you\s+know\b|\bcall\s*-?\s*back\b|\bask\s+(?:the\s+)?(?:owner|team)\b", re.IGNORECASE)
_OFFER_INDIC = re.compile(
    r"(?:కాల్|ఫోన్|మెసేజ్|call|phone|message|అడిగి)[^.?!।]{0,30}(?:మంటారా|మనా|మననా|చేయనా|చెయ్యనా|చేయించనా|చెప్పనా|చేయాలా)"
    r"|(?:कॉल|फ़ोन|फोन|मैसेज|call|phone|message|पूछ)[^.?!।]{0,30}(?:करें|करूँ|करूं|करवाऊँ|करवाऊं|करवा\s*दूँ|करवा\s*दूं|बताऊँ|बताऊं|बोलूँ|बोलूं|कहूँ|कहूं)"
    r"|(?:ಕಾಲ್|ಕರೆ|ಫೋನ್|ಮೆಸೇಜ್|call|phone|message|ಕೇಳಿ)[^.?!।]{0,30}(?:ಮಾಡಬೇಕಾ|ಮಾಡಲಾ|ಮಾಡ್ಲಾ|ಮಾಡಿಸಲಾ|ಮಾಡಿಸ್ಲಾ|ಹೇಳಲಾ|ಹೇಳ್ಲಾ)", re.IGNORECASE)
_REFUSES = re.compile(
    r"^\W*(?:(?:oh|sorry|hmm|ok|okay|um|uh)\W+)*(?:no|nope|nah)\b(?!\W+(?:problem|issue)s?\b)|\bno\s+(?:need|thanks?|thank\s+you)\b|\bnot\s+(?:needed|necessary|required|interested)\b|\b(?:do\s*n't|do\s+not)\s+(?:call|ring|want|need|bother)\b(?!\s+(?:me\s+)?(?:after|before|at|on|in|now)\b)|\bleave\s+it\b"
    r"|వద్దు|అక్కర్లేదు|అవసరం\s*లేదు|(?<!बात )(?:नहीं|नही|मत)(?![\u0900-\u0963])|ज़?जरूरत\s*नहीं|ज़रूरत\s*नहीं|रहने\s*(?:दो|दीजिए)|ಬೇಡ", re.IGNORECASE)


def _is_offer(sentence: str) -> bool:
    """One sentence that ends as a question and offers a call or an answer."""
    return sentence.rstrip().endswith("?") and bool((_OFFER_EN.search(sentence) and _OFFER_REACHES_EN.search(sentence)) or _OFFER_INDIC.search(sentence))


def _inside_an_offer(line: str, found: re.Match[str]) -> bool:
    start = max(line.rfind(mark, 0, found.start()) for mark in ".?!।") + 1
    end = re.search(r"[.?!।]", line[found.end() :])
    return end is not None and _is_offer(line[start : found.end() + end.end()])


def offer_accepted(transcript: Sequence[dict[str, Any]] | None) -> bool:
    """The assistant offered a call or an answer and the caller did not refuse it. In doubt (another question, a hang-up) somebody calls: a call too many is better than one that never comes."""
    said = [t for t in transcript or [] if isinstance(t, dict) and str(t.get("text", "")).strip()]
    for n, mine in enumerate(said):
        if mine.get("who") == "assistant" and any(_is_offer(x) for x in re.split(r"(?<=[.?!।])\s+", _norm(str(mine["text"])).strip())):
            answers = [_norm(str(t["text"])) for t in said[n + 1 :] if t.get("who") == "caller"][:2]
            if not any(_REFUSES.search(x) for x in answers):
                return True
    return False


def follow_up_promised(lines: list[str], name: str | None = None) -> bool:
    """Did any of these SPOKEN lines say that somebody will find out, call or get back? (The words are never kept or logged.)"""
    patterns = (*(rx for word, rx in _PATTERNS if word in ("callback", "pass_on")), *_ASK_AND_TELL, *_SAID_NOTED, *_WE_WILL, *_THEY_WILL)
    for line in (spelled for text in lines for spelled in hindi_spellings(_norm(text))):
        if name:   # the typed name of who follows up counts as that person
            line = re.sub("|".join(re.escape(n) for n in hindi_spellings(_norm(name))), " § ", line, flags=re.IGNORECASE)
        for rx in patterns:
            for found in rx.finditer(line):
                if rx in _SAID_NOTED and _OFFERED.search(line[: found.start()]) and _ENDS_AS_QUESTION.search(line[found.end() :]):
                    continue
                if (rx in _THEY_WILL and _nothing_to_do(line, found)) or _inside_an_offer(line, found):
                    continue
                if not _QUESTION_MARK.match(line[found.end():]) and not _NEGATED.search(found.group(0)) and not _NEGATED_JUST_BEFORE.search(line[:found.start()]):
                    return True
    return False


def find(text: str) -> str | None:
    """The closed word of the first promise in `text`, or None."""
    spelled = hindi_spellings(_norm(text))
    for word, rx in _PATTERNS:
        if any(rx.search(line) for line in spelled):
            return word
    return None


def safe_line(language: str, tone: str) -> str:
    """The true line said instead of a promise: 'I can't arrange that on this call.' in the call's language and tone."""
    options = SAFE.get(language, SAFE["en"])
    return options.get(tone) or options["friendly"]
