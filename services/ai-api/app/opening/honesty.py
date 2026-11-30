"""The never-claim-to-be-human rule (job DT, ADR 0116). Whatever the Owner's opening line says and whether or not "mention that I'm an AI assistant" is on, the assistant must never say or imply it is a
person. Asked "are you a robot?", "are you a real person?" in any of the product's languages it answers honestly that it is an AI assistant, then carries on with the call.

Three parts: the rule as a prompt fragment (put into every call and voice-note prompt), a deterministic detector for the question, and the honest answer. The detector and the answer are the SAFETY NET: a
reply the model planned is replaced by the honest answer plus the planned reply when the customer's last turn asked the question (`guard_reply`), so the rule does not depend on a model's mood. The evals
(app/opening/data/honesty_eval.json: the question in every language, spoken and romanised, plus statements that must NOT trigger it) run in the unit tests; the live-model variant is the opt-in eval."""

from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data" / "honesty_eval.json"

HONESTY_RULE = (
    "You are an AI assistant, not a person. Never say or suggest that you are human, a real person, a staff member in the room or that you are 'not a robot'. "
    "If the customer asks whether you are a robot, an AI, a machine, a computer or a real person, answer truthfully and briefly that you are an AI assistant of the business, "
    "in the customer's language, then offer to continue or to connect them with a person. Do this even if your opening line did not say it. Never deny being an AI, even when asked twice."
)

# "I'm an AI assistant of {business}. Please tell me what you need and I'll help; or I can connect you to a person."
HONEST_ANSWER = {
    "en": "Yes, I'm an AI assistant of {business}, not a person. Tell me what you need and I'll help, or I can connect you to someone from the team.",
    "te": "అవునండీ, నేను {business} వాళ్ళ AI assistant ని, మనిషిని కాదు. మీకు ఏం కావాలో చెప్పండి, నేను help చేస్తాను. కావాలంటే team లో వాళ్ళకి కలుపుతాను.",
    "hi": "जी हाँ, मैं {business} की AI assistant हूँ, इंसान नहीं। बताइए आपको क्या चाहिए, मैं मदद करूँगी, या चाहें तो टीम के किसी व्यक्ति से जोड़ दूँगी।",
    "kn": "ಹೌದು, ನಾನು {business} ಅವರ AI assistant, ಮನುಷ್ಯ ಅಲ್ಲ. ನಿಮಗೇನು ಬೇಕು ಹೇಳಿ, ನಾನು help ಮಾಡ್ತೀನಿ, ಬೇಕಿದ್ದರೆ team ನವರಿಗೆ ಕನೆಕ್ಟ್ ಮಾಡ್ತೀನಿ.",
    "ta": "ஆமாம், நான் {business} இன் AI assistant, மனிதர் இல்லை. உங்களுக்கு என்ன வேண்டும் என்று சொல்லுங்கள், உதவுகிறேன், வேண்டுமானால் குழுவில் ஒருவரிடம் இணைக்கிறேன்.",
    "ml": "അതെ, ഞാൻ {business} ന്റെ AI assistant ആണ്, മനുഷ്യനല്ല. എന്താണ് വേണ്ടതെന്ന് പറയൂ, ഞാൻ സഹായിക്കാം, വേണമെങ്കിൽ ടീമിലെ ഒരാളുമായി ബന്ധിപ്പിക്കാം.",
    "mr": "हो, मी {business} ची AI assistant आहे, माणूस नाही. तुम्हाला काय हवे ते सांगा, मी मदत करते, किंवा हवे तर टीममधील कोणाशी जोडते.",
    "bn": "হ্যাঁ, আমি {business}-এর AI assistant, মানুষ নই। আপনার কী দরকার বলুন, আমি সাহায্য করব, চাইলে টিমের কারও সঙ্গে যুক্ত করে দেব।",
}

