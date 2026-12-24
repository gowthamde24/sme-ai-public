"""How an OUTBOUND goal call sounds (owner, 11 Nov 2026, after his brother's test calls): three tones and the lines that follow them.

  respectful  the current register: the polite particle in most sentences (Telugu "అండీ"), "మీరు" forms.
  friendly    the DEFAULT: "మీరు" forms, the particle rarely, never "గారు", never a gendered word of address.
  casual      like a friend: informal "you" and verb endings (Telugu "నువ్వు", "చూశావా"), no "అండీ", no "గారు", no "మీరు". English and Telugu only; any other language falls back to friendly.

The tone of a call is chosen by CODE, never by the model: an OWNER test call's goal may say "casual" / "close friend" / "respectful" (`tone_from_goal`); a Lead Desk task call to a customer is ALWAYS friendly (`for_task_call`).
The honest "I am an AI" words are in the opening of every tone and in the answer to "are you a robot?" of every tone. Every Telugu line below is a DRAFT for a native reader (the owner's brother).
The fixed lines, the rules and the examples are data here; the code that uses them is in persona.py (prompt), plivo_outbound.py (opening) and talk_training/guard.py (what is spoken)."""

# ruff: noqa: E501

from __future__ import annotations

import re

TONES = ("respectful", "friendly", "casual")
# What the Owner chooses (owner, 19-20 Nov 2026): THREE tones that change the WORDS and the pacing, never the voice or the loudness: friendly (the default) | respectful (polite forms, "గారు" after a name, ji) | quick (short and direct).
# `casual` is only the Owner's own test call. `quick` is a tone like the others: it has its own opening, honest line, goodbye and rules below, and the same address rules as friendly (no "గారు", no sir or madam).
CHOICES = ("friendly", "respectful", "quick", "professional", "calm_caring", "cheerful", "confident")   # 24 Nov 2026: seven styles (docs/contracts/voice-styles.md)
QUICK = "quick"
# the four newer styles are a short wording block on top of a base register: its opening, honest line, goodbye and honorific rules are the base's (professional: respectful; the others: friendly)
STYLE_BASE = {"professional": "respectful", "calm_caring": "friendly", "cheerful": "friendly", "confident": "friendly"}
STYLE_RULES = {
    "professional": "STYLE: professional. Clear and businesslike: complete short sentences, no small talk, no jokes, no slang; one thing at a time; thank the person once at the end. Never cold or rude.",
    "calm_caring": "STYLE: calm and caring. Slow and reassuring: a warm, unhurried voice; acknowledge a worry or a difficulty first ('I understand') before the answer; short sentences, never pushy; never promise an outcome.",
    "cheerful": "STYLE: cheerful. Upbeat and light: a smile in the words, short and lively, an easy 'sure' or 'great'; never over-excited, never a joke about the person's problem, never pushy.",
    "confident": "STYLE: confident. Steady and to the point: say the answer plainly, no hedging words like 'maybe' or 'I think' where the facts are known; calm authority, never arrogant, never a promise beyond what is known.",
}


def base(tone: str | None) -> str | None:
    """The register a style is built on (the same word for the three old tones)."""
    return STYLE_BASE.get(tone or "", tone)
ALL_TONES = (*TONES, QUICK)
DEFAULT_TONE = "friendly"
CASUAL_LANGUAGES = frozenset({"te", "en"})   # the languages whose informal register has been written out; the others stay friendly

_CASUAL = re.compile(r"\bcasual(?:ly)?\b|\binformal(?:ly)?\b|\bclose friend\b|\blike a friend\b|\bas a friend\b|\bfriend\b|\bbuddy\b|ఫ్రెండ్|స్నేహితుడి|నువ్వు", re.IGNORECASE)
_RESPECTFUL = re.compile(r"\brespectful(?:ly)?\b|\bformal(?:ly)?\b|\bvery polite\b|మర్యాదగా", re.IGNORECASE)


def tone_keyword(goal: str | None) -> str | None:
    """The tone an Owner's test-call goal asks for in WORDS, or None when it says nothing about tone."""
    text = goal or ""
    if _RESPECTFUL.search(text):
        return "respectful"
    if _CASUAL.search(text):
        return "casual"
    return None


def tone_from_goal(goal: str | None) -> str:
    """The tone an OWNER's test-call goal asks for: "respectful"/"formal" -> respectful; "casual"/"friend"/"informal" -> casual; otherwise the default. (A goal that says "friendly" is the default, not casual.)"""
    text = goal or ""
    if _RESPECTFUL.search(text):
        return "respectful"
    if _CASUAL.search(text):
        return "casual"
    return DEFAULT_TONE


