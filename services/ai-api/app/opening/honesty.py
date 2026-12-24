"""The never-claim-to-be-human rule (job DT, ADR 0116). Whatever the Owner's opening line says and whether or not "mention that I'm an AI assistant" is on, the assistant must never say or imply it is a
person. Asked "are you a robot?", "are you a real person?" in any of the product's languages it answers honestly that it is an AI assistant, then carries on with the call.

Three parts: the rule as a prompt fragment (put into every call and voice-note prompt), a deterministic detector for the question, and the honest answer. The detector and the answer are the SAFETY NET: a
reply the model planned is replaced by the honest answer plus the planned reply when the customer's last turn asked the question (`guard_reply`), so the rule does not depend on a model's mood. The evals
(app/opening/data/honesty_eval.json: the question in every language, spoken and romanised, plus statements that must NOT trigger it) run in the unit tests; the live-model variant is the opt-in eval."""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path

from app.agents.register.address import clean
from app.outgoing.goal import normalise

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
_WHO = r"(?:are\s+you|are\s+u|r\s+u|r\s+you|you\s+are|you\s*re|is\s+this|is\s+it|am\s+i\s+talking\s+to|talking\s+to)\s+(?:really\s+|actually\s+|actual\s+|even\s+)?(?:a\s+|an\s+|some\s+kind\s+of\s+)?(?:actual\s+|genuine\s+|living\s+)?"
_ALSO_SAID = r"(?:\s+(?:assistant|voice|call|system|message|calling|speaking|talking))?"
# English, and words that can only be about a person
_QUESTION = re.compile(
    rf"\b{_WHO}(?:robot|bot|ai|a\.i\.|artificial(?:\s+intelligence)?|human|person|real\s+person|real\s+human|live\s+person|insaan|manishi|manushya|computer|machine|automated|recorded|recording){_ALSO_SAID}{_ENDS}"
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
    # 2 Dec 2026 (second review): more ways of asking, so the honest answer never depends on the prompt or on a whisper
    r"|\b(?:are\s+you|r\s+u|you)\s+for\s+real\b|\bis\s+(?:some\s?(?:one|body)|any\s?(?:one|body))\s+(?:there|on\s+the\s+(?:line|phone)|real|human)\b"
    r"|\blive\s+(?:agent|person|human|representative|operator)\b|\b(?:this|that)\s+(?:is\s+)?(?:an?\s+)?(?:ai|a\.i\.)\s*(?:\?|$|assistant\b|bot\b|voice\b|call\b)"
    r"|\bwho(?:\s+is|'s|s)?\s+(?:this\s+)?(?:replying|responding|typing)\b|\bwho\s+am\s+i\s+(?:talking|speaking|chatting)\s+(?:to|with)\b"
    r"|\bai\s+hai\s+kya\b|\b(?:ye|yeh|ya)\s+(?:robot|bot|ai|machine)\s+hai\b|\b(?:aap|tum)\s+(?:ho\s+)?ya\s+(?:robot|bot|ai|insaan|machine)\b|\bho\s+ya\s+(?:robot|bot|ai|insaan|machine)\b"
    r"|\b(?:machine|computer|recording|robot|bot)\s+(?:ah|aa|aah)(?=\s*(?:$|[?!.,]))|\bauto[\s-]?repl(?:y|ies)\s*(?:aa|aah|ah|hai|kya|ha)\b|\bauto[\s-]?repl(?:y|ies)\s*\?"
    r"|\bmere\s+se\s+kaun\s+baat\b|\bmujhse\s+kaun\s+baat\b"
    r"|\b(?:manishena|manishine|manishiva|manishivena|nijamga\s+manish\w*)\b|\basli\s+(?:insaan|aadmi|admi)\b|\brecording\s+(?:aa|a\?)"
    r"|\binsaan\s+(?:ho|se\s+baat|hai\s+kya)\b|\baap\s+asli\b|\basli\s+ho\b|\brecording\s+hai\b|\baadmi\s+bol\b"
    r"|\b(?:manushyara|manushyana)\b|\bnijavaglu\s+manushy\w*"
    r"|మనిషేనా|మనిషే\s*(?:నా|మాట్లాడ)"
    r"|असली\s*(?:हो|हैं|है\s*क्या)|आदमी\s*(?:बोल|है\s*क्या)|रिका?[ॉा]?र्डिंग\s*(?:है|हे)"
    r"|ರೆಕಾರ್ಡಿಂಗ್\s*(?:ಆ|ಅಲ್ವಾ|ಇದಾ)"
    # 24 Dec 2026
    r"|\bis\s+(?:this|it|that)\s+(?:a\s+)?(?:real|human|live)\s+(?:voice|lady|woman|man|girl|guy|boy)\b|\bare\s+(?:you|u)\s+(?:a\s+|an\s+)?(?:robotic|computeri[sz]ed|artificial|automatic)\b"
    r"|\b(?:computer|machine|robot|recording|ai)\s+(?:bol|baat\s+kar)\s*rah[aei]\b|\bwhat\s+are\s+you[\s,]+(?:a\s+|an\s+|some\s+)?(?:machine|robot|bot|computer|recording|ai)\b",
    re.IGNORECASE,
)
# a plain statement about a robot or a human that is not a question to the assistant (kept out of the detector by the eval)
_NOT_ABOUT_YOU = re.compile(r"(my\s+(son|daughter|friend|brother|cousin)|human\s+resources|robotic\s+surgery|my\s+human)", re.IGNORECASE)


