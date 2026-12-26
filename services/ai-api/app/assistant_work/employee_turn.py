# ruff: noqa: E501
"""A turn said on the page of ONE AI employee (owner, 25 Dec 2026: "change an employee by voice or typing on its own page"; contract docs/contracts/employees.md, "One thing at a time").

WHO is changed is the page's id, checked for this workspace before the turn starts (app/turns/service.py) and written into the plan by this code; the model is never asked for it and an answer that names one is not read.
WHAT is changed comes from one model call with a closed answer (`FINAL`), and its words are checked against the owner's own. The change is a plan card (old -> new, the employee's name on it) for `employees.set_own_part`;
nothing is written before the owner's yes, which may be the button, typed or spoken. What belongs to the whole shop (prices, opening hours, notes) is asked about first: "this changes for all your employees"."""

from __future__ import annotations

import asyncio
import logging
import re
import unicodedata
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from app.agents.llm.interface import Block, ToolSpec, Trust
from app.assistant.language import Language
from app.assistant_work import card_words as cw
from app.assistant_work.routed import RouteTurn
from app.assistant_work.routed import w as routed_w
from app.assistant_work.service import PlanRunner, Tools, card_of_plan
from app.assistant_work.setup_words import localize_card
from app.auth.deps import Runtime, TenantContext
from app.conversation.voices import default_config
from app.employees import copies
from app.employees.own import CALL_LANGUAGES, PARTS, Own
from app.errors import ApiError
from app.tenancy.models import Role

logger = logging.getLogger("app.assistant_work")
LABEL = "Change an AI employee"
TOOL = "employees.set_own_part"
SHOWN = 420   # letters of an old or a new text on the card; the whole text is on the page
Result = tuple[str, str, dict[str, Any] | None]   # (the sentence, the kind of the reply, the card)

