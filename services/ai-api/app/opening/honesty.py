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

from app.agents.register.address import clean

DATA = Path(__file__).resolve().parent / "data" / "honesty_eval.json"

HONESTY_RULE = (
    "You are an AI assistant, not a person. Never say or suggest that you are human, a real person, a staff member in the room or that you are 'not a robot'. "
    "If the customer asks whether you are a robot, an AI, a machine, a computer or a real person, answer truthfully and briefly that you are an AI assistant of the business, "
    "in the customer's language, then offer to continue; if they want a person from the team, they can say so. You cannot connect or transfer a call to anybody: never say that you will. "
    "Do this even if your opening line did not say it. Never deny being an AI, even when asked twice."
)

# "I'm an AI assistant of {business}, not a person. Tell me what you need. If you'd like someone from the team, just say so."
# 1 Dec 2026: no "I'll connect you" in any language, because no call can be passed to a person. Saying they want somebody from the team is what puts the call on "Needs you" (triggers.py).
# DRAFTS, NOT READ BY A NATIVE SPEAKER: every line except the English one.
HONEST_ANSWER = {
    "en": "Yes, I'm an AI assistant of {business}, not a person. Tell me what you need. If you'd like someone from the team, just say so.",
    "te": "అవునండీ, నేను {business} వాళ్ళ AI assistant ని, మనిషిని కాదు. మీకు ఏం కావాలో చెప్పండి. Team లో ఎవరితోనైనా మాట్లాడాలంటే, అలా చెప్పండి.",
    "hi": "जी हाँ, मैं {business} की AI assistant हूँ, इंसान नहीं। बताइए आपको क्या चाहिए। टीम के किसी व्यक्ति से बात करनी हो, तो बस बता दीजिए।",
    "kn": "ಹೌದು, ನಾನು {business} ಅವರ AI assistant, ಮನುಷ್ಯ ಅಲ್ಲ. ನಿಮಗೇನು ಬೇಕು ಹೇಳಿ. team ನವರ ಜೊತೆ ಮಾತಾಡಬೇಕಿದ್ದರೆ, ಹಾಗೆ ಹೇಳಿ.",
    "ta": "ஆமாம், நான் {business} இன் AI assistant, மனிதர் இல்லை. உங்களுக்கு என்ன வேண்டும் என்று சொல்லுங்கள். குழுவில் ஒருவருடன் பேச வேண்டுமானால், அப்படிச் சொல்லுங்கள்.",
    "ml": "അതെ, ഞാൻ {business} ന്റെ AI assistant ആണ്, മനുഷ്യനല്ല. എന്താണ് വേണ്ടതെന്ന് പറയൂ. ടീമിലെ ഒരാളോട് സംസാരിക്കണമെങ്കിൽ, അങ്ങനെ പറഞ്ഞാൽ മതി.",
    "mr": "हो, मी {business} ची AI assistant आहे, माणूस नाही. तुम्हाला काय हवे ते सांगा. टीममधील कोणाशी बोलायचे असेल, तर तसे सांगा.",
    "bn": "হ্যাঁ, আমি {business}-এর AI assistant, মানুষ নই। আপনার কী দরকার বলুন। টিমের কারও সঙ্গে কথা বলতে চাইলে, সেটা বলুন।",
}

# the question, spoken or written: is this a robot, an AI, a machine or a real person?
# 1 Dec 2026: the list of single words missed the commonest ways of asking in code-mixed speech ("మీరు AI ఆ?", "क्या आप AI हो?") and took any mention of a computer or a washing machine for the question.
# Now a word for a machine counts only where the sentence is about who is speaking: asked with a question ending, "talking to a ...", or said of "you" / "this" with nothing after it.
_NAT = {"te": "ఀ-౿", "hi": "ऀ-ॿ", "kn": "ಀ-೿", "ta": "஀-௿", "ml": "ഀ-ൿ", "bn": "ঀ-৿"}
# words that name an AI or a robot, in Latin letters and as the recogniser writes them in each script
_AI_WORD = (r"(?:(?<![A-Za-z0-9])(?:a\.?\s?i\.?|robot|bot|artificial\s+intelligence)(?![A-Za-z0-9])|ఏఐ|ఎఐ|రోబో(?:ట్)?|रोबोट|रोबॉट|एआई|ए\.आई\.|ರೋಬೋ(?:ಟ್)?|ಎಐ|ஏஐ|ரோபோ(?:ட்)?|എഐ|റോബോ(?:ട്ട്?)?|রোবট|এআই)")
# words that are also things a business sells or repairs
_THING_WORD = (r"(?:(?<![A-Za-z0-9])(?:computer|machine|recording|software|program(?:me)?)(?![A-Za-z0-9])|కంప్యూటర్|మెషిన్|మెషీన్|మిషన్|రికార్డింగ్|कंप्यूटर|कम्प्यूटर|मशीन|रिकॉर्डिंग|रिकार्डिंग|ಕಂಪ್ಯೂಟರ್|ಮೆಷಿನ್|ಯಂತ್ರ|ರೆಕಾರ್ಡಿಂಗ್|"
               r"கணினி|கம்ப்யூட்டர்|மெஷின்|இயந்திரம்?|ரெக்கார்டிங்|കമ്പ്യൂട്ടർ|മെഷീൻ|യന്ത്രം?|റെക്കോർഡിംഗ്|संगणक|কম্পিউটার|মেশিন|যন্ত্র|রেকর্ডিং)")