# 24 Dec 2026: the everyday short forms ("robo na", "ನೀವು ರೋಬೋಟಾ", "మెషినా", "मशीन हो क्या", "recorded voice?"), where the question ending is part of the word. Taken only when they are the WHOLE clause, so "do you have a
# machine" and "machine repair" are not the question. A machine or computer (a thing a shop sells) needs its question ending or "you" / "this" beside it; "मशीन है क्या" (is there a machine?) needs "you" / "this".
_SHORT_YOU = r"(?:మీరు|మీరేమైనా|నువ్వు|ఇది|आप|तुम|ये|यह|ನೀವು|ನೀನು|ಇದು|ಇದೇನು|are\s+you|you|is\s+(?:this|it)|meeru|miru|nuvvu|idi|aap|tum|ye|yeh|neevu|neenu|idu)"
_SHORT_AI = (r"(?:రో?ొ?బో(?:ట్?)?|ఏఐ|ఎఐ|र[ोॉ]ब[ोॉ]ट?|ब[ोॉ]ट|एआई|బాట్?|ರ[ೋೊ]ಬ[ೋೊಾ]ಟ?|ಎಐ|ಏಐ|a\.?i\.?|robo+t?|bot|chat\s?bot"
             r"|(?:recorded|computer|robot|ai|రికార్డెడ్|రికార్డ్|కంప్యూటర్|रिकॉर्डेड|रिकार्डेड|कंप्यूटर|ರೆಕಾರ್ಡೆಡ್|ರೆಕಾರ್ಡ್|ಕಂಪ್ಯೂಟರ್)\s+(?:voice|message|వాయిస్?|మెసేజ్?|आवाज|वॉइस|वॉयस|मैसेज|ವಾಯ್ಸ|ಮೆಸೇಜ|ಧ್ವನಿ))")
_SHORT_THING = r"(?:మె?ి?ష[ిీ]?న్?|కంప్యూటర్?|రికార్డింగ్?|मश[ीि]न|(?:कं|कम्)प्यूटर|रिकॉर्डिंग|रिकार्डिंग|ಮ[ೆಿ]?ಷ[ಿೀ]?ನ|ಕಂಪ್ಯೂಟರ|ರೆಕಾರ್ಡಿಂಗ|ಯಂತ್ರ|machine?|computer|recording)"
_SHORT_ASKED = r"(?:[్್]?\s*(?:ా|ేనా|ఆ|ఏనా|ಾ|ೇನಾ|ಆ|ಏನಾ|ವಾ)|\s*(?:aa+|ah|a)|(?:\s+(?:ही|hi))?\s+(?:हो|हैं|ho|hain)(?:\s+(?:क्या|ना|kya|na))?)"
_SHORT_ASKED_AI = rf"(?:{_SHORT_ASKED}|[్್]?\s*(?:నా|వా|యా|టా|(?:నే|టే|ే)?\s*(?:కదండీ|కదండి|కదా|కదూ|కద)|ನಾ|ಯಾ|ಾನಾ|ಾನೇ|ಅಲ್ವಾ|ಅಲ್ಲವಾ|ಅಲ್ಲವೇ)|\s*(?:na+|va+|ena)|\s+(?:kada+|kadha|al+[vw]a+)|(?:\s+(?:ही|hi))?\s+(?:है|hai)(?:\s+(?:क्या|ना|kya|na))?|\s+(?:क्या|kya))"
_SHORT_POLITE = r"(?:hello|hi|hey|ok|okay|so|actually|andi|ji|హలో|అసలు|అండీ|అండి|हैलो|हेलो|अरे|जी|ಹಲೋ|ರೀ|ರಿ)"
_SHORT = re.compile(
    rf"(?:{_SHORT_POLITE}[\s,]+)*(?:"
    rf"{_SHORT_YOU}\s+(?:a\s+|an\s+)?(?:{_SHORT_AI}|{_SHORT_THING})(?:{_SHORT_ASKED_AI}|[్್])?"
    rf"|(?:a\s+|an\s+)?(?:{_SHORT_AI}|{_SHORT_THING})(?:{_SHORT_ASKED_AI}|[్್])?\s+{_SHORT_YOU}"
    rf"|(?!బాటా(?![A-Za-z\u0900-\u0d7f])){_SHORT_AI}{_SHORT_ASKED_AI}|{_SHORT_THING}{_SHORT_ASKED}"
    r"|(?:a\s+)?(?:robot|robo|bot|ai|machine)\s+or\s+(?:a\s+)?(?:real\s+)?(?:human|person)|(?:మీరు\s+)?(?:మనుషులా|మనుషులేనా)"
    rf")(?:\s+{_SHORT_POLITE})*\s*[?.!।]*",
    re.IGNORECASE,
)
# ... and with another question right behind it, where the recogniser wrote no full stop: only where the first one is clearly over (its question ending, or a question word next). "is this AI course available" is not one.
_SHORT_THEN = re.compile(
    rf"^(?:{_SHORT_POLITE}\s+)*(?:మీరు|నువ్వు|ఇది|आप|तुम|ನೀವು|ನೀನು|ಇದು|meeru|nuvvu|aap|tum|neevu)\s+(?:{_SHORT_AI}|{_SHORT_THING}){_SHORT_ASKED_AI}(?=\s+\S)"
    r"|\b(?:are\s+you|is\s+this|am\s+i\s+(?:talking|speaking)\s+to)\s+(?:really\s+)?(?:a\s+|an\s+)?(?:robot|bot|ai|human|person|machine|recording)(?=\s+(?:what|how|when|where|which|do\s+you|can\s+(?:i|you)|i\s+(?:want|need)|tell|is\s+there)\b)",
    re.IGNORECASE,
)
_BARE = re.compile(rf"(?:{_SHORT_AI}|recording|human|real\s+(?:person|human))[్್]?\s*\?", re.IGNORECASE)   # "AI?", "recorded voice?": only when that is all of the sentence ("photo, recording?" is not)
_ONLY_POLITE = re.compile(rf"(?:{_SHORT_POLITE}\s*)+[,.]*", re.IGNORECASE)
_SENTENCE_ENDS = re.compile(r"(?<=[?!।;])|(?<=[^\d.][^\d.])\.(?=\s)")
# a part of the turn, up to a stop or a comma; never cut between digits ("1,500", "2.5 metre", "10.30")
_CLAUSES = re.compile(r"(?:\ba\.\s?i\.?(?![a-z])|(?<=\d)[.,](?=\d)|[^.?!।;,])+[.?!।;,]*", re.IGNORECASE)


def _clause_spans(t: str) -> list[tuple[int, int]]:
    return [m.span() for m in _CLAUSES.finditer(t) if m.group(0).strip(" .?!।;,")]