# DRAFT te / hi / kn (owner approved unread, 24 Dec 2026)
LABELS: dict[str, dict[str, str]] = {
    "name": {"en": "name", "te": "పేరు", "hi": "नाम", "kn": "ಹೆಸರು"},
    "voice": {"en": "voice on calls ({language_name})", "te": "కాల్స్‌లో వాయిస్ ({language_name})", "hi": "कॉल पर आवाज़ ({language_name})", "kn": "ಕಾಲ್ಸ್‌ನಲ್ಲಿ ಧ್ವನಿ ({language_name})"},
    "greeting": {"en": "first sentence on calls ({language_name})", "te": "కాల్స్‌లో మొదటి మాట ({language_name})", "hi": "कॉल का पहला वाक्य ({language_name})", "kn": "ಕಾಲ್ಸ್‌ನ ಮೊದಲ ವಾಕ್ಯ ({language_name})"},
    "tone": {"en": "way of talking", "te": "మాట్లాడే తీరు", "hi": "बोलने का अंदाज़", "kn": "ಮಾತನಾಡುವ ರೀತಿ"},
    "job": {"en": "what it does", "te": "చేసే పని", "hi": "क्या काम करना है", "kn": "ಮಾಡುವ ಕೆಲಸ"},
    "never_say": {"en": "never says", "te": "ఎప్పుడూ చెప్పకూడనివి", "hi": "कभी नहीं बोलना है", "kn": "ಯಾವತ್ತೂ ಹೇಳಬಾರದ್ದು"},
}
TONES: dict[str, dict[str, str]] = {
    "friendly": {"en": "Friendly", "te": "స్నేహంగా", "hi": "दोस्ताना", "kn": "ಸ್ನೇಹದಿಂದ"},
    "respectful": {"en": "Respectful", "te": "గౌరవంగా", "hi": "सम्मानजनक", "kn": "ಗೌರವಯುತ"},
    "quick": {"en": "Quick", "te": "త్వరగా", "hi": "जल्दी", "kn": "ಬೇಗ"},
    "professional": {"en": "Professional", "te": "ప్రొఫెషనల్", "hi": "प्रोफ़ेशनल", "kn": "ಪ್ರೊಫೆಷನಲ್"},
    "calm_caring": {"en": "Calm and caring", "te": "ప్రశాంతంగా, ఆప్యాయంగా", "hi": "शांत और परवाह भरा", "kn": "ಶಾಂತ, ಕಾಳಜಿಯುಳ್ಳ"},
    "cheerful": {"en": "Cheerful", "te": "ఉత్సాహంగా", "hi": "खुशमिज़ाज", "kn": "ಉತ್ಸಾಹದಿಂದ"},
    "confident": {"en": "Confident", "te": "ఆత్మవిశ్వాసంతో", "hi": "आत्मविश्वास से भरा", "kn": "ಆತ್ಮವಿಶ್ವಾಸದಿಂದ"},
}
RULES: dict[str, dict[str, str]] = {
    "prices": {"en": "never say a price", "te": "ధర ఎప్పుడూ చెప్పకూడదు", "hi": "कीमत कभी नहीं बतानी है", "kn": "ಬೆಲೆ ಯಾವತ್ತೂ ಹೇಳಬಾರದು"},
    "discounts": {"en": "never talk about discounts", "te": "డిస్కౌంట్ గురించి ఎప్పుడూ మాట్లాడకూడదు", "hi": "डिस्काउंट की बात कभी नहीं करनी है", "kn": "ಡಿಸ್ಕೌಂಟ್ ಬಗ್ಗೆ ಯಾವತ್ತೂ ಮಾತನಾಡಬಾರದು"},
    "refunds": {"en": "never talk about giving money back", "te": "డబ్బు తిరిగి ఇవ్వడం గురించి ఎప్పుడూ మాట్లాడకూడదు", "hi": "पैसे वापस करने की बात कभी नहीं करनी है", "kn": "ಹಣ ವಾಪಸ್ ಕೊಡುವ ಬಗ್ಗೆ ಯಾವತ್ತೂ ಮಾತನಾಡಬಾರದು"},
}
WORDS: dict[str, dict[str, str]] = {
    "summary": {"en": "{name}, {label}, now: \"{old}\" -> new: \"{new}\"", "te": "{name}, {label}, ఇప్పుడు: \"{old}\" -> కొత్తది: \"{new}\"", "hi": "{name}, {label}, अभी: \"{old}\" -> नया: \"{new}\"", "kn": "{name}, {label}, ಈಗ: \"{old}\" -> ಹೊಸದು: \"{new}\""},
    "title": {"en": "{name}: {label}", "te": "{name}: {label}", "hi": "{name}: {label}", "kn": "{name}: {label}"},
    "none": {"en": "nothing written", "te": "ఏమీ రాయలేదు", "hi": "कुछ नहीं लिखा", "kn": "ಏನೂ ಬರೆದಿಲ್ಲ"},
    "follow": {"en": "Your other AI employees made from {name} follow this too, unless they have their own.", "te": "{name} నుండి చేసిన మీ ఇతర AI ఎంప్లాయీలకు కూడా ఇది వర్తిస్తుంది, వాళ్ళకి సొంతంగా ఉంటే తప్ప.",
               "hi": "{name} से बने आपके दूसरे AI एम्प्लॉयी भी यही मानेंगे, जब तक उनका अपना न हो।", "kn": "{name} ಇಂದ ಮಾಡಿದ ನಿಮ್ಮ ಬೇರೆ ಎಐ ಎಂಪ್ಲಾಯಿಗಳಿಗೂ ಇದು ಅನ್ವಯಿಸುತ್ತದೆ, ಅವರಿಗೆ ತಮ್ಮದೇ ಇದ್ದರೆ ಬಿಟ್ಟು."},
    "rule": {"en": "This also switches on the rule: {rules}.", "te": "దీనితో ఈ రూల్ కూడా ఆన్ అవుతుంది: {rules}.", "hi": "इससे यह नियम भी चालू होगा: {rules}।", "kn": "ಇದರಿಂದ ಈ ರೂಲ್ ಕೂಡ ಆನ್ ಆಗುತ್ತದೆ: {rules}."},
    "rule_stays": {"en": "The rule \"{rules}\" stays on. You can switch it off on this page, under Edit.", "te": "\"{rules}\" అనే రూల్ ఆన్‌లోనే ఉంటుంది. ఈ పేజీలో ఎడిట్ దగ్గర ఆఫ్ చేయవచ్చు.", "hi": "\"{rules}\" वाला नियम चालू रहेगा। इसी पेज पर एडिट में उसे बंद कर सकते हैं।",
                   "kn": "\"{rules}\" ಎಂಬ ರೂಲ್ ಆನ್ ಆಗಿಯೇ ಇರುತ್ತದೆ. ಇದೇ ಪೇಜ್‌ನಲ್ಲಿ ಎಡಿಟ್‌ನಲ್ಲಿ ಆಫ್ ಮಾಡಬಹುದು."},
    "shared": {"en": "Prices, opening hours and notes are the same for all your AI employees, not only for {name}. If I change this, it changes for all of them. Shall I go on?",
               "te": "ధరలు, షాప్ టైమింగ్స్, నోట్స్ {name}‌కి మాత్రమే కాదు, మీ AI ఎంప్లాయీలందరికీ ఒకటే. ఇది మారిస్తే అందరికీ మారుతుంది. చేయమంటారా?",
               "hi": "कीमतें, खुलने का समय और नोट्स सिर्फ़ {name} के नहीं, आपके सभी AI एम्प्लॉयी के लिए एक ही हैं। इसे बदला तो सबके लिए बदलेगा। आगे बढ़ूँ?",
               "kn": "ಬೆಲೆ, ಅಂಗಡಿ ಸಮಯ, ನೋಟ್ಸ್ {name}‌ಗೆ ಮಾತ್ರ ಅಲ್ಲ, ನಿಮ್ಮ ಎಲ್ಲಾ ಎಐ ಎಂಪ್ಲಾಯಿಗಳಿಗೂ ಒಂದೇ. ಇದನ್ನು ಬದಲಿಸಿದರೆ ಎಲ್ಲರಿಗೂ ಬದಲಾಗುತ್ತದೆ. ಮುಂದುವರಿಸಲೇ?"},
    "all": {"en": "This holds for all your AI employees, not only for {name}.", "te": "ఇది {name}‌కి మాత్రమే కాదు, మీ AI ఎంప్లాయీలందరికీ వర్తిస్తుంది.", "hi": "यह सिर्फ़ {name} के लिए नहीं, आपके सभी AI एम्प्लॉयी के लिए है।", "kn": "ಇದು {name}‌ಗೆ ಮಾತ್ರ ಅಲ್ಲ, ನಿಮ್ಮ ಎಲ್ಲಾ ಎಐ ಎಂಪ್ಲಾಯಿಗಳಿಗೂ ಅನ್ವಯಿಸುತ್ತದೆ."},
    "other": {"en": "This is the page of {name}. To change {other}, open the page of {other} in AI Team. Nothing was changed.", "te": "ఇది {name} పేజీ. {other}‌ని మార్చడానికి AI టీమ్‌లో {other} పేజీ తెరవండి. ఏమీ మారలేదు.",
              "hi": "यह {name} का पेज है। {other} को बदलने के लिए AI टीम में {other} का पेज खोलिए। कुछ नहीं बदला।", "kn": "ಇದು {name} ಪೇಜ್. {other} ಬದಲಿಸಲು ಎಐ ಟೀಮ್‌ನಲ್ಲಿ {other} ಪೇಜ್ ತೆರೆಯಿರಿ. ಏನೂ ಬದಲಾಗಿಲ್ಲ."},
    "nothing": {"en": "Nothing was changed.", "te": "ఏమీ మారలేదు.", "hi": "कुछ नहीं बदला।", "kn": "ಏನೂ ಬದಲಾಗಿಲ್ಲ."},
    "done": {"en": "Done. {name} has it from the next call. Undo is on the card.", "te": "అయింది. తర్వాతి కాల్ నుండి {name} ఇలాగే ఉంటుంది. అన్‌డూ కార్డులో ఉంది.", "hi": "हो गया। {name} अगली कॉल से ऐसे ही। वापस लेने का बटन कार्ड पर है।", "kn": "ಆಯಿತು. ಮುಂದಿನ ಕಾಲ್‌ನಿಂದ {name} ಹೀಗೆಯೇ. ಅನ್‌ಡೂ ಕಾರ್ಡ್‌ನಲ್ಲಿದೆ."},
    "failed": {"en": "That did not work. Nothing was changed. Please try again.", "te": "అది కుదరలేదు. ఏమీ మారలేదు. మళ్ళీ ప్రయత్నించండి.", "hi": "यह नहीं हो पाया। कुछ नहीं बदला। फिर से कोशिश कीजिए।", "kn": "ಅದು ಆಗಲಿಲ್ಲ. ಏನೂ ಬದಲಾಗಿಲ್ಲ. ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ."},
    "press": {"en": "Please press the button on the card: this needs your security code.", "te": "దయచేసి కార్డులోని బటన్ నొక్కండి: దీనికి మీ సెక్యూరిటీ కోడ్ కావాలి.", "hi": "कार्ड का बटन दबाइए: इसके लिए आपका सुरक्षा कोड चाहिए।", "kn": "ಕಾರ್ಡ್‌ನ ಬಟನ್ ಒತ್ತಿ: ಇದಕ್ಕೆ ನಿಮ್ಮ ಸೆಕ್ಯುರಿಟಿ ಕೋಡ್ ಬೇಕು."},
    "same": {"en": "{name}, {label}: it is already \"{new}\". Nothing to change.", "te": "{name}, {label}: ఇప్పటికే \"{new}\" ఉంది. మార్చడానికి ఏమీ లేదు.", "hi": "{name}, {label}: पहले से \"{new}\" है। बदलने को कुछ नहीं है।", "kn": "{name}, {label}: ಈಗಾಗಲೇ \"{new}\" ಇದೆ. ಬದಲಿಸಲು ಏನೂ ಇಲ್ಲ."},
    "owner_only": {"en": "Only the owner can change this for the main assistant. Nothing was changed.", "te": "మెయిన్ అసిస్టెంట్‌కి ఇది ఓనర్ మాత్రమే మార్చగలరు. ఏమీ మారలేదు.", "hi": "मुख्य असिस्टेंट के लिए इसे सिर्फ़ मालिक बदल सकते हैं। कुछ नहीं बदला।", "kn": "ಮುಖ್ಯ ಅಸಿಸ್ಟೆಂಟ್‌ಗೆ ಇದನ್ನು ಮಾಲೀಕರು ಮಾತ್ರ ಬದಲಿಸಬಹುದು. ಏನೂ ಬದಲಾಗಿಲ್ಲ."},
    "name_taken": {"en": "Another AI employee already has that name. Please tell me another one.", "te": "ఆ పేరు ఇంకో AI ఎంప్లాయీకి ఉంది. వేరే పేరు చెప్పండి.", "hi": "यह नाम दूसरे AI एम्प्लॉयी का है। कोई और नाम बताइए।", "kn": "ಆ ಹೆಸರು ಇನ್ನೊಂದು ಎಐ ಎಂಪ್ಲಾಯಿಗೆ ಇದೆ. ಬೇರೆ ಹೆಸರು ಹೇಳಿ."},
    "too_long": {"en": "That is too long. Please say it shorter.", "te": "ఇది చాలా పొడవుగా ఉంది. చిన్నగా చెప్పండి.", "hi": "यह बहुत लंबा है। छोटा करके कहिए।", "kn": "ಇದು ತುಂಬಾ ಉದ್ದವಾಗಿದೆ. ಚಿಕ್ಕದಾಗಿ ಹೇಳಿ."},
    "instructions_not_allowed": {"en": "An AI employee may not ask for an OTP, an ID or bank details, or threaten anyone. Nothing was changed.", "te": "AI ఎంప్లాయీ ఓటీపీ, ఐడీ, బ్యాంక్ వివరాలు అడగకూడదు, ఎవరినీ బెదిరించకూడదు. ఏమీ మారలేదు.",
                                 "hi": "AI एम्प्लॉयी ओटीपी, आईडी या बैंक की जानकारी नहीं माँग सकता और किसी को धमका नहीं सकता। कुछ नहीं बदला।", "kn": "ಎಐ ಎಂಪ್ಲಾಯಿ ಒಟಿಪಿ, ಐಡಿ, ಬ್ಯಾಂಕ್ ವಿವರ ಕೇಳಬಾರದು, ಯಾರನ್ನೂ ಬೆದರಿಸಬಾರದು. ಏನೂ ಬದಲಾಗಿಲ್ಲ."},
    "never_say_in_greeting": {"en": "That sentence has words {name} may never say. Please say it without them.", "te": "ఆ వాక్యంలో {name} ఎప్పుడూ చెప్పకూడని మాటలు ఉన్నాయి. అవి లేకుండా చెప్పండి.", "hi": "इस वाक्य में ऐसे शब्द हैं जो {name} को कभी नहीं बोलने हैं। उनके बिना कहिए।", "kn": "ಆ ವಾಕ್ಯದಲ್ಲಿ {name} ಯಾವತ್ತೂ ಹೇಳಬಾರದ ಮಾತುಗಳಿವೆ. ಅವಿಲ್ಲದೆ ಹೇಳಿ."},
    "short": {"en": "That is too short for the first sentence of a call. Say the whole sentence.", "te": "కాల్ మొదటి మాటకి ఇది చాలా చిన్నది. మొత్తం వాక్యం చెప్పండి.", "hi": "कॉल के पहले वाक्य के लिए यह बहुत छोटा है। पूरा वाक्य कहिए।", "kn": "ಕಾಲ್‌ನ ಮೊದಲ ವಾಕ್ಯಕ್ಕೆ ಇದು ತುಂಬಾ ಚಿಕ್ಕದು. ಪೂರ್ತಿ ವಾಕ್ಯ ಹೇಳಿ."},
}