_VOICE = r"(?:\s*(?:voice|assistant|call|వాయిస్|అసిస్టెంట్|आवाज़?|वॉइस|असिस्टेंट|कॉल|కాల్|ಕಾಲ್|கால்|കോൾ|কল|ವಾಯ್ಸ್|ಧ್ವನಿ|குரல்|വോയ്സ്|ভয়েস))?"
# the ending that turns the word into a question, in each script and as people type it in Latin letters
_ASKED = (r"\s*(?:(?:ఆ|నా|యా|ేనా|ేనా\s*అండీ|వా|టా|ేమో)(?![ఀ-౿])|(?:हो|हैं|हूँ|आहात|आहेस)(?![ऀ-ॿ])|(?:ಆ|ನಾ|ಯಾ|ವಾ|ಅಲ್ವಾ|ಇರಬಹುದಾ)(?![ಀ-೿])|(?:ஆ|யா|வா|தானா|ா)(?![஀-௿])|ആണോ|ാണോ|മാണോ|\s*तो\s+नहीं(?:\s+(?:हो|हैं|है))?(?![ऀ-ॿ])|"
          r"(?:নাকি|কি)(?![ঀ-৿])|\s(?:aa|aah|ah|na|naa|ena|ya|ho|hain|aano|aana)(?![A-Za-z]))")
# "am I talking to a ...", "is a ... speaking", with the verb after the word, as the Indian languages put it
_TALKING = (r"\s*(?:(?:తో|తోనే)\s*మాట్లాడ|మాట్లాడు(?:తోం|తుం|తున్న)|(?:से)\s*(?:ही\s*)?(?:बात|बोल)|बोल\s*रह[ाी]\s*है|(?:ಜೊತೆ|ಹತ್ರ)\s*ಮಾತ|ಮಾತಾಡ್ತಿದೆ|(?:கிட்ட|உடன்|இடம்)\s*(?:தான்\s*)?பேச|பேசுது|(?:യോട്|നോട്)\s*(?:ആണോ\s*)?സംസാരി|(?:शी)\s*बोल|(?:র\s*সাথে|এর\s*সাথে)\s*কথা|"
            r"\s(?:tho|thone|se|jothe)\s+(?:matlad|maatlad|baat|bol|maathad|mathad)|\s(?:matladu|maatladu)(?:tund|thund|tond|thond))")
# "you" / "this" / "who is speaking", before the word
_ABOUT_THE_SPEAKER = (r"(?:మీరు|మీరేనా|నువ్వు|ఇది|ఇప్పుడు\s+మాట్లాడేది|మాట్లాడేది|మాట్లాడుతున్నది|మాట్లాడుతోంది|आप|तुम|यह|ये|कौन\s+बोल|ನೀವು|ನೀನು|ಇದು|நீங்க(?:ள்)?|நீ|இது|നിങ്ങൾ|നീ|ഇത്|तुम्ही|हे|हा|আপনি|তুমি|এটা|"
                     r"(?<![A-Za-z])(?:meeru|miru|nuvvu|idi|aap|tum|yeh|ye|neevu|neenu|idu|neenga|ningal)(?![A-Za-z]))")
# a word before a machine word that says it is a thing: a kind of machine, or somebody's own
_A_THING = (r"(?:washing|sewing|stitching|coffee|grinding|vending|gaming|billing|weighing|printing|embroidery|laptop|desktop|x-?ray|atm|new|old|your|my|our|which|any|వాషింగ్|కుట్టు|కొత్త|పాత|మీ|మా|ఏ|"
            r"वॉशिंग|वाशिंग|सिलाई|धोने\s+की|नया|नई|पुराना|आपका|आपकी|आपके|हमारा|हमारी|मेरा|कौनसा|कौन\s+सा|ವಾಷಿಂಗ್|ಹೊಸ|ಹಳೆ|ನಿಮ್ಮ|ನಮ್ಮ|ಯಾವ|வாஷிங்|புது|பழைய|உங்க(?:ள்)?|எங்க|എന്റെ|പുതിയ|পুরানো|নতুন|আপনার)")