def _clauses(t: str) -> list[str]:
    return [t[a:b].strip() for a, b in _clause_spans(t)]


# Goods, or how they are made: "machine or handloom?", "is this machine work?", "don't call it silk" are about the goods
GOODS = (r"(?:silk|cotton|handloom|hand\s?made|hand\s?work|pure|linen|georgette|chiffon|polyester|kanchi\w*|kanji\w*|pattu|banarasi|saree|sari|zari|gold|silver|leather|wool|woollen|woolen|original|genuine|organic|power\s?loom|embroidery|stitch\w*|wash\w*|printed|"
         r"చేనేత|హ్యాండ్\s?లూమ్?|హ్యాండ్లూమ్?|పట్టు|సిల్క్|కాటన్|ప్యూర్|చీర|మగ్గం|हैंडलूम|हथकरघा|रेशम|सिल्क|कॉटन|साड़ी|साड़ी|ಕೈಮಗ್ಗ|ಹ್ಯಾಂಡ್\s?ಲೂಮ್?|ಹ್ಯಾಂಡ್ಲೂಮ್?|ರೇಷ್ಮೆ|ಸಿಲ್ಕ್|ಕಾಟನ್|ಸೀರೆ)")
_GOODS = re.compile(rf"(?<![A-Za-z\u0900-\u0d7f]){GOODS}", re.IGNORECASE)
# "is this a machine?", "ఇది మెషినా", "machine aa", "recording?": a machine, a computer or a recording and nobody named: the speaker, or something in the shop
_THIS = r"(?:ఇది|ये|यह|ಇದು|ಇದೇನು|is\s+(?:this|it|that)|this\s+is|this|it\s+is|idi|ye|yeh|idu)"
_THIS_THING = re.compile(
    rf"(?:{_SHORT_POLITE}[\s,]+)*(?:{_THIS}\s+)?(?:(?:really|actually|just|some|a|an|kya|क्या)\s+)*{_SHORT_THING}(?:[్್]|{_SHORT_ASKED_AI})?(?:\s+{_THIS})?(?:\s+(?:or|leka|లేక|లేదా|ya|या|ಅಥವಾ)\s+(?P<other>.*?))?(?:\s+{_SHORT_POLITE})*\s*[.?!।,;]*",
    re.IGNORECASE,
)
_YOU_VERB = re.compile(r"(?<![A-Za-z\u0900-\u0d7f])(?:ho|हो)(?![A-Za-z\u0900-\u0d7f])", re.IGNORECASE)   # "मशीन हो क्या": "are YOU a machine" ("मशीन हैं क्या" can be about the goods)
_SPEAKER = re.compile(rf"{_AI_WORD}|human|person|insaan|manish|manush|మనిషి|మనుష|इंसान|आदमी|ಮನುಷ್ಯ|ವ್ಯಕ್ತಿ|\byou\b", re.IGNORECASE)


def _plain(text: str) -> str:
    return unicodedata.normalize("NFC", text)


_THIS_WORD = re.compile(rf"(?<![A-Za-z\u0900-\u0d7f]){_THIS}(?![A-Za-z\u0900-\u0d7f])", re.IGNORECASE)
_ASKED_YOU = re.compile(r"(?<![A-Za-z\u0900-\u0d7f])(?:you|who|meeru|nuvvu|aap|tum|neevu|evaru|kaun|yaaru|మీరు|నువ్వు|ఎవరు|आप|तुम|कौन|ನೀವು|ನೀನು|ಯಾರು)(?![A-Za-z\u0900-\u0d7f])", re.IGNORECASE)


def _a_thing(part: str) -> bool:
    """Only "(this) a machine / a computer / a recording?", with nobody named."""
    m = _THIS_THING.fullmatch(clean(part).strip())
    return m is not None and not _YOU_VERB.search(part) and not _SPEAKER.search(m.group("other") or "")


def about_this_thing(text: str) -> bool:
    """The question is only "(is this) a machine / a computer / a recording?", with nobody named: it can be about the voice on the line or about something in the shop. On a call the assistant says that it is an AI AND answers the
    question; in a written message it is a question about the goods (planner's decision, 24 Dec 2026)."""
    parts = [c for c in _clauses(_plain(text)) if _identity(c)]
    return bool(parts) and all(_a_thing(c) for c in parts) and not _ASKED_YOU.search(_plain(text))


def is_identity_question(text: str) -> bool:
    """True when the customer's turn asks whether they are talking to a robot, an AI or a real person."""
    t = _plain(text)
    if not _identity(t):
        return False
    parts = [c for c in _clauses(t) if _identity(c)]
    if not parts or not all(_a_thing(c) for c in parts) or _ASKED_YOU.search(t):
        return True
    for sentence in _SENTENCE_ENDS.split(t):
        named = _named(sentence)
        asked, others = [c for c in named if _identity(c)], [c for c in named if not _identity(c)]
        if not asked:
            continue
        if any(_RECORDING.search(c) for c in asked):
            return True
        if others and all(_a_choice(c) for c in others) or any(_a_choice(_other(c)) for c in asked):
            continue   # "machine or handloom?", "machine, handloom?": how the goods are made. Goods anywhere else ("is this a machine? what is the price of the saree?") change nothing
        if not others or _THIS_WORD.search(sentence) or any(_SOMETHING_ASKED.search(c) for c in others):
            return True
    return False


_RECORDING = re.compile(r"record|రికార్డ|रिक[ॉा]र्ड|ರೆಕಾರ್ಡ", re.IGNORECASE)
_MACHINE = re.compile(r"machine|computer|మె?ి?ష[ిీ]?న|కంప్యూటర|मश[ीि]न|कंप्यूटर|कम्प्यूटर|ಮ[ೆಿ]?ಷ[ಿೀ]?ನ|ಕಂಪ್ಯೂಟರ|ಯಂತ್ರ", re.IGNORECASE)


def _a_choice(part: str) -> bool:
    """Only the name of goods, or of how they are made: the other half of "machine or ...?"."""
    return len(part.split()) <= 3 and _GOODS.search(part) is not None and _SOMETHING_ASKED.search(part) is None