def say(key: str, language: str, **kw: Any) -> str:
    row = WORDS[key]
    return row.get(language, row["en"]).format(**kw)


def _label(part: str, language: str, call_language: str | None) -> str:
    row = LABELS[part]
    return row.get(language, row["en"]).format(language_name=cw.word(cw.VOICE_LANGUAGES, call_language, language) if call_language else "")


# ---- what the owner asks: one model call with a closed answer
SYSTEM = """The owner of a small Indian business is on the page of ONE of their AI phone employees and tells you what to change about THIS employee. You only sort the request; you never answer it.
Decide ONE of:
- "do": the request changes one of the six things below and its words say how.
- "clarify": it is one of the six things, but how it should be is missing ("change the greeting", "change the voice"). Ask ONE short question in the owner's language.
- "shared": it changes something that belongs to the whole business: a price, what is sold, opening hours, holidays, the address, the notes or knowledge about the business.
- "other_assistant": the owner clearly wants to change a DIFFERENT employee, named in the request.
- "not_yet": it changes something else about this employee (its phone number, when it works, its language, its speed, its photo, what it may promise, how it passes a call on, anything not in the six things).
- "not_mine": it is not a request to change the employee: a question, a greeting, a call or a message to a customer, a report.
The six things (`part`):
- name: what the employee is called. `text`: the new name exactly as the owner wrote it.
- voice: whose voice it has. `voice`: the voice's name if the owner names one, in Latin letters; else `gender`: male or female ("a man's voice").
- greeting: the first sentence it says on a call. `text`: exactly the sentence the owner gave, without the words around it. Never write one yourself: no sentence given = clarify.
- tone: how it talks. `tone`: one of friendly, respectful, quick, professional, calm_caring, cheerful, confident.
- job: what it does on calls, what it should ask, tell or take care of. `text`: the instruction in the owner's own words and language, nothing added. `mode`: "add" to keep what is written and add this (the usual), "replace"
  when the owner says that it should do this INSTEAD or only this, "clear" to empty it.
- never_say: words or topics it must never say. `words`: each word or short phrase as the owner wrote it. `mode`: "add" (the usual), "remove" when it may say them again, "clear" to empty the list.
`language` (en, te, hi, kn) only when the owner names the language of the call for a voice or a greeting. Take everything from the owner's words; never invent a name, a word or a number. Never say which employee is meant: the app knows."""