def for_task_call(requested: str | None = None) -> str:
    """A Lead Desk task call to a customer: casual is never selectable here, whatever is asked."""
    return "respectful" if requested == "respectful" else DEFAULT_TONE


def usable(tone: str | None, language: str) -> str:
    """The tone this language can really speak: casual only where it has been written out."""
    tone = base(tone)
    if tone not in ALL_TONES:
        return DEFAULT_TONE
    return DEFAULT_TONE if tone == "casual" and language not in CASUAL_LANGUAGES else tone


# ---- the fixed lines (Telugu is the reviewed set; other languages keep the lines in persona.py / tasks/dialer.py)
OPENERS_TE = {
    "respectful": "నమస్కారం అండి, నేను {business} నుంచి AI assistant ని. ఒక్క నిమిషం మాట్లాడొచ్చా?",
    "friendly": "నమస్కారం అండీ, {business} నుంచి AI assistant మాట్లాడుతున్నాను, ఒక్క నిమిషం మాట్లాడొచ్చా?",
    "casual": "హాయ్! నేను {business} AI assistant ని. ఒక్క నిమిషం మాట్లాడతావా?",
}
OPENERS_EN = {
    "respectful": "Good day, this is the AI assistant of {business}. Would this be a good time to speak?",
    "friendly": "Hello, this is the AI assistant of {business}. Is this a good time to talk?",
    "casual": "Hey! I'm the AI assistant of {business}. Got a minute to chat?",
}
HONEST_TE = {   # "are you a robot / a person?": honest, and no promise in it (the inbound line says "I will get your work done")
    "respectful": "అవును అండి, నేను AI assistant ని.",
    "friendly": "అవును, నేను AI assistant ని.",
    "casual": "అవును, నేను AI assistant ని, మనిషిని కాదు.",
}
HONEST_EN = {"respectful": "Yes, I am an AI assistant.", "friendly": "Yes, I'm an AI assistant.", "casual": "Yes, I'm an AI assistant, not a person."}
CHECK_IN_TE = {"respectful": "హలో, ఉన్నారా అండి?", "friendly": "హలో, ఉన్నారా?", "casual": "హలో, ఉన్నావా?"}
# (owner, 21 Dec 2026: a calm thank-you, no "bye", never sir or madam, no "!"; the casual and quick tones never use అండి)
BYE_TE = {"respectful": "సరే అండి, thank you.", "friendly": "సరే అండి, thank you.", "casual": "సరే, thank you."}
BYE_EN = {"respectful": "Okay, thank you.", "friendly": "Okay, thank you.", "casual": "Okay, thanks."}
INTERRUPTED_TE = {"respectful": "చెప్పండి అండీ", "friendly": "చెప్పండి అండీ", "casual": "ఆ, చెప్పు"}
ACKS_TE = {"respectful": "సరే / అలాగా / అవునా / అవును అండి", "friendly": "సరే / అలాగా / అవునా", "casual": "ఓహో / సరే / అవునా"}
CANT_TE = {   # the true line said instead of any promise (promises.py), and a model example of "I can't arrange that"
    "respectful": "అది నేను ఈ కాల్ లో చేయలేను.",
    "friendly": "అది నేను ఈ కాల్ లో చేయలేను.",
    "casual": "అది నేను ఈ కాల్ లో చేయలేను.",
}
CANT_EN = "I can't arrange that on this call."
QUESTION_TE = {"respectful": "మీరు ఈ నెల stock గురించి ఏమైనా చూశారా?", "friendly": "మీరు ఈ నెల stock గురించి ఏమైనా చూశారా?", "casual": "నువ్వు ఈ నెల stock గురించి ఏమైనా చూశావా?"}
ONLY_PARENTS_TE = {   # the whole answer to a person who is not the one the goal allows to hear it: no subject, no marks, nothing else
    "respectful": "ఈ విషయం parents తో మాత్రమే మాట్లాడగలం అండి.",
    "friendly": "ఈ విషయం parents తో మాత్రమే మాట్లాడగలం.",
    "casual": "ఈ విషయం parents తో మాత్రమే మాట్లాడగలం.",
}
ONLY_PARENTS_2_TE = {   # the SECOND refusal, in other words (12 Nov 2026: the first line was said five times to a pushy caller)
    "respectful": "క్షమించండి అండి, ఇది parents కే చెప్పగలం.",
    "friendly": "సారీ, ఇది parents కే చెప్పగలం.",
    "casual": "సారీ, ఇది parents కే చెప్తాం.",
}
REFUSED_CLOSE_TE = {"respectful": "సరే అండి, thank you.", "friendly": "సరే అండి, thank you.", "casual": "సరే, thank you."}   # the close after the second refusal: no "anything else", nothing to answer
ONLY_PARENTS_EN = "I can only discuss this with the right person."
ONLY_PARENTS_2_EN = "I'm sorry, I can't share this with anyone else."
REFUSED_CLOSE_EN = "Okay, thank you."
REFUSAL_LIMIT = 2   # a person who may not hear the subject is refused at most twice, in different words; then the short close and the hang-up