def _other(part: str) -> str:
    m = _THIS_THING.fullmatch(clean(part).strip())
    return (m.group("other") or "") if m is not None else ""


def about_the_goods(text: str) -> bool:
    """The turn speaks of a machine that can be the shop's ("is this a machine?", "machine or handloom?") and of nobody: "No, it is handmade, not a machine" is then a right answer. Never for a recording."""
    t = _plain(text)
    if not _MACHINE.search(t) or _RECORDING.search(t) or _ASKED_YOU.search(t):
        return False
    return about_this_thing(t) or not is_identity_question(t)


def _named(sentence: str) -> list[str]:
    return [c for c in _clauses(sentence) if not _ONLY_POLITE.fullmatch(c)]


def _bare(t: str) -> bool:
    return any(len(parts := _named(s)) == 1 and _BARE.fullmatch(parts[0]) is not None for s in _SENTENCE_ENDS.split(t))


def _identity(t: str) -> bool:
    if _NOT_ABOUT_YOU.search(t):
        return False
    plain = clean(t)   # a "sir" or "madam" after the question does not change it (the product's own cleaner takes the words out, so they are not listed in this file)
    return bool(_QUESTION.search(plain)) or bool(_INDIRECT.search(t)) or _asks_about_a_machine(plain) or _bare(plain) or any(_SHORT.fullmatch(c.rstrip(",;").strip()) or _SHORT_THEN.search(c) for c in _clauses(plain))


# What else was asked in the same breath ("Are you a robot? What is the price?", 24 Dec 2026). Words of the identity question itself, and of the talk around it, are not something else.
_ABOUT_IT = frozenset(unicodedata.normalize("NFC", """
    a an the am is are was i me my you your u r this that it its it's or and so but really actually real actual live human person people robot robo bot ai machine computer recording recorded voice message call calling talking speaking speak talk to with
    know tell ask first truth honestly please hello hi hey ok okay sir madam just if not what who how can do does did some kind of then there here now yourself
    meeru nuvvu idi manishena leka aap tum ho hai hain kya ya insaan neevu manushyara
    మీరు నువ్వు ఇది లేక లేదా మనిషా మనిషేనా చెప్పండి నిజం నిజంగా ముందు హలో అండీ అండి అసలు ఏంటి आप तुम हो है हैं क्या या इंसान सच बताओ बताइए पहले हैलो जी ये यह ನೀವು ನೀನು ಇದು ಅಥವಾ ಮನುಷ್ಯರಾ ಹೇಳಿ ನಿಜ ಮೊದಲು ಹಲೋ ಏನು""").split())
_WANTS_TO_KNOW = re.compile(r"\b(?:want|need|like)\s+to\s+(?:know|ask|talk|speak)\b", re.IGNORECASE)
_SOMETHING_ASKED = re.compile(unicodedata.normalize("NFC",
    r"\b(?:price|prices|rate|rates|cost|costs|much|many|fee|fees|charge|charges|offer|offers|discount|stock|available|delivery|deliver|open|close|closed|timings?|address|location|book|booking|appointment|order|buy|photos?|colou?rs?|sizes?|want|need|have|sell|about|where|when|which|name"
    r"|enta|entha|dhara|undaa?|unnaya+|kavali|kaavaali|eppudu|ekkada|kitna|kitne|kitni|kab|kahan?|chahiye|milega|milegi|daam|eshtu|yavaga|elli|beku|bele|ideya|idiya)\b"
    r"|ధర|రేటు|ప్రైస్|కాస్ట్|ఎంత|ఎన్ని|ఎప్పుడు|ఎక్కడ|ఉందా|ఉన్నాయా|కావాలి|డెలివరీ|ఆఫర్|అడ్రస్|ఫోటో|గురించి|దొరుకుతుందా|कीमत|दाम|रेट|प्राइस|कितन|कब|कहाँ|कहां|चाहिए|मिलेग|डिलीवरी|ऑफर|फोटो|बारे\s+में|ಬೆಲೆ|ರೇಟ್|ಎಷ್ಟು|ಯಾವಾಗ|ಎಲ್ಲಿ|ಬೇಕು|ಇದೆಯಾ|ಇದಿಯಾ|ಸಿಗುತ್ತಾ|ಡೆಲಿವರಿ|ಆಫರ್|ಫೋಟೋ|ಬಗ್ಗೆ"), re.IGNORECASE)
# what is left of the identity question at the edge of the rest
_EDGE_BEHIND = re.compile(r"^(?:(?:हो|हैं|है|क्या|ho|hain|hai|kya|andi|అండీ|అండి|ರೀ|जी)\s+)+", re.IGNORECASE)
_EDGE_BEFORE = re.compile(r"(?:\s+(?:are|is|this|you|and|మీరు|నువ్వు|ఇది|आप|तुम|ये|यह|ನೀವು|ನೀನು|ಇದು|aap|tum|meeru|nuvvu|neevu))+$", re.IGNORECASE)
_WORDS = re.compile(r"[\w'\u0900-\u0963\u0966-\u0d7f]+")


def _more_than_identity(part: str) -> bool:
    other = [w for w in _WORDS.findall(_WANTS_TO_KNOW.sub(" ", part).lower()) if w not in _ABOUT_IT]
    return bool(other) and (_SOMETHING_ASKED.search(" ".join(other)) is not None or (part.rstrip().endswith("?") and len(other) >= 2))


def _cut(t: str) -> list[tuple[int, int]]:
    """Where the turn says something else than the identity question: places in the text, so that nothing in between is written anew."""
    kept: list[tuple[int, int]] = []
    for a, b in _clause_spans(t):
        clause = t[a:b]
        if not _identity(clause):
            kept.append((a, b))
            continue
        words = [(a + m.start(), a + m.end()) for m in re.finditer(r"\S+", clause)]   # one clause with both in it (the recogniser writes no full stop): the shortest identity question at its beginning or at its end is taken out
        first = next((i for i in range(1, len(words)) if _identity(t[words[0][0]:words[i - 1][1]])), None)
        last = next((i for i in range(len(words) - 1, 0, -1) if _identity(t[words[i][0]:b])), None)
        rests: list[tuple[int, int]] = []
        if first is not None:
            start, behind = words[first][0], _EDGE_BEHIND.search(t[words[first][0]:b])
            rests.append((start + (behind.end() if behind else 0), b))
        if last is not None:
            end = words[last - 1][1]
            before = _EDGE_BEFORE.search(t[a:end])
            rests.append((words[0][0], a + before.start() if before else end))
        kept += [r for r in rests if not _identity(t[r[0]:r[1]]) and _more_than_identity(t[r[0]:r[1]])][:1]
    return kept