FINAL = ToolSpec(
    name="change_employee",
    description="What the owner wants to change about the AI employee of this page.",
    input_schema={
        "type": "object", "additionalProperties": False, "required": ["decision"],
        "properties": {
            "decision": {"type": "string", "enum": ["do", "clarify", "shared", "other_assistant", "not_yet", "not_mine"]},
            "part": {"type": "string", "enum": list(PARTS)},
            "mode": {"type": "string", "enum": ["add", "replace", "remove", "clear"]},
            "text": {"type": "string", "maxLength": 1500},
            "words": {"type": "array", "maxItems": 30, "items": {"type": "string", "maxLength": 60}},
            "voice": {"type": "string", "maxLength": 60},
            "gender": {"type": "string", "enum": ["male", "female"]},
            "tone": {"type": "string", "enum": list(copies.TONES)},
            "language": {"type": "string", "enum": list(CALL_LANGUAGES)},
            "question": {"type": "string", "maxLength": 300},
        },
    },
)
Decision = Literal["do", "clarify", "shared", "other_assistant", "not_yet", "not_mine"]


@dataclass
class Asked:
    decision: Decision
    part: str = ""
    mode: str = ""
    text: str = ""
    words: list[str] = field(default_factory=list)
    voice: str = ""
    gender: str = ""
    tone: str = ""
    language: str | None = None
    question: str = ""