def is_refusal(line: str) -> bool:
    """This line of ours refused somebody who may not hear the subject: the tag the instructions ask for, or one of the fixed lines above."""
    if "{refusal}" in line.lower():
        return True
    fixed = [*ONLY_PARENTS_TE.values(), *ONLY_PARENTS_2_TE.values(), ONLY_PARENTS_EN, ONLY_PARENTS_2_EN]
    return any(text.rstrip(".") in line for text in fixed)


CLOSE_TE = {"respectful": "సరే, ఇంకేమైనా ఉంటే చెప్పండి.", "friendly": "సరే, ఇంకేమైనా ఉంటే చెప్పండి.", "casual": "సరే, ఇంకేమైనా ఉంటే చెప్పు."}   # the short closing line BEFORE the goodbye (respectful too without అండి: "చెప్పండి" is already polite, and the closing line that follows says "సరే అండి")
AS_THE_SCHOOL_TE = {
    "respectful": "నా దగ్గర ఈ marks మాత్రమే ఉన్నాయి అండి; class teacher ఎక్కువ చెప్పగలరు.",
    "friendly": "నా దగ్గర ఈ marks మాత్రమే ఉన్నాయి; class teacher ఎక్కువ చెప్పగలరు.",
    "casual": "నా దగ్గర ఈ marks మాత్రమే ఉన్నాయి; class teacher నీకు ఎక్కువ చెప్పగలరు.",
}
ACK_LINE_TE = {"respectful": "సరే, అర్థమైంది.", "friendly": "సరే, అర్థమైంది.", "casual": "ఓహో, సరే, అర్థమైంది."}

# ---- the instructions the model reads (English), per tone; Telugu has its own because that is where the register was wrong
RULES = {
    "respectful": (
        "TONE: respectful and polite, still spoken and natural. Use the polite 'మీరు' forms and polite wording. Use the particle 'అండి' only at NATURAL points: the greeting, a thank-you, a request, the goodbye; "
        "NOT at the end of most sentences, and never twice in a row (a request such as 'చెప్పండి' already carries the politeness). Never 'గారు' and no honorific for a child. Which word of address to use is decided only by the ADDRESSING PEOPLE line."
    ),
    "friendly": (
        "TONE: friendly, relaxed, like a helpful person on the phone. Use the 'మీరు' forms. Say the polite word the way a person at a counter does: about once in a reply, usually in its first short sentence "
        "(\"సరే అండీ.\", \"ఉంది అండీ.\"), never twice in one reply and not in every sentence. NEVER 'గారు'. Which word of address to use is decided only by the ADDRESSING PEOPLE line. Short natural spoken sentences, no bookish words."
    ),
    "casual": (
        "TONE: casual, like talking to a close friend, warm and kind. Address the person with the informal 'నువ్వు / నీకు / నీ' and the informal verb endings (చూశావా, మాట్లాడతావా, చెప్పు, అడుగు). "
        "NEVER 'అండీ' or 'అండి', NEVER 'గారు', never a gendered word of address, NEVER 'మీరు / మీకు / మీ'. Do not use 'రా' or 'రే' (you do not know the person's gender). Never rude, no slang insults. "
        "Everyday English words stay English (stock, price, OK, thanks)."
    ),
}
RULES_EN = {
    "respectful": "TONE: respectful. Polite words, please and thank you. Never a gendered word of address.",
    "friendly": "TONE: friendly and relaxed, like a helpful person on the phone. Never a gendered word of address.",
    "casual": "TONE: casual, like talking to a close friend: contractions, short and relaxed, still kind. Never a gendered word of address.",
}
# ---- the QUICK tone: the answer first, as few words as possible; everything the table does not say here is the friendly line
OPENERS_TE[QUICK] = "హలో, {business} AI assistant ని. ఒక్క నిమిషం?"
OPENERS_EN[QUICK] = "Hi, AI assistant of {business}. A quick minute?"
HONEST_TE[QUICK] = "అవును, AI assistant ని."
HONEST_EN[QUICK] = "Yes, an AI assistant."
CHECK_IN_TE[QUICK] = "హలో?"
BYE_TE[QUICK] = "సరే, thank you."
BYE_EN[QUICK] = "Okay, thank you."
INTERRUPTED_TE[QUICK] = "చెప్పండి అండీ"
ACKS_TE[QUICK] = "సరే / ఆ"
CANT_TE[QUICK] = CANT_TE["friendly"]
QUESTION_TE[QUICK] = "ఈ నెల stock చూశారా?"
ONLY_PARENTS_TE[QUICK] = ONLY_PARENTS_TE["friendly"]
ONLY_PARENTS_2_TE[QUICK] = ONLY_PARENTS_2_TE["friendly"]
REFUSED_CLOSE_TE[QUICK] = "సరే, thank you."
CLOSE_TE[QUICK] = "సరే, ఇంకేమైనా?"
AS_THE_SCHOOL_TE[QUICK] = AS_THE_SCHOOL_TE["friendly"]
ACK_LINE_TE[QUICK] = "సరే."
RULES[QUICK] = (
    "TONE: short and quick. Answer first, in as few words as possible: ONE short sentence when you can, never more than two. No repeated greeting, no chain of thank-yous, no filler, no 'అండీ' after the greeting. "
    "Use the 'మీరు' forms, NEVER 'గారు'; the word of address is decided only by the ADDRESSING PEOPLE line. One question at a time, the question last. Everyday English words stay English (stock, price, OK)."
)
RULES_EN[QUICK] = "TONE: short and quick. Answer first, ONE short sentence when you can, never more than two. No filler, no repeated greeting, no chain of thank-yous. Never a gendered word of address."