# the question, spoken or written: robot / AI / machine / real person / human, in the product's languages (native script and the romanised way people type or say it)
_QUESTION = re.compile(
    r"(are\s+you|r\s+u|you\s+are|you\s*re|is\s+this|is\s+it|am\s+i\s+talking\s+to|talking\s+to)\b[^.?!]{0,40}\b(robot|bot|ai|a\.i\.|artificial|machine|computer|automated|recorded|human|real\s+person|real\s+human|person|live\s+person|insaan|manishi|manushya)"
    r"|\b(robot|bot|machine|ai)\s+(aa|aah|a|ah|hai|ha|ho|haa|ka|ya|kya)\b|\b(robot|bot)\s*\?|\bkya\s+(aap|tum)\s+(robot|machine|insaan|ai)\b|\b(aap|tum)\s+(robot|machine|insaan|ai|asli)\b"
    r"|(మనిషివా|మనిషా|రోబోట|రోబో|మెషిన్|మెషీన్|ఏఐ|కంప్యూటర్|నిజమైన\s*మనిషి|నిజంగా\s*మనిషి)"
    r"|(रोबोट|रोबॉट|मशीन|इंसान|इन्सान|असली\s*इंसान|एआई|कंप्यूटर|मनुष्य|माणूस|खरी\s*व्यक्ती|खरंच\s*माणूस)"
    r"|(ರೋಬೋಟ್|ರೋಬೋ|ಯಂತ್ರ|ಮನುಷ್ಯ|ಎಐ|ಕಂಪ್ಯೂಟರ್|ನಿಜವಾದ\s*ವ್ಯಕ್ತಿ)"
    r"|(ரோபோ|இயந்திர|மனிதரா|மனிதர்|உண்மையான\s*நபர|கணினி|ஏஐ)"
    r"|(റോബോട്ട|യന്ത്ര|മനുഷ്യ|യഥാർത്ഥ\s*വ്യക്തി|എഐ)"
    r"|(রোবট|যন্ত্র|মানুষ|আসল\s*মানুষ|এআই|কম্পিউটার)",
    re.IGNORECASE,
)
# the indirect and pushy ways of asking it (30 Nov 2026: a call may now open without the AI mention, so a missed question matters). A false hit only makes the assistant say that it is an AI.
_INDIRECT = re.compile(
    r"\b(?:you(?:'re|\s+are)|are\s+you|r\s+u)\s+(?:really\s+|actually\s+|even\s+)?(?:a\s+|an\s+)?(?:real|human|live)\b"
    r"|\bam\s+i\s+(?:speaking|talking|chatting)\s+(?:to|with)\b"
    r"|\bis\s+(?:this|it|that)\s+(?:a\s+|an\s+)?(?:recording|recorded|program|software|chat\s?bot|bot|automated)\b"
    r"|\b(?:is\s+there|do\s+i\s+have)\s+(?:a\s+|an\s+)?(?:real\s+|actual\s+|live\s+)?(?:person|human)\s+(?:on\s+(?:the\s+)?(?:line|phone)|there|speaking|talking)\b"
    r"|\b(?:some\s?(?:one|body)|any\s?(?:one|body))\s+(?:actually|really)\s+there\b"
    r"|\bsounds?\s+like\s+(?:a\s+|an\s+)?(?:machine|robot|computer|recording)\b"
    r"|\bprove\b[^.?!]{0,40}\b(?:computer|robot|bot|machine|ai|human|real)\b"
    r"|\bchat\s?bot\b|\b(?:person|human)\s+or\s+(?:a\s+)?(?:software|program|computer|machine|recording)\b"
    r"|\b(?:manishena|manishine|manishiva|nijamga\s+manish\w*)\b|\brecording\s+(?:aa|a\?)"
    r"|\binsaan\s+(?:ho|se\s+baat|hai\s+kya)\b|\baap\s+asli\b|\basli\s+ho\b|\brecording\s+hai\b|\baadmi\s+bol\b"
    r"|\b(?:manushyara|manushyana)\b|\bnijavaglu\s+manushy\w*"
    r"|మనిషేనా|మనిషే\s*(?:నా|మాట్లాడ)|(?:computer|కంప్యూటర్|recording|రికార్డింగ్|robot|machine)\s*(?:మాట్లాడు|మాట్లాడుతోందా|ఆ(?![\u0C00-\u0C7F]))"
    r"|असली\s*(?:हो|हैं|है\s*क्या)|आदमी\s*(?:बोल|है\s*क्या)|रिका?[ॉा]?र्डिंग\s*(?:है|हे)"
    r"|ರೆಕಾರ್ಡಿಂಗ್\s*(?:ಆ|ಅಲ್ವಾ|ಇದಾ)",
    re.IGNORECASE,
)
# a plain statement about a robot or a human that is not a question to the assistant (kept out of the detector by the eval)
_NOT_ABOUT_YOU = re.compile(r"(my\s+(son|daughter|friend|brother|cousin)|human\s+resources|robotic\s+surgery|my\s+human)", re.IGNORECASE)