def _tokens(text: str) -> list[str]:
    return ["".join(c for c in t if unicodedata.category(c)[0] in "LMN") for t in unicodedata.normalize("NFC", text or "").casefold().split()]


def said_by_owner(text: str, said: str, *, share: float = 1.0) -> bool:
    """Is `text` made of the owner's words? Every number must be; of the other words at least `share` (an instruction may lose or gain a small word, a name or a sentence may not)."""
    have = set(_tokens(said))
    want = [t for t in _tokens(text) if t]
    if not want or any(t not in have for t in want if any(c.isdigit() for c in t)):
        return False
    return sum(1 for t in want if t in have) >= share * len(want)


def _clean(value: Any, limit: int) -> str:
    return " ".join(value.split())[:limit] if isinstance(value, str) else ""


def check(raw: Any, said: str) -> Asked:
    """The model's answer, checked by code against the owner's words (`said`: this message and the owner's lines before it). What does not hold becomes a question."""
    data = raw if isinstance(raw, dict) else {}
    decision = data.get("decision")
    if decision not in ("do", "clarify", "shared", "other_assistant", "not_yet", "not_mine"):
        return Asked("clarify")
    if decision == "clarify":
        return Asked("clarify", question=_clean(data.get("question"), 300))
    if decision != "do":
        return Asked(decision)
    part = data.get("part")
    if part not in PARTS:
        return Asked("clarify")
    mode = data.get("mode") if data.get("mode") in ("add", "replace", "remove", "clear") else ""
    language = data.get("language") if data.get("language") in CALL_LANGUAGES else None
    out = Asked("do", part=part, mode=str(mode), language=language)
    if part == "voice":
        out.voice, out.gender = _clean(data.get("voice"), 60), data.get("gender") if data.get("gender") in ("male", "female") else ""   # type: ignore[assignment]
        return out if out.voice or out.gender else Asked("clarify")
    if part == "tone":
        out.tone = data.get("tone") if data.get("tone") in copies.TONES else ""   # type: ignore[assignment]
        return out if out.tone else Asked("clarify")
    if part == "never_say":
        words = data.get("words") if isinstance(data.get("words"), list) else []
        out.words = [x for x in (_clean(v, 60) for v in words) if x and said_by_owner(x, said)]   # type: ignore[union-attr]
        return out if out.words or mode == "clear" else Asked("clarify")
    out.text = _clean(data.get("text"), 1500).strip("\"“”").strip()
    if mode == "clear" and part == "job":
        out.text = ""
        return out
    return out if out.text and said_by_owner(out.text, said, share=0.7 if part == "job" else 1.0) else Asked("clarify")


def ask_model(runtime: Runtime, token: str, tenant_id: uuid.UUID, text: str, language: str, earlier: list[str]) -> Asked:
    """One model call; an ApiError goes to the caller. The greeting the button wrote ("Change what it says on calls: ...") needs none: everything after the colon IS the sentence."""
    from app.assistant_context import modelrun
    from app.assistant_work.router import _CALL_GREETING

    m = _CALL_GREETING.match(text or "")
    if m:
        said = " ".join(m.group("said").split()).strip("\"“”").strip()
        return Asked("do", part="greeting", text=said)
    names = {"en": "English", "te": "Telugu", "hi": "Hindi", "kn": "Kannada"}
    before = [h for h in earlier if h.strip()][-3:]
    lines = [*(f"earlier, the owner said: {h}" for h in before), f"the request: {text}"]
    blocks = (Block(Trust.SYSTEM, SYSTEM), Block(Trust.TRUSTED, f"The owner's language: {names.get(language, 'English')}."), Block(Trust.UNTRUSTED, modelrun.data_block(modelrun.delimiter(), lines)))
    asked = check(modelrun.run(runtime, token, tenant_id, label=LABEL, blocks=blocks, final=FINAL, max_output_tokens=900, meta={}), "\n".join([*before, text]))
    logger.info("assistant employee change: decision=%s part=%s mode=%s", asked.decision, asked.part or "-", asked.mode or "-")
    return asked