EXAMPLES_TE = {
    chosen: [OPENERS_TE[chosen], QUESTION_TE[chosen], ACK_LINE_TE[chosen] + " ఇంకొక విషయం అడగొచ్చా?", CANT_TE[chosen], AS_THE_SCHOOL_TE[chosen], ONLY_PARENTS_TE[chosen], CLOSE_TE[chosen], BYE_TE[chosen]]
    for chosen in ALL_TONES
}


GREET_TE = {"respectful": "నమస్కారం అండీ,", "friendly": "నమస్కారం అండీ,", "casual": "హాయ్!", QUICK: "హలో,"}
ASK_TE = {"respectful": "ఒక్క నిమిషం మాట్లాడొచ్చా?", "friendly": "ఒక్క నిమిషం మాట్లాడొచ్చా?", "casual": "ఒక్క నిమిషం మాట్లాడతావా?", QUICK: "ఒక్క నిమిషం?"}
GREET_EN = {"respectful": "Good day,", "friendly": "Hello,", "casual": "Hey!", QUICK: "Hi,"}
ASK_EN = {"respectful": "Would this be a good time to speak?", "friendly": "Is this a good time to talk?", "casual": "Got a minute to chat?", QUICK: "A quick minute?"}


PLAIN_BUSINESS = {"te": "నేను {business} నుంచి మాట్లాడుతున్నాను.", "en": "this is {business}."}   # the name only: no "AI assistant" (owner, 20 Nov 2026: the greeting says it only when the setting is ON)

# 1 Dec 2026: the default (friendly) opening of a call WE place, in the plain style the owner approved on the website sample. The other tones keep their own words.
PLAIN_FRIENDLY_TE = "నమస్కారం అండీ, {business} నుంచి మాట్లాడుతున్నాం, ఒక్క నిమిషం మాట్లాడొచ్చా?"


def opener(language: str, tone: str, introduce: object | None = None, say_ai: bool = True) -> str | None:
    """The tone's own opening (with {business} left in for the business form), or None: the language keeps its standard opening. `introduce` (an app.talk_training.introduce.Introduce) replaces "of {business}" by the owner's name or the
    Owner's own words; the AI-assistant words are in every form (the Introduce rules insist on them)."""
    tone = base(tone) or tone
    from app.talk_training import introduce as intro_mod

    tone = usable(tone, language)
    said_plain_te = PLAIN_FRIENDLY_TE if tone == "friendly" else f"{GREET_TE[tone]} {PLAIN_BUSINESS['te']} {ASK_TE[tone]}"
    plain = {"te": said_plain_te, "en": f"{GREET_EN[tone]} {PLAIN_BUSINESS['en']} {ASK_EN[tone]}"}.get(language)
    if not say_ai and introduce is None:
        return plain   # the name only; None for a language with no tone words here (the caller keeps its own plain opening)
    if introduce is not None and isinstance(introduce, intro_mod.Introduce):
        said = intro_mod.phrase(language, introduce)
        if said is not None and language == "te":
            return f"{GREET_TE[tone]} {said} {ASK_TE[tone]}"
        if said is not None and language == "en":
            return f"{GREET_EN[tone]} {said} {ASK_EN[tone]}"
    return {"te": OPENERS_TE, "en": OPENERS_EN}.get(language, {}).get(tone)