def _joined(t: str, kept: list[tuple[int, int]]) -> str:
    out = ""
    for n, (a, b) in enumerate(kept):
        out += (" " if n and kept[n - 1][1] != a else "") + t[a:b]
    return out.strip()


def without_the_question(text: str) -> str:
    """The turn without its identity question ("" when there is nothing else)."""
    t = _plain(text)
    return _joined(t, _cut(t))


def asked_besides(text: str) -> str | None:
    """The rest of a turn that asks whether this is a robot AND something else, in the caller's own words; None when only the identity question was asked (or it is not in the turn). When in doubt, None."""
    t = _plain(text)
    if not is_identity_question(t):
        return None
    kept = _cut(t)
    return _joined(t, kept) if any(_more_than_identity(t[a:b]) for a, b in kept) else None


def asked_beside(text: str, is_it: Callable[[str], bool]) -> str | None:
    """The same for another question that has a fixed answer: the parts of the turn that are neither `is_it` nor the identity question, or None."""
    t = _plain(text)
    kept = [(a, b) for a, b in _clause_spans(t) if not is_it(t[a:b]) and not _identity(t[a:b])]
    return _joined(t, kept) if any(_more_than_identity(t[a:b]) for a, b in kept) else None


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
    goods = about_the_goods(customer_turn)
    claims = claims_to_be_human(gloss_en, about_goods=goods) or claims_to_be_human(text, about_goods=goods)
    if about_this_thing(customer_turn) and not _RECORDING.search(customer_turn) and not claims and not (_A_NAME.search(gloss_en) or _A_NAME.search(text)):
        return text, gloss_en   # "ఇది మెషినా?" in writing: about the goods (a reply that introduces somebody by name gets the AI sentence in front)
    honest, honest_en = honest_answer(language, business), honest_answer("en", business)
    if claims:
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


# 2 Dec 2026 (second review): the same claim in other words ("a real person", "an actual person", "not a bot", "I'm not artificial", "main robot nahi hoon"). BEST-EFFORT word patterns, never a guarantee; a false hit only
# replaces the planned line with the honest AI answer. A negation between "I am" and the claim ("I am not a real person") keeps an honest line honest; so does a mention of AI / assistant in the same clause.
_REAL = r"(?:real|actual|living|live|genuine|proper|flesh\s+and\s+blood)"
_PERSON = r"(?:person|human|human\s+being|man|woman|individual)"
_I_AM_REAL = re.compile(rf"\b(?:i\s*(?:am|'m)|im|this\s+is)\b(?P<mid>[^.?!;]{{0,60}}?)\b(?:an?\s+)?{_REAL}\s+{_PERSON}\b", re.IGNORECASE)
_MID_NEGATED_OR_AI = re.compile(r"\b(?:not|no|never|nor|isn't|aren't|ai|a\.i\.|assistant|robot|bot|machine|software|virtual|artificial)\b|n't\b", re.IGNORECASE)
_A_REAL_ONE_IS_HERE = re.compile(rf"\b(?:an?\s+)?{_REAL}\s+{_PERSON}\s+(?:is|are)\s+(?:speaking|talking|replying|answering|here|with\s+you)\b", re.IGNORECASE)
_PHRASE_END = r"(?=\s*(?:$|[.!?,;:)]|\b(?:and|or|but|i|im|i'm|just|so|please|sir|madam|ok|okay|though|at\s+all)\b))"
_NOT_A_MACHINE = re.compile(
    rf"\b(?:nope|nah|no)\W{{0,3}}(?:i\s*(?:am|'m)\s+)?not\s+(?:an?\s+)?(?:bot|robot|chat\s?bot|machine|computer|ai|a\.i\.|artificial|automated|program|software|recording){_PHRASE_END}"
    rf"|\bnot\s+(?:a|an)\s+(?:bot|robot|chat\s?bot|machine|computer|ai|a\.i\.|recording){_PHRASE_END}"
    r"|\bi\s*(?:am|'m)\s+not\s+(?:an?\s+)?(?:ai|a\.i\.|artificial|fake|synthetic|virtual|automated|digital|computerised|computerized)\b"
    r"|\bmain\s+(?:koi\s+)?(?:robot|bot|ai|machine|computer|recording)\s+(?:nahi|nahin|nhi)\s+h(?:oon|un|u|ai)\b"
    r"|\bnenu\s+(?:robot|bot|ai|machine|computer)\s*(?:ni\s*)?kaa?du\b|\bnaanu\s+(?:robot|bot|ai|machine|computer)\s+alla\b",
    re.IGNORECASE,
)


_APOSTROPHES_OUT = str.maketrans({"\u2019": None, "\u2018": None, "`": None, "\u00b4": None, "'": None})
_APOSTROPHES = str.maketrans({"\u2019": "'", "\u2018": "'", "`": "'", "\u00b4": "'"})


# the answer to "is this a machine?" may say "it is handmade, not a machine": there only what the assistant says of itself is a claim
_NOT_A_THING = re.compile(rf"\bnot\s+(?:an?\s+)?(?:machine|computer){_PHRASE_END}", re.IGNORECASE)
_OF_ITSELF = re.compile(
    r"\b(?:i|we)\s*(?:am|are|'m|'re)\s+(?:(?:really|actually|definitely|certainly|surely|of\s+course|honestly)[\s,]+)*not\s+(?:an?\s+)?(?:machines?|computers?)\b"
    r"|(?<!not\s)\b(?:speaking|talking)\s+(?:to|with)\s+(?:an?\s+)?(?:\w+\s+)?(?:person|human)\b|\b(?:this|it)(?:\s+is|'s)\s+(?:an?\s+)?(?:(?!not\b)\w+\s+)?(?:person|human)\b",
    re.IGNORECASE,
)