# ---- a yes or a no, and nothing else
# Whole words only. The Lead Finder's own rule (app/turns/lead_finder.py is_answer) also finds a yes INSIDE a word, so a name that contains one (Sarika, Harika) or "speak properly" in Kannada was taken for a yes to the waiting card
# (review, 26 Dec 2026). Here such a message is a new request. The words that are not English are drafts for a native reader.
_YES = ("yes", "yeah", "yep", "yup", "y", "ok", "okay", "sure", "confirm", "confirmed", "go ahead", "do it", "do that", "please do", "save it", "ho", "avunu", "sare", "haan", "han ji", "haan ji", "theek hai", "thik hai", "houdu", "haudu",
        "అవును", "అవునండి", "అవునండీ", "సరే", "సరేనండి", "సరేనండీ", "ఓకే", "హా", "చెయ్యి", "చేయి", "చెయ్యండి", "చేయండి", "అలాగే",
        "हाँ", "हां", "हा", "जी", "हाँजी", "हांजी", "ठीक", "ठीक है", "ओके", "करो", "कर दो", "कीजिए", "कर दीजिए", "हो", "होय",
        "ಹೌದು", "ಸರಿ", "ಓಕೆ", "ಆಯ್ತು", "ಆಯಿತು", "ಮಾಡಿ", "ಮಾಡು", "ஆம்", "சரி", "അതെ", "ശരി")
_NO = ("no", "nope", "n", "cancel", "cancel it", "stop", "don't", "dont", "do not", "don't do it", "dont do it", "do not do it", "leave it", "not now", "kaadu", "kadu", "vaddu", "nahi", "nahin", "illa", "beda",
       "వద్దు", "వద్దండి", "వద్దండీ", "కాదు", "కాదండి", "కాదండీ", "ఆపు", "नहीं", "नही", "मत", "मत करो", "मत कीजिए", "रहने दो", "रहने दीजिए", "नको", "नाही", "ಬೇಡ", "ಇಲ್ಲ", "ಬೇಡಿ", "வேண்டாம்", "വേണ്ട")
_POLITE = ("please", "thanks", "thank you", "andi", "garu", "ji", "అండి", "అండీ", "గారు", "ప్లీజ్", "దయచేసి", "प्लीज़", "प्लीज", "ಪ್ಲೀಸ್", "ದಯವಿಟ್ಟು", "ರೀ")
# titles in what the OWNER says to us ("yes, sir"): heard, never spoken (the guard tests/test_oq_no_gendered_address.py knows this one name)
_TITLE = re.compile("sir|madam|సార్|సర్|మేడం|మేడమ్|सर|मैडम|ಸರ್|ಮೇಡಂ|ಮೇಡಮ್")


def _plain(text: str) -> tuple[str, ...]:
    """The words as they are said: no punctuation, no invisible joiners, one form of every letter."""
    norm = unicodedata.normalize("NFC", text or "").replace("\u2019", "'").casefold()
    return tuple("".join("" if c in "\u200b\u200c\u200d\ufeff" else c if c == "'" or unicodedata.category(c)[0] in "LMN" else " " for c in norm).split())


_SAID: dict[tuple[str, ...], str] = {**{_plain(w): "polite" for w in (*_POLITE, *_TITLE.pattern.split("|"))}, **{_plain(w): "yes" for w in _YES}, **{_plain(w): "no" for w in _NO}}
_LONGEST = max(len(w) for w in _SAID)


def bare_answer(text: str) -> Literal["yes", "no"] | None:
    """"yes" or "no" when the whole message is that and at most a polite word; None = it says something of its own (also a no that is followed by a yes: nobody should guess)."""
    words, heard, at = _plain(text), [], 0
    while at < len(words):
        size = next((n for n in range(min(_LONGEST, len(words) - at), 0, -1) if words[at:at + n] in _SAID), 0)
        if size == 0:
            return None
        heard.append(_SAID[words[at:at + size]])
        at += size
    said = [h for h in heard if h != "polite"]
    if "no" in said:
        return None if "yes" in said[said.index("no"):] else "no"
    return "yes" if said else None


# ---- the change as a plan card
def _names(others: list[dict[str, Any]], text: str) -> str | None:
    """Another employee named as a whole word in the request."""
    have = _tokens(text)
    for e in others:
        name = [t for t in _tokens(str(e.get("name") or "")) if t]
        if name and any(have[i:i + len(name)] == name for i in range(len(have) - len(name) + 1)):
            return str(e["name"])
    return None