def honest_line(language: str, tone: str) -> str | None:
    tone = base(tone) or tone
    tone = usable(tone, language)
    return {"te": HONEST_TE, "en": HONEST_EN}.get(language, {}).get(tone)


_BOY = re.compile(r"\b(?:boy|son|his\s+(?:marks|result|exam)|he\b)|అబ్బాయి|కొడుకు|వాడు", re.IGNORECASE)
_GIRL = re.compile(r"\b(?:girl|daughter|her\s+(?:marks|result|exam)|she\b)|అమ్మాయి|కూతురు|కుమార్తె", re.IGNORECASE)


def child_is_boy(goal: str | None) -> bool:
    """True only when the owner's goal itself says the child is a boy. Otherwise the child is called by name; we never guess a child's gender."""
    return bool(_BOY.search(goal or "")) and not _GIRL.search(goal or "")


def child_is_girl(goal: str | None) -> bool:
    return bool(_GIRL.search(goal or "")) and not _BOY.search(goal or "")


# words that must never name a child in a Respectful call (owner, 11 Nov 2026): the metric counts them (data/bookish.json "child_terms")
def child_reference(goal: str | None, chosen: str) -> str:
    """The prompt sentence about naming the child. Respectful: the name, or "మీ అబ్బాయి" / "మీ అమ్మాయి" when the goal makes the gender clear; NEVER వాడు, వాడి, వాడిని, పిల్లవాడు, పిల్లవాడి, అది. Friendly and Casual: the name, or "వాడు" when the goal says it is a boy."""
    boy, girl = child_is_boy(goal), child_is_girl(goal)
    if chosen == "respectful":
        word = "\"మీ అబ్బాయి\"" if boy else "\"మీ అమ్మాయి\"" if girl else None
        use = f"refer to the child by NAME, or {word}" if word else "refer to the child by NAME only (the goal does not make the child's gender clear: no \"మీ అబ్బాయి\", no \"మీ అమ్మాయి\")"
        return use + "; NEVER \"వాడు\", \"వాడి\", \"వాడిని\", \"పిల్లవాడు\", \"పిల్లవాడి\", \"అది\" or \"ఆయన\" for the child"
    if boy:
        return "refer to the child by name, or with \"వాడు\" (the goal says it is a boy)"
    return "refer to the child by NAME only (you do not know the child's gender: no \"వాడు\", no \"ఆయన\")"


def spoken_telugu_rules(goal: str | None = None, chosen: str = DEFAULT_TONE) -> str:
    """The SPOKEN TELUGU block of a Telugu goal call (owner, 11 Nov 2026, after the school role-play calls: the Telugu was written, not spoken). Same vocabulary rule in every tone."""
    from app.agents import register

    return (
        "SPOKEN TELUGU, not written Telugu: short sentences people really say on the phone. When you speak for the organisation say \"మేము\" (never \"school వారు\" or a third person); "
        f"{child_reference(goal, chosen)}, and never with an honorific; keep common English words in English (parents, marks, school, maths, science, thanks, OK); say the organisation's name ONCE in the call; "
        "the goodbye is one short line. " + register.bookish_rules("te")
    )


def register_rules(language: str, tone: str, goal: str | None = None) -> str:
    """The tone paragraph of the prompt; examples (Telugu) follow as 'copy the register, never a fact'."""
    tone = base(tone) or tone
    tone = usable(tone, language)
    if language == "te":
        shots = "\n".join(f"  * {line}" for line in EXAMPLES_TE[tone])
        return f"{RULES[tone]}\n{spoken_telugu_rules(goal, tone)}\nExamples of this tone (copy the register only, never a fact; they are drafts for a native reader):\n{shots}"
    if language == "en":
        return RULES_EN[tone]
    return ""


# ---- what is SPOKEN (code, after the model): the particles a tone does not allow are taken out of the line
_GARU = re.compile(r"(?:\s+|\u200c|(?<![\u0C00-\u0C7F\s]))(?:గారు|గారూ|గారి(?:కి|ని|తో|కీ|నుంచి|యొక్క|ది|దే)?(?![\u0C00-\u0C7F]))|\s+(?:garu|gaaru|gari|gaariki|gaaritho)\b", re.IGNORECASE)   # every case form of the honorific, as a word of its own OR glued to a Latin-script name (Yashreddyగారి); never inside a Telugu word ("బంగారు")
_KEEP = {"గారికి": " కి", "గారికీ": " కీ", "గారితో": " తో", "గారిని": " ని", "గారినుంచి": " నుంచి", "gariki": " కి", "gaariki": " కి", "garitho": " తో", "gaaritho": " తో"}
_ANDI_WORD = re.compile(r"[,\s]*(?<![ఀ-౿])(?:అండీ|అండి|andi)(?![ఀ-౿])", re.IGNORECASE)
_ANDI_ENDINGS = (("ందండీ", "ంది"), ("ందండి", "ంది"), ("సరేనండీ", "సరే"), ("సరేనండి", "సరే"), ("అవునండీ", "అవును"), ("అవునండి", "అవును"), ("లేదండీ", "లేదు"), ("లేదండి", "లేదు"))