_END_OF_CLAUSE = r"(?=\s*(?:$|[.?!।,;]|అండీ|అండి))"
_ENDS = r"(?=\s*(?:$|[?!.,।]|\b(?:or|right(?:\s+now)?|now|then|here|please|speaking|talking)\b))"
_WHO = r"(?:are\s+you|r\s+u|you\s+are|you\s*re|is\s+this|is\s+it|am\s+i\s+talking\s+to|talking\s+to)\s+(?:really\s+|actually\s+|even\s+)?(?:a\s+|an\s+|some\s+kind\s+of\s+)?"
_ALSO_SAID = r"(?:\s+(?:assistant|voice|call|system|message|calling|speaking|talking))?"
# English, and words that can only be about a person
_QUESTION = re.compile(
    rf"\b{_WHO}(?:robot|bot|ai|a\.i\.|artificial(?:\s+intelligence)?|human|real\s+person|real\s+human|live\s+person|insaan|manishi|manushya|computer|machine|automated|recorded|recording){_ALSO_SAID}{_ENDS}"
    r"|\b(?:are\s+you|am\s+i\s+talking\s+to)\s+a\s+person(?=\s*(?:$|[?!.]|\bor\b))"
    r"|\b(?:are\s+you|is\s+this|am\s+i\s+talking\s+to)\b[^.?!]{0,40}\b(?:real\s+person|real\s+human|live\s+person)\b"
    r"|\b(robot|bot)\s*\?|\bkya\s+(aap|tum)\s+(robot|insaan|ai)\b|\b(aap|tum)\s+(robot|insaan|asli)\b"
    r"|(మనిషివా|మనిషా|నిజమైన\s*మనిషి|నిజంగా\s*మనిషి)"
    r"|(इंसान|इन्सान|असली\s*इंसान|मनुष्य|माणूस|खरी\s*व्यक्ती|खरंच\s*माणूस)"
    r"|(ಮನುಷ್ಯ|ನಿಜವಾದ\s*ವ್ಯಕ್ತಿ)"
    r"|(மனிதரா|மனிதர்|உண்மையான\s*நபர)"
    r"|(മനുഷ്യ|യഥാർത്ഥ\s*വ്യക്തി)"
    r"|(মানুষ|আসল\s*মানুষ)",
    re.IGNORECASE,
)
_WORD_ASKED = re.compile(rf"{_AI_WORD}{_VOICE}{_ASKED}", re.IGNORECASE)
_WORD_TALKED_TO = re.compile(rf"(?:{_AI_WORD}|{_THING_WORD}){_VOICE}{_TALKING}", re.IGNORECASE)
_TALKS_LIKE = re.compile(rf"{_AI_WORD}{_VOICE}\s*(?:లాగా|లాంటి|మాదిరి|जैसा|जैसी|जैसे|की\s+तरह|ಥರ|ತರಹ)", re.IGNORECASE)
# of "you" or "this", with nothing after the word but a question ending ("है" only here: "does this have AI" is not the question)
# a recorded message, and the three ways of asking that a list of single words does not reach
_OTHER_WAYS = re.compile(
    r"(?:ఇది|మీరు)[^.?!।]{0,20}(?:record|రికార్డ్)\s*(?:చేసిందా|చేసినదా|చేసినది\s*ఆ|ayyinda)|(?:ये|यह|आप)[^.?!।]{0,15}रिक[ॉा]र्डिंग\s+(?:चल|बज)\s+रह[ीा]\s+है|"
    r"ఎవరు\s*,\s*(?:machine|computer|robot|మెషిన్|కంప్యూటర్)\s*ఆ(?![ఀ-౿])|\bis\s+this\s+some\s+(?:ai|a\.i\.|robot|bot)\b|\bdo\s+i\s+have\s+a\s+(?:real\s+)?person\s+(?:here|on)\b",
    re.IGNORECASE,
)
_OF_THE_SPEAKER = re.compile(
    rf"{_ABOUT_THE_SPEAKER}(?P<between>[^.?!।,;]{{0,25}}?)(?:{_AI_WORD}|{_THING_WORD}){_VOICE}(?:(?:{_ASKED}|\s*(?:है|आहे)(?![ऀ-ॿ])|\s+hai(?![A-Za-z]))(?:\s+(?:क्या|का|kya|ka))?{_END_OF_CLAUSE}|{_END_OF_CLAUSE})",
    re.IGNORECASE,
)
_NAMES_A_THING = re.compile(rf"(?:^|\s){_A_THING}(?:\s+\S+)?\s*$", re.IGNORECASE)


def _asks_about_a_machine(t: str) -> bool:
    if _WORD_ASKED.search(t) or _WORD_TALKED_TO.search(t) or _TALKS_LIKE.search(t) or _OTHER_WAYS.search(t):
        return True
    return any(not _NAMES_A_THING.search(m.group("between")) for m in _OF_THE_SPEAKER.finditer(t))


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
    r"|మనిషేనా|మనిషే\s*(?:నా|మాట్లాడ)"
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
    plain = clean(t)   # a "sir" or "madam" after the question does not change it (the product's own cleaner takes the words out, so they are not listed in this file)
    return bool(_QUESTION.search(plain)) or bool(_INDIRECT.search(t)) or _asks_about_a_machine(plain)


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