class EmployeeTurn:
    def __init__(self, runtime: Runtime, ctx: TenantContext, app: Any, employee_id: uuid.UUID) -> None:
        self.runtime, self.ctx, self.app, self.id = runtime, ctx, app, employee_id
        self.own = Own(runtime, ctx, employee_id)
        self.name = str(self.own.emp.get("name") or "")
        self.token, self.tenant = ctx.principal.token, ctx.tenant.id

    # ---- yes, no, and "shall I go on?"
    def shared_question(self, history: list[dict[str, Any]]) -> bool:
        """Was the last thing said here our question "this changes for all of them, shall I go on?"."""
        body = " ".join(str(history[-1].get("body") or "").split()) if history and history[-1].get("role") == "assistant" else ""
        return bool(body) and any(body == " ".join(say("shared", lang, name=self.name).split()) for lang in WORDS["shared"])

    def waiting_plan(self, last: dict[str, Any] | None) -> dict[str, Any] | None:
        """The card of the last reply, when it waits for a yes and changes THIS employee."""
        if last is None or not last.get("id") or self.runtime.assistant_work is None:
            return None
        plans = self.runtime.assistant_work.plans_for(self.token, self.tenant, [uuid.UUID(str(last["id"]))])
        for p in plans:
            p = dict(p)
            step = (p.get("steps") or [{}])[0]
            if p.get("status") == "proposed" and step.get("tool") == TOOL and str(((step.get("call") or {}).get("path") or {}).get("employee_id")) == str(self.id):
                return p
        return None

    def decide(self, plan: dict[str, Any], yes: bool, language: Language, *, second_factor: bool) -> Result:
        if yes and second_factor:
            return say("press", language), "answer", None
        runner = PlanRunner(self.runtime.assistant_work, Tools(self.app))
        moved = asyncio.run(runner.decide(self.token, self.tenant, uuid.UUID(str(plan["plan_id"])), decision="do" if yes else "cancel", confirmed=True, is_owner=self.ctx.role == Role.OWNER))
        ok = moved.get("status") == "done"
        words = say("nothing", language) if not yes else say("done", language, name=self._name_now()) if ok else say("failed", language)
        return words, "answer", localize_card(card_of_plan(moved), language)

    def _name_now(self) -> str:
        try:
            return str(Own(self.runtime, self.ctx, self.id).emp.get("name") or self.name)
        except ApiError:
            return self.name

    # ---- a request
    def answer(self, asked: Asked, said: str, *, message_id: uuid.UUID, conversation_id: uuid.UUID | None, language: Language) -> Result:
        other = _names(self.own.others(), said)
        if asked.decision == "other_assistant" or (asked.decision == "do" and other and not _names([self.own.emp], said) and not _names([{"name": other}], " ".join([asked.text, *asked.words]))):
            if other is None:
                return routed_w("clarify", language), "clarify", None
            return say("other", language, name=self.name, other=other), "answer", None
        if asked.decision == "clarify":
            return asked.question or routed_w("clarify", language), "clarify", None
        if asked.decision == "shared":
            return say("shared", language, name=self.name), "answer", None
        if asked.decision != "do":
            return routed_w("setting_not_yet", language), "answer", None
        try:
            return self._change(asked, message_id, conversation_id, language)
        except ApiError as exc:
            return self._refusal(exc, asked, language)

    def _refusal(self, exc: ApiError, asked: Asked, language: Language) -> Result:
        reason = str(exc.extra.get("reason") or exc.code)
        if reason == "not_yet":
            return routed_w("setting_not_yet", language), "answer", None
        if reason in ("owner_only", "name_taken", "too_long", "instructions_not_allowed"):
            return say(reason, language), "answer", None
        if reason == "price_or_promise":
            return routed_w("greeting_price", language), "clarify", None
        if reason == "never_say" and asked.part == "greeting":
            return say("never_say_in_greeting", language, name=self.name), "clarify", None
        if asked.part == "greeting" and len(asked.text) > 200:
            return routed_w("greeting_long", language), "clarify", None
        if asked.part == "greeting" and len(asked.text) < 10:
            return say("short", language), "clarify", None
        if exc.status_code >= 500:
            return say("failed", language), "answer", None
        return routed_w("clarify", language), "clarify", None

    def _voice(self, asked: Asked, lang: str) -> tuple[str | None, str]:
        """(the voice's id, its name): by its name in this language's catalogue, else the usual voice of the gender asked for."""
        config = default_config()
        if asked.voice:
            wanted = asked.voice.casefold()
            found = next((v for v in config.catalogue.values() if v.language == lang and v.listed and wanted in (v.name.casefold(), v.id.casefold())), None)
            return (found.id, found.name) if found else (None, asked.voice)
        voice = config.default_for(lang, asked.gender)
        return voice.id, voice.name

    def _change(self, asked: Asked, message_id: uuid.UUID, conversation_id: uuid.UUID | None, language: Language) -> Result:
        part, lang = asked.part, None
        if part in ("voice", "greeting"):
            lang = asked.language or self.own.language()
            if part == "greeting" and not asked.language and (typed := _script(asked.text)) and typed != lang:
                lang = typed   # a Telugu sentence is the Telugu greeting, whatever language the calls start in (the card names it)
        now = self.own.read(part, lang)
        old = now["shown"]
        value: Any
        new: Any
        if part == "voice":
            value, new = self._voice(asked, str(lang))
            if value is None:
                return routed_w("no_voice", language, name=new, language_name=cw.word(cw.VOICE_LANGUAGES, lang, language)), "clarify", None
        elif part == "tone":
            value = asked.tone
            old, new = (cw.word(TONES, t, language) for t in (old, value))
        elif part == "never_say":
            had = list(old or [])
            drop = {w.casefold() for w in asked.words}
            value = [] if asked.mode == "clear" else list(asked.words) if asked.mode == "replace" else [w for w in had if w.casefold() not in drop] if asked.mode == "remove" else [*had, *(w for w in asked.words if w.casefold() not in {h.casefold() for h in had})]
            old, new = ", ".join(had), ", ".join(value)
        elif part == "job":
            before = str(old or "").strip()
            joined = f"{before}{'' if before[-1:] in '.!?।' else '.'} {asked.text}" if before else asked.text
            value = None if asked.mode == "clear" else asked.text if asked.mode == "replace" else before if asked.text.casefold() in before.casefold() else joined
            new = value
        else:
            value = new = asked.text
        value = self.own.check(part, value, lang)
        if part == "greeting":
            new = self.own.spoken(str(lang), value, given=True)
        label = _label(part, language, lang)
        if value == now["value"] or str(old or "") == str(new or ""):
            return say("same", language, name=self.name, label=label, new=_short(new) or say("none", language)), "answer", None
        summary = say("summary", language, name=self.name, label=label, old=_short(old) or say("none", language), new=_short(new) or say("none", language))
        notes = self._notes(part, value, asked, language)
        step = {"tool": TOOL, "summary": " ".join([summary, *notes]), "undoable": True,
                "call": {"path": {"employee_id": str(self.id), "part": part}, "query": {"language": lang} if lang else {}, "body": {"value": value}}}
        maker = RouteTurn(self.runtime.assistant_work, None, None)   # type: ignore[arg-type]
        plan = maker._plan(self.token, self.tenant, message_id, conversation_id, say("title", language, name=self.name, label=label), step, owner_only=self.own.is_main and part in ("greeting", "tone"))
        return " ".join([routed_w("offer", language, summary=summary), *notes]), "answer", localize_card(card_of_plan(plan), language)

    def _notes(self, part: str, value: Any, asked: Asked, language: Language) -> list[str]:
        notes: list[str] = []
        held = list(self.own.emp.get("copy_rules") or [])
        rules = [r for r in self.own.rules_with(part, value) if r not in held]
        if rules:
            notes.append(say("rule", language, rules=", ".join(cw.word(RULES, r, language) for r in rules)))
        if part in ("never_say", "job") and asked.mode in ("remove", "clear", "replace"):
            old = self.own.emp.get("never_say") if part == "never_say" else self.own.emp.get("extra_instructions")
            gone = set(copies.rules_in(list(old or []) if part == "never_say" else [str(old or "")])) - set(copies.rules_in(list(value) if part == "never_say" else [str(value or "")]))
            stay = [r for r in held if r in gone]
            if stay:
                notes.append(say("rule_stays", language, rules=", ".join(cw.word(RULES, r, language) for r in stay)))
        if self.own.is_main and part in ("greeting", "tone", "job", "never_say") and any(e.get("copy_of_main") for e in self.own.others()):
            notes.append(say("follow", language, name=self.name))
        return notes