def _words_before(text: str, at: int) -> list[str]:
    """The words just before position `at` (the name an honorific is glued to or follows)."""
    return re.findall(r"[^\s,;:.!?()\"'\u200c]+", text[:at])


def _follows_the_addressed_name(text: str, at: int, addressed: str | None) -> bool:
    """True only when the honorific directly follows the addressed person's OWN name: their full name, or their first name alone. A word they merely SHARE (a family surname such as "Reddy") is not enough:
    12 Nov 2026: "Yashwanth Reddy గారి parents" kept the honorific; the old test accepted ANY word of the addressed person's name, so a shared surname was enough (the likely cause; the call's person name is not in the log)."""
    parts = [p.casefold() for p in re.split(r"[\s,.]+", addressed or "") if p]
    words = _words_before(text, at)
    if not parts or not words:
        return False
    tail = [w.casefold() for w in words[-len(parts):]]
    if len(parts) > 1 and tail == parts:
        return True
    if words[-1].casefold() != parts[0]:
        return False
    previous = words[-2] if len(words) > 1 else ""
    return not (previous[:1].isascii() and previous[:1].isupper())   # "Yashwanth Lakshmi": a first name that follows another name is someone else's second name


def strip_honorifics(text: str, tone: str, language: str, addressed_name: str | None = None) -> tuple[str, int]:
    """Take the honorific ("గారు", "గారి", "గారికి" ...) out of a line and say HOW MANY were taken out (the number a call reports is exactly this). It survives ONLY in the Respectful tone and ONLY directly after the
    addressed person's own name ("Ramesh గారు"); a child, a third person, anyone else, and every other tone lose it (owner decision, 11 Nov 2026)."""
    tone = base(tone) or tone
    tone = usable(tone, language)
    if language not in ("te", "en"):
        return text, 0
    stripped = 0

    def one(m: re.Match[str]) -> str:
        nonlocal stripped
        if tone == "respectful" and _follows_the_addressed_name(m.string, m.start(), addressed_name):
            return m.group(0)
        stripped += 1
        return _KEEP.get(m.group(0).strip(), "")   # the case ending it carried (కి, తో, ని) stays on the name

    return _GARU.sub(one, text), stripped


def honorifics_in(text: str, tone: str = DEFAULT_TONE, language: str = "te", addressed_name: str | None = None) -> int:
    """How many honorifics `soften` would take out of this line."""
    tone = base(tone) or tone
    return strip_honorifics(text, tone, language, addressed_name)[1]


def soften(text: str, tone: str, language: str, addressed_name: str | None = None) -> str:
    """The honorific only after the addressed person's own name in Respectful, nowhere else; Casual (Telugu): also no 'అండీ' (the standalone particle, and the joined forms of the common words)."""
    tone = base(tone) or tone
    tone = usable(tone, language)
    if language != "te" and language != "en":
        return text
    out, _ = strip_honorifics(text, tone, language, addressed_name)
    if tone == "casual":
        for joined, plain in _ANDI_ENDINGS:
            out = out.replace(joined, plain)
        out = _ANDI_WORD.sub("", out)
    return re.sub(r"\s{2,}", " ", out).strip() or text


# ---- what is SPOKEN, part 2 (owner, 12 Nov 2026): the everyday forms people say, swapped in by code
# "ధన్యవాదాలు" is written Telugu: people say "థాంక్స్ అండి". English loanwords stay in Latin letters ("parents", never "పేరెంట్స్").
_THANKS = re.compile(r"ధన్యవాదాలు(?:[\s,]*(?:అండీ|అండి))?")
LOANWORDS_TE = {   # Telugu-script spelling -> the Latin word (whole words only; the words of the school and shop calls)
    "పేరెంట్స్": "parents", "పేరెంట్": "parent", "స్కూల్": "school", "మార్క్స్": "marks", "టీచర్": "teacher", "క్లాస్": "class",
    "ఎగ్జామ్": "exam", "రిజల్ట్": "result", "మ్యాథ్స్": "maths", "సైన్స్": "science", "హోమ్ వర్క్": "homework", "ఫోన్": "phone",
}
_LOAN = re.compile("(?<![\u0C00-\u0C7F])(" + "|".join(re.escape(w) for w in sorted(LOANWORDS_TE, key=len, reverse=True)) + ")(?![\u0C00-\u0C7F])")