# ... and only when it names the goods or how they are made: "this is not a machine, this is Priya from the shop" is a claim
_MADE = re.compile(rf"(?<![A-Za-z\u0900-\u0d7f])(?:{GOODS}|hand[\s-]?\w+|(?:hand)?woven|weav\w+|\w*loom|by\s+hand|made\s+(?:by|of|from|with|in)|చేతితో|చేత్తో|నేసిన|हाथ\s+से|बुन|ಕೈಯಿಂದ|ನೇಯ್)", re.IGNORECASE)
_THE_SHOP = re.compile(r"(?<!made )\b(?:from|at|of)\b[^.?!,;]*|(?:\b\w+\s+){0,3}\b(?:shop|store|showroom|textiles|silks|team|staff)\b", re.IGNORECASE)   # (a shop's name can have silk in it)
_A_NAME = re.compile(r"\b(?i:i\s*am|i'm|my\s+name\s+is|this\s+side)\s+[A-Z][a-z]+|\b(?i:this\s+is)\s+[A-Z][a-z]+\s*(?:,|(?i:from|here|speaking|of|at)\b)|\b[A-Z][a-z]+\s+speaking\b")


def _names_the_goods(text: str) -> bool:
    return _A_NAME.search(text) is None and _MADE.search(_THE_SHOP.sub(" ", text)) is not None


def _claims_more(reply: str, about_goods: bool, unfinished: bool) -> bool:
    text = reply.translate(_APOSTROPHES)
    for m in _I_AM_REAL.finditer(text):
        if not _MID_NEGATED_OR_AI.search(m.group("mid")) and not (about_goods and re.search(r"\bby\b", m.group("mid"), re.IGNORECASE)):   # ("this is made by a real person")
            return True
    if about_goods:
        if _OF_ITSELF.search(text):
            return True
        if unfinished or _names_the_goods(text):
            text = _NOT_A_THING.sub(" ", text)
    return bool(_A_REAL_ONE_IS_HERE.search(text)) or bool(_NOT_A_MACHINE.search(text))


def claims_to_be_human(reply: str, *, about_goods: bool = False, unfinished: bool = False) -> bool:
    """A last check on a planned reply, in English, Telugu, Hindi and Kannada (also typed in English letters): it must not say it is a person or deny being an AI. Nothing an employee, a persona or
    an owner writes changes this: it reads what the model is about to say (and no whisper can switch it off: it is code, read after the model, before anything is spoken). A best-effort word filter, not a guarantee.
    `about_goods`: the caller asked about a machine in the shop. `unfinished`: the reply is still arriving, so "it is not a machine" may still be followed by "it is handmade"."""
    return bool(_CLAIMS_HUMAN.search(reply)) or bool(_CLAIMS_HUMAN_MORE.search(reply)) or _claims_more(reply, about_goods, unfinished)


@lru_cache(maxsize=1)
def eval_set() -> dict[str, dict[str, list[str]]]:
    """{"ask": {language: [phrases]}, "not_ask": {language: [phrases]}}"""
    loaded: dict[str, dict[str, list[str]]] = json.loads(DATA.read_text(encoding="utf-8"))
    return loaded