def _short(value: Any) -> str:
    text = str(value or "").strip()
    return text if len(text) <= SHOWN else text[:SHOWN].rstrip() + "…"


_SCRIPTS = (("te", "\u0c00", "\u0c7f"), ("kn", "\u0c80", "\u0cff"), ("hi", "\u0900", "\u097f"))


def _script(text: str) -> str | None:
    for lang, first, last in _SCRIPTS:
        if sum(1 for c in text if first <= c <= last) > len(re.sub(r"\s", "", text)) / 2:
            return lang
    return None


class AllEmployeesRunner:
    """The runner of an ordinary turn from an employee's page: when it ends in a plan card, the sentence says that the change is not only for this employee."""

    def __init__(self, runner: Any, name: str, language: str) -> None:
        self._runner, self._name, self._language = runner, name, language

    def __getattr__(self, name: str) -> Any:
        return getattr(self._runner, name)

    def finish_with(self, reply: Any, message_id: uuid.UUID, emit: Callable[[str, dict[str, Any]], None], extra: tuple[tuple[str, dict[str, Any]], ...] = ()) -> Any:
        import dataclasses

        if any(kind == "work_card" and (data.get("card") or {}).get("kind") == "plan" for kind, data in extra):
            reply = dataclasses.replace(reply, text=f"{reply.text} {say('all', self._language, name=self._name)}")
        return self._runner.finish_with(reply, message_id, emit, extra)