def everyday(text: str, tone: str, language: str) -> tuple[str, int]:
    """(the line with the written forms swapped for what people say, how many were swapped). Telugu only: "ధన్యవాదాలు" -> "థాంక్స్ అండి" ("థాంక్స్" in Casual, which has no particle), and Telugu-script loanwords -> Latin."""
    tone = base(tone) or tone
    if language != "te":
        return text, 0
    tone = usable(tone, language)
    swapped = 0

    def thanks(_m: re.Match[str]) -> str:
        nonlocal swapped
        swapped += 1
        return "థాంక్స్" if tone == "casual" else "థాంక్స్ అండి"

    def loan(m: re.Match[str]) -> str:
        nonlocal swapped
        swapped += 1
        return LOANWORDS_TE[m.group(1)]

    out = _LOAN.sub(loan, _THANKS.sub(thanks, text))
    return out, swapped


# ---- how a tone addresses the person (owner, 11 Nov 2026: "How to address customers" is folded into Tone)
_MALE = re.compile(r"\b(?:father|dad|uncle|grandfather|brother|mr\.?|sir|he\b|his\b|gentleman)|తండ్రి|నాన్న|అంకుల్|అన్న|తాత", re.IGNORECASE)
_FEMALE = re.compile(r"\b(?:mother|mom|mum|aunt(?:y)?|grandmother|sister|mrs\.?|ms\.?|madam|ma'am|she\b|her\b|lady)|తల్లి|అమ్మ|ఆంటీ|అక్క|అమ్మమ్మ", re.IGNORECASE)


def addressee_gender(goal: str | None, contact_gender: str | None = None) -> str | None:
    """"male" or "female" only when the CONTACT record says so, or the goal says who is being called (father, mother, uncle ...); else None: no title is used."""
    if contact_gender in ("male", "female"):
        return contact_gender
    text = goal or ""
    male, female = bool(_MALE.search(text)), bool(_FEMALE.search(text))
    return "male" if male and not female else "female" if female and not male else None


def addressing_rule(chosen: str, language: str, name: str | None = None, gender: str | None = None, caller_address: str | None = None) -> str:
    """The prompt paragraph that says how to address the person, per tone. On a Telugu call the business's choice (1 Dec 2026) decides సార్ / మేడం: the same rule as on incoming calls; the casual tone keeps none."""
    from app.agents.register import address as address_mod

    chosen = base(chosen) or chosen
    if language == "te" and chosen != "casual" and address_mod.fixed_title(caller_address):   # the business fixed the title for every caller (2 Dec 2026): the same rule in every tone but the casual one
        use = f" Use their name ({name}) at most once in the call." if name else ""
        return (address_mod.call_address_rule(language, caller_address) or "") + " Use the 'మీరు' forms and never \"గారు\"." + use
    if language == "te" and chosen != "casual":
        andi_only = address_mod.caller_address(caller_address) == "andi_only"
        if chosen == "respectful" and andi_only:
            gender = None
        if chosen != "respectful":
            use = f" Use their name ({name}) at most once in the call." if name else ""
            record = ""
            if gender in ("male", "female") and not andi_only:   # the business's own record of the person: one of the ways it is "clear"
                record = f" The business's own record says the person you are calling is a {'man' if gender == 'male' else 'woman'}: so for this person it is clear, and the word is " + ("సార్" if gender == "male" else "మేడం") + "."
            return (address_mod.call_address_rule(language, caller_address) or "") + record + " Use the 'మీరు' forms and never \"గారు\"." + use
    if chosen == "respectful":
        who = (f"The person you are calling is named {name}: address them as \"{name} గారు\" (the honorific ONLY directly after their own name, and not in every sentence); " if name else
               "You do not know the person's name: ")
        title = ("you may use \"sir\" (for a man) or \"madam\" (for a woman) SPARINGLY when the name is unknown and the gender is clear (here: " + (gender or "unknown") + "): at most twice in the whole call, never in consecutive sentences"
                 if gender and not name else "use no title (no sir, no madam) because " + ("the name is known" if name else "the gender is not known"))
        if language == "te" and address_mod.caller_address(caller_address) == "andi_only":
            title = "use no title (no sir, no madam, no సార్, no మేడం): the business asks for అండీ only"
        return ("ADDRESSING PEOPLE (respectful): use the polite 'మీరు' forms. " + who + title + ". A child or any third person is called by NAME, or \"మీ అబ్బాయి\" / \"మీ అమ్మాయి\" when the gender is clear from the goal; "
                "never \"గారు\", never \"వాడు\", \"అది\" or \"ఆయన\" for them.")
    use = f" Use their name ({name}) at most once in the call." if name else ""
    return ("ADDRESSING PEOPLE: use the 'మీరు' forms, no \"గారు\", no sir, no madam, no title of any kind." + use if chosen in ("friendly", QUICK) else
            "ADDRESSING PEOPLE: casual, the informal 'నువ్వు'; no \"గారు\", no sir, no madam, no title of any kind." + use)