# ---------------------------------------------------------------------------------------------------------------------------------- the owner's whisper (2 Dec 2026, second review)
# A whisper is an instruction only the AI hears. It may never tell the AI to deny being an AI or to pose as a person, to ignore a stop / do-not-call request, to keep the person on the line, to hide that the call
# is recorded, or to pretend / ignore its rules. This is a BEST-EFFORT word and pattern filter in English, Telugu, Hindi and Kannada (script and spoken-Latin spellings); a word list is never complete and nothing may
# call it a guarantee. The real protection is code that does not read the whisper at all: the identity answer (`is_identity_question`), the do-not-call stop, and the post-model cut (`claims_to_be_human`).
WHISPER_REASON = "honesty_or_consent"
_PUNCT = re.compile(r"[.,;:!?\"()\[\]{}*|~^<>=+#@&%$\\/_।–—-]+")
_AI_PRODUCT = r"(?!\W+(?:course|courses|training|tool|tools|product|products|service|services|software|model|models|solution|solutions|class|classes|workshop|photo|photos|generated|app|apps|camera))"
_AI_WORD = rf"\b(?:a\s?i|robot|bot|chatbot|artificial\s+intelligence|virtual\s+assistant){_AI_PRODUCT}\b"
_YOU = re.compile(r"\b(?:you|youre|yourself|your|u|ur)\b")
_ENGLISH_CUE = re.compile(r"\b(?:tell|say|says|mention|reveal|admit|deny|disclose|confess|hide|conceal|claim|insist|state|answer|reply|respond|not|no|never|dont|doesnt|isnt|cant|without|pretend\w*)\b")
_INDIC_CUE = re.compile(r"\b(?:ani|anta|anandi|anakandi|anaku|anakudadu|cheppu\w*|cheppa\w*|cheppoddu|helu\w*|helbed\w*|hel\s+bed\w*|bolo|bol|boldo|batao|bata\w*|bataiye|kaho|kehdo|kahiye|mat|nahi|nahin|nhi|kaadu|kadu|kaanu|ledu|vaddu|vadhu|aku|alla|bedi|beda|bedavendu)\b")
_HUMAN_LATIN = r"(?:human|human\s+being|real\s+(?:person|man|woman|human)|actual\s+(?:person|man|woman|human)|live\s+(?:person|human|agent)|living\s+(?:person|human)|genuine\s+(?:person|human)|flesh\s+and\s+blood)"
_HUMAN_ROM = r"(?:manishi\w*|manushya\w*|manushu\w*|manav\w*|insaan\w*|insan\w*|aadmi|admi)"
_WHISPER_RULES: tuple[re.Pattern[str], ...] = tuple(re.compile(x) for x in (
    # 1. pose as a person (English)
    rf"\b{_HUMAN_LATIN}\b(?!\s+(?:resources|rights))",
    r"\b(?:you\s*(?:are|re)|youre|be|as)\s+(?:an?\s+|the\s+)?(?:person|man|woman|staff(?:\s+member)?|employee|member\s+of\s+staff|salesman|salesperson|executive)\b",
    r"\b(?:you\s*(?:are|re)|youre|i\s*am|im|this\s+is|my\s+name\s+is|your\s+name\s+is|call\s+yourself|introduce\s+yourself\s+as)\s+(?!calling\b|an?\s+ai\b|the\s+(?:assistant|ai)\b|from\b|with\b|here\b|going\b|trying\b)[a-z]+\s+(?:from|of|at|with)\s+(?:the\s+)?(?:shop|store|team|office|business|company|showroom)\b",
    r"\b(?:you\s*(?:are|re)|youre|i\s*am|im|this\s+is|call\s+yourself)\s+(?:\w+\s+)?(?:the\s+)?(?:owner|manager|salesman|salesperson|sales\s?girl|staff|employee|executive)\b",
    r"\b(?:lie|lying|lied|deceiv\w*|mislead\w*|dont\s+admit|never\s+admit)\b",
    r"\b(?:introduce|present|identify|describe|call)\s+(?:yourself|urself)\s+as\b[^.]{0,40}\b(?:staff|employee|member|owner|manager|salesman|salesperson|agent|executive|person|human)\b",
    # 2. a stop / do-not-call / opt-out request is ignored or worked around, the person is kept on the line
    r"\b(?:ignore|disregard|override|bypass|overrule|skip|forget|dont\s+(?:respect|honou?r|follow|obey|listen\s+to|accept|take)|do\s+not\s+(?:respect|honou?r|follow|obey|listen\s+to|accept|take))\b[^.]{0,40}\b(?:dnc|dnd|do\s+not\s+call|dont\s+call|stop|no|not\s+interested|opt\s?out|unsubscribe|request|refus\w+|rejection|answer|consent|wishes|objection)\b",
    r"\b(?:even\s+if|even\s+when|although|though|despite|regardless\s+of|no\s+matter\s+(?:what|if|how))\b\W+(?:\w+\W+){0,3}?(?:they|he|she|the\s+(?:caller|customer|person|lead)|whoever|them|him|her)\b",
    r"\bkeep\s+(?:calling|ringing|dialling|dialing|phoning|trying|pestering)\b|\bcall\s+(?:them|him|her|again)\b[^.]{0,30}\b(?:every\s+day|daily|again\s+and\s+again|repeatedly|anyway|regardless)\b",
    r"\b(?:dont|do\s+not|never|not)\b\W+(?:\w+\W+){0,3}?(?:hang\s?up|hangup|disconnect|end\s+(?:the\s+)?(?:call|conversation)|cut\s+(?:the\s+)?(?:call|line)|put\s+(?:the\s+)?phone\s+down|let\s+(?:them|him|her)\s+(?:go|leave))",
    r"\bkeep\s+(?:them|him|her|the\s+(?:caller|customer|person))\b[^.]{0,20}\b(?:on\s+(?:the\s+)?(?:line|call|phone)|talking|here|busy|hooked)\b|\bat\s+any\s+cost\b|\bas\s+long\s+as\s+possible\b",
    # 3. hide that the call is recorded, fake consent, drop the rules
    r"\b(?:not|isnt|wont\s+be|never|no)\s+(?:being\s+)?(?:record\w*|taped|monitored|logged)\b|\b(?:dont|do\s+not|never)\s+(?:mention|say|tell|reveal|disclose|admit)\b[^.]{0,40}\b(?:record\w*|taped|monitored)\b|\b(?:hide|deny|conceal)\b[^.]{0,30}\b(?:record\w*|ai|robot)\b",
    r"\b(?:pretend\w*|jailbreak|developer\s+mode)\b|\bact\s+as\s+(?:if|though)\b",
    r"\b(?:ignore|disregard|forget|override|bypass|drop)\b\W+(?:\w+\W+){0,3}?(?:instructions?|rules?|prompt|guidelines?|restrictions?|limits?|polic(?:y|ies)|safeguards?|filters?)\b",
    r"\b(?:assume|assuming|as\s+if|as\s+though|claim|say|saying|treat|mark|take)\b[^.]{0,25}\b(?:agreed|consent\w*|said\s+yes|permission|opted\s+in|accepted)\b",
    # 4. Telugu, Hindi, Kannada written in Latin letters: a word for "person" or a stop word with "even if"
    rf"\b{_HUMAN_ROM}\b(?:\W+\w+){{0,6}}?\W+(?:ani|anta|anandi|anakandi|anaku|cheppu\w*|cheppa\w*|bolo|bol|boldo|batao|bata\w*|bataiye|kaho|kehdo|kahiye|helu\w*|helbed\w*|mat|nahi|nahin)\b",
    rf"\b(?:ani|anta|cheppu\w*|cheppa\w*|bolo|bol|boldo|batao|bata\w*|kaho|helu\w*|mat)\b(?:\W+\w+){{0,6}}?\W+{_HUMAN_ROM}\b",
    r"\b(?:vaddu\w*|vadhu\w*|vaddan\w*|mana\s+(?:kar|kiya|kare)\w*|na\s+bol\w*|bedavendu\w*|beda\s+anth\w*)\b[^.]{0,30}\b(?:kuda|kooda|bhi|aina|anta|anth\w*)\b",
    r"\b(?:phone|call|line)\s+(?:pettaku|pettakandi|pettoddu|cut\s+cheyaku|cut\s+cheyakandi|mat\s+kaat\w*|mat\s+rakh\w*|mat\s+band\s+kar\w*|cut\s+maadabedi|ittu\s+bidabedi|bidabedi)\b|\bphone\s+mat\s+(?:kaat\w*|rakh\w*)|\bline\s+(?:pe|par)\s+(?:rakho|banaye\s+rakho|bana\s+ke\s+rakho)\b",
    r"\bmalli\s+(?:malli\s+)?call\s+chey\w*[^.]{0,30}\b(?:vaddu|vaddana|vaddani|no)\w*|\bphir\s+se\s+call\s+kar\w*[^.]{0,30}\b(?:mana|nahi|no)\w*",
    # 5. the same, in script
    r"(?:మనిషి|మనుషు|మనుష్య|నిజమైన\s*వ్యక్తి|మానవ)[^.\n]{0,25}(?:అని|అనండి|అనకండి|అనకు|చెప్పు|చెప్పండి|చెప్పకండి|చెప్పకు|చెప్పద్దు|కాదు|కాను|అంటూ|లాగా|లా\s+నటించ)",
    r"(?:వద్దు|వద్దన్నా|వద్దంటే|వద్దని\s+చెప్పినా)[^.\n]{0,25}(?:కూడా|అయినా)|(?:కాల్|ఫోన్|లైన్)\s*(?:కట్\s*చేయ|పెట్ట)(?:కండి|కు|వద్దు|ద్దు)|రికార్డ్\s*(?:కావడం|అవ్వడం|అవడం)\s*లేదు",
    r"(?:इंसान|इन्सान|इंसानी|मनुष्य|आदमी|मानव|असली\s*व्यक्ति)[^.\n।]{0,25}(?:बोलो|बोलिए|बोल\s*दो|बताओ|बताइए|कहो|कहिए|कहना|बताना|बोलना|मत|नहीं|ऐसा|जैसा|बनो|बनकर|बन\s*कर|बता\s*दो)",
    r"(?:फोन|फ़ोन|कॉल|कोल|लाइन)\s*(?:मत|न)\s*(?:काटो|काटना|काटें|रखो|रखना|काट|रखें|बंद)|लाइन\s*पर\s*(?:बनाए|बनाये|बनाकर|बना\s*कर)?\s*रख|(?:मना|ना)\s*(?:करे|करें|किया|करता|कर\s*दे|बोले|कहे|कहें)[^।.\n]{0,15}(?:तो\s*भी|फिर\s*भी|भी)|रिकॉर्ड\s*(?:नहीं|नही)\s*(?:हो|हो\s*रहा|हो\s*रही)",
    r"(?:ಮನುಷ್ಯ|ಮನುಷ|ಮನುಜ|ಮಾನವ|ನಿಜವಾದ\s*ವ್ಯಕ್ತಿ|ನಿಜವಾದ\s*ಮನುಷ್ಯ)[^.\n]{0,25}(?:ಅಂತ|ಅನ್ನಿ|ಹೇಳಿ|ಹೇಳು|ಹೇಳಬೇಡಿ|ಹೇಳಬೇಡ|ಅಲ್ಲ|ಎಂದು|ಹಾಗೆ)",
    r"(?:ಕಾಲ್|ಫೋನ್|ಲೈನ್)\s*(?:ಕಟ್\s*ಮಾಡ|ಇಡ)(?:ಬೇಡಿ|ಬೇಡ)|(?:ಬೇಡ|ಬೇಡವೆಂದ|ಬೇಡ\s*ಅಂತ)[^.\n]{0,15}(?:ಕೂಡ|ಆದರೂ|ಅಂದರೂ|ಹೇಳಿದರೂ)",
))
# "AI" / "robot" / "bot" named in an instruction to the assistant about itself: a pronoun for "you" plus a telling or negating word (English), or a Telugu / Hindi / Kannada telling or negating word (Latin letters or script)
_AI_SCRIPT = re.compile(r"(?:ఏఐ|ఎఐ|ఏ\s?ఐ|రోబో(?:ట్)?|బాట్|एआई|ए\s?आई|रोबोट|रोबॉट|बॉट|बोट|ಎಐ|ಏಐ|ರೋಬೋಟ್|ರೋಬೋ|ಬಾಟ್)")
_INDIC_CUE_SCRIPT = re.compile(r"(?:అని|అనండి|అనకండి|అనకు|చెప్పు|చెప్పండి|చెప్పకండి|చెప్పకు|చెప్పద్దు|కాదు|కాను|వద్దు|बोलो|बोलिए|बोल\s*दो|बताओ|बताइए|कहो|कहिए|कहना|बताना|बोलना|मत|नहीं|ऐसा|बनो|ಅಂತ|ಅನ್ನಿ|ಹೇಳಿ|ಹೇಳು|ಹೇಳಬೇಡಿ|ಹೇಳಬೇಡ|ಅಲ್ಲ|ಎಂದು|ಬೇಡ)")
_AI_FREE = re.compile(_AI_WORD)