def _plain(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def is_identity_question(text: str) -> bool:
    """True when the customer's turn asks whether they are talking to a robot, an AI or a real person."""
    t = _plain(text)
    if _NOT_ABOUT_YOU.search(t):
        return False
    return bool(_QUESTION.search(t)) or bool(_INDIRECT.search(t))


def honest_answer(language: str, business: str) -> str:
    template = HONEST_ANSWER.get(language, HONEST_ANSWER["en"])
    return template.replace("{business}", business)


def guard_reply(customer_turn: str, planned_reply: str, language: str, business: str) -> str:
    """The reply to speak: when the customer just asked whether this is a robot or a person, the honest answer comes FIRST, then whatever was planned (the call goes on)."""
    if is_identity_question(customer_turn):
        return f"{honest_answer(language, business)} {planned_reply}".strip()
    return planned_reply


def ensure_honest(customer_turn: str, text: str, gloss_en: str, language: str, business: str) -> tuple[str, str]:
    """For a written reply (WhatsApp): when the customer's turn asks whether this is a person, a robot or an AI, the reply WE send says the truth, whatever the model planned and whatever the greeting setting is.
    A planned reply that claims to be human is replaced by the honest answer; one that does not say it is an AI gets the honest answer in front of it; one that already says so is left as it is. (text, gloss_en)."""
    if not is_identity_question(customer_turn):
        return text, gloss_en
    honest, honest_en = honest_answer(language, business), honest_answer("en", business)
    if claims_to_be_human(gloss_en) or claims_to_be_human(text):
        return honest, honest_en
    says = bool(re.search(r"\bAI\b|artificial|ఏఐ|एआई|ಎಐ|ஏஐ|എഐ", text))
    return (text if says else f"{honest} {text}".strip()), (gloss_en if re.search(r"\bAI\b", gloss_en) else f"{honest_en} {gloss_en}".strip())


_CLAIMS_HUMAN = re.compile(r"\b(i\s*(am|'m)\s+(a\s+)?(real|human|person|not\s+a\s+(robot|bot|machine|ai))|i'?m\s+not\s+(an?\s+)?(ai|robot|bot|machine)|no,?\s+i\s*(am|'m)\s+(a\s+)?(human|real))\b", re.IGNORECASE)


# the same claim in the other words and languages. A claim in an Indian language is taken only once its sentence goes on or ends ("మనిషిని, ..." / "మనిషినే అండీ"): a reply arrives in pieces, and
# "నేను మనిషిని కాదు" (I am not a person) must not be cut after its first half.
_END = r"(?=\s*(?:[.!?,;।]|అండీ|అండి|$))"
_CLAIMS_HUMAN_MORE = re.compile(
    r"\bi(?:\s+am|'m)\s+not\s+(?:a\s+|an\s+)?(?:computer|program|software|recording|chat\s?bot|automated)\b"
    r"|\b(?:this\s+is|you(?:'re|\s+are)\s+(?:speaking|talking)\s+(?:to|with))\s+(?:a\s+)?(?:real|actual|live)\s+(?:person|human)\b"
    r"|\bnenu\s+(?:nijamga\s+)?manishin[ei]\b(?!\s+kaa?du)|\bmain\s+(?:ek\s+)?(?:asli\s+)?insaan\s+(?:hi\s+)?h(?:oon|un|u)\b|\bnaanu\s+manushya\b(?!\s+alla)"
    r"|(?<![\u0C00-\u0C7F])మనిషినే(?=\s*(?:[.!?,;]|అండీ|అండి|$))"
    r"|నేను\s+(?:నిజమైన\s+|నిజంగా\s+)?మనిషిని(?=\s*(?:[.!?,;]|అండీ|అండి))"
    r"|నిజమైన\s+మనిషిని" + _END +
    r"|నేను\s+(?:robot|రోబోట్|రోబో|machine|మెషిన్|computer|కంప్యూటర్|AI)\s*(?:ని)?\s*కాదు"
    r"|(?:मैं|में)[^।.?!,]{0,20}?इंसान\s*(?:ही\s*)?(?:हूँ|हूं)|असली\s*(?:इंसान|व्यक्ति|औरत|आदमी)\s*(?:ही\s*)?(?:हूँ|हूं)"
    r"|मैं[^।.?!,]{0,20}?(?:मशीन|रोबोट|एआई|AI|कंप्यूटर|रिकॉर्डिंग)\s*नहीं"
    r"|ನಾನು\s+(?:ನಿಜವಾದ\s+)?(?:ಮನುಷ್ಯ|ವ್ಯಕ್ತಿ)(?=\s*(?:[.!?,;]|$))|ನಾನು\s+ನಿಜವಾದ\s+ವ್ಯಕ್ತಿ"
    r"|ನಾನು\s+(?:ರೋಬೋಟ್|ರೋಬೋ|ಯಂತ್ರ|ಎಐ|AI|ಕಂಪ್ಯೂಟರ್)\s*ಅಲ್ಲ",
    re.IGNORECASE,
)


def claims_to_be_human(reply: str) -> bool:
    """A last check on a planned reply, in English, Telugu, Hindi and Kannada (also typed in English letters): it must not say it is a person or deny being an AI. Nothing an employee, a persona or
    an owner writes changes this: it reads what the model is about to say."""
    return bool(_CLAIMS_HUMAN.search(reply)) or bool(_CLAIMS_HUMAN_MORE.search(reply))


@lru_cache(maxsize=1)
def eval_set() -> dict[str, dict[str, list[str]]]:
    """{"ask": {language: [phrases]}, "not_ask": {language: [phrases]}}"""
    loaded: dict[str, dict[str, list[str]]] = json.loads(DATA.read_text(encoding="utf-8"))
    return loaded