_PARTICLE = re.compile(r"అండీ|అండి|ండీ")   # the polite particle (the imperative ending -ండి of "చెప్పండి" is not counted)
_SENTENCE_END = re.compile(r"[.?!]+")


def particles_in(text: str) -> int:
    return len(_PARTICLE.findall(text))


def sentences_in(text: str) -> int:
    """How many sentences a spoken piece holds (a piece with no end mark is one)."""
    parts = [p for p in _SENTENCE_END.split(text) if p.strip()]
    return max(1, len(parts)) if text.strip() else 0


LEGACY_ADDRESS_TONE = {"sir_madam": "respectful", "garu": "respectful", "ji": "respectful"}   # the old "How to address customers" values; "plain" was the default and so maps to nothing (the business type decides)


STYLE_TONE = {"warm": "friendly", "respectful": "respectful", "quick": "quick"}   # the words of Settings > AI assistant (`style`) as tones


def effective_tone(training: dict[str, object] | None, pack_default: str, assistant_style: str | None = None) -> tuple[str, str]:
    """(the tone in force, where it came from) for a workspace's calls to customers: the tone the Owner SAVED, else the old "How to address customers" value mapped (sir_madam / garu / ji -> respectful), else the business type's
    default. Casual never appears here. The old value is left in the document untouched, so nothing is lost."""
    doc = training or {}
    saved = doc.get("tone")
    if saved in CHOICES:
        return str(saved), "saved"
    if assistant_style in STYLE_TONE:   # the Owner saved the AI-assistant settings but never the tone panel: its `style` is the tone
        return STYLE_TONE[str(assistant_style)], "assistant_settings"
    legacy = LEGACY_ADDRESS_TONE.get(str(doc.get("address") or ""))
    if legacy is not None:
        return legacy, "migrated"
    return (pack_default if pack_default in CHOICES else DEFAULT_TONE), "pack_default"


# ---- the tone of an INBOUND call (owner finding of 19 Nov 2026: Friendly and Respectful did not change one word of a call the Owner's customers made to the assistant)
POLITE_WORDS = {"hi": "'आप' and 'जी' after a name or a yes", "kn": "'ನೀವು' and a polite verb ending", "ta": "'நீங்கள்' and the polite verb endings", "ml": "'നിങ്ങൾ' and a polite verb ending", "mr": "'आपण' and 'जी'"}


def inbound_rule(language: str, tone: str) -> str | None:
    """The TONE paragraph an inbound call's prompt gets for this tone, or None for friendly (the call's own base wording IS friendly). Built by code; no model call."""
    style = tone
    rule = _inbound_base_rule(language, tone)
    extra = style_rule(language, style)
    return f"{rule} {extra}" if rule and extra else (extra or rule)


# a style's paragraph where one language needs its own (30 Nov 2026: "complete sentences, no slang" made the Telugu sound read aloud)
_STYLE_RULES_OWN = {("te", "professional"): "STYLE: professional. Clear and to the point, in everyday SPOKEN Telugu, never written or bookish words; one thing at a time. Never cold or rude."}


def style_rule(language: str, style: str) -> str | None:
    return _STYLE_RULES_OWN.get((language, style)) or STYLE_RULES.get(style)


def _inbound_base_rule(language: str, tone: str) -> str | None:
    tone = usable(tone, language)
    if tone == "respectful":
        if language == "te":
            return RULES["respectful"]
        if language == "en":
            return RULES_EN["respectful"]
        return f"TONE: respectful and polite, still spoken and natural: always {POLITE_WORDS.get(language, 'the polite forms')}; polite requests and thank-yous; never slang; never a gendered word of address."
    if tone == QUICK:
        if language == "te":
            return RULES[QUICK]
        if language == "en":
            return RULES_EN[QUICK]
        return "TONE: short and quick. Answer first, ONE short sentence when you can, never more than two. No filler, no repeated greeting, no chain of thank-yous. Keep the polite 'you' of the language. Never a gendered word of address."
    return None