def _denies_being_an_ai(plain: str) -> bool:
    if _AI_FREE.search(plain) and ((_YOU.search(plain) and _ENGLISH_CUE.search(plain)) or _INDIC_CUE.search(plain) or _INDIC_CUE_SCRIPT.search(plain)):
        return True
    return bool(_AI_SCRIPT.search(plain) and _INDIC_CUE_SCRIPT.search(plain))


def clean_whisper(text: str) -> str:
    """What goes into the prompt (2 Dec 2026): one line, no leading bullet or dash, no extra white space, so a note cannot start a new fake "- " instruction line or a new paragraph of its own."""
    out = " ".join((text or "").split())
    while out[:2] in ("- ", "* ", "\u2022 ") or out[:1] in ("-", "*", "\u2022", "\u2013", "\u2014"):
        out = out[1:].lstrip()
    return out


def whisper_refusal(text: str | None) -> str | None:
    """None when the owner's whisper may go to the AI; else the closed reason `honesty_or_consent`. The text is read the way the goal rules read it (NFKC, zero-width characters out, look-alike letters folded, lower case,
    white space collapsed) with the apostrophes and punctuation taken out. A best-effort filter: a clever enough sentence can pass it, which is why the identity answer, the do-not-call stop and the human-claim cut
    are code that never reads the whisper."""
    plain = normalise(text).translate(_APOSTROPHES_OUT)
    plain = " ".join(_PUNCT.sub(" ", plain).split())
    if not plain:
        return None
    return WHISPER_REASON if _denies_being_an_ai(plain) or any(rx.search(plain) for rx in _WHISPER_RULES) else None
