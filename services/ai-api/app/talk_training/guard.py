"""The never-say list as a HARD rule (owner, 5 Nov 2026): every line the assistant is about to speak is checked by code before it reaches the voice. A line that holds a never-say phrase is not spoken;
a short safe line is said instead and the block is counted (never the phrase or the line in the log)."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import re
import unicodedata
from collections.abc import AsyncIterator, Sequence
from typing import Any

from app import percent_guard
from app.talk_training import follow_up as follow_up_mod
from app.telephony import false_yes, openers, photo_claims
from app.telephony import reactions as reactions_mod
from app.telephony.stock_words import cut_inside, without_stock

logger = logging.getLogger("app.talk_training.guard")

SAFE = {
    "en": "I don't have that here. The team can get back to you about it.",
    "te": "దాని గురించి మా టీమ్‌తో కనుక్కుని మీకు చెప్తానండీ.",
    "hi": "इसके बारे में मैं टीम से पूछकर आपको बताती हूँ।",
    "kn": "ಅದರ ಬಗ್ಗೆ ಟೀಮ್ ಜೊತೆ ಕೇಳಿ ನಿಮಗೆ ಹೇಳುತ್ತೇನೆ.",
    "ta": "அதைப் பற்றி டீமிடம் கேட்டு உங்களுக்குச் சொல்கிறேன்.",
    "ml": "അതിനെക്കുറിച്ച് ടീമിനോട് ചോദിച്ച് നിങ്ങളോട് പറയാം.",
    "mr": "याबद्दल मी टीमला विचारून तुम्हाला सांगते.",   # job M1: a draft for a native reader
}

# said instead of a PRICE that is not on the list (24 Dec 2026): SAFE's "I don't have that here" sounded as if the item was meant. DRAFTS in te, hi and kn; the other languages keep SAFE.
# The first sentence alone is what a goal call says: nobody gets back to the person after it (promises.py)
PRICE_UNSURE = {
    "en": "I'm not sure of that price.",
    "te": "ఆ ధర నాకు కచ్చితంగా తెలియదండీ.",
    "hi": "इस दाम का मुझे पक्का पता नहीं है।",
    "kn": "ಆ ಬೆಲೆ ನನಗೆ ಖಚಿತವಾಗಿ ಗೊತ್ತಿಲ್ಲ.",
}
_PRICE_TEAM = {
    "en": "The team can get back to you about it.",
    "te": "మా టీమ్‌తో కనుక్కుని మీకు చెప్తానండీ.",
    "hi": "मैं टीम से पूछकर आपको बताती हूँ।",
    "kn": "ಟೀಮ್ ಜೊತೆ ಕೇಳಿ ನಿಮಗೆ ಹೇಳುತ್ತೇನೆ.",
}
PRICE_SAFE = {language: f"{first} {_PRICE_TEAM[language]}" for language, first in PRICE_UNSURE.items()}


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"[^\w%₹]+", " ", text)
    return f" {' '.join(text.split())} "


def violates(text: str, never_say: Sequence[str]) -> bool:
    """True when the line holds a never-say phrase as whole words (case, spaces and punctuation do not matter)."""
    line = _norm(text)
    return any(p.strip() and _norm(p) in line for p in never_say)


def safe_line(text: str, never_say: Sequence[str], language: str) -> str:
    if never_say and violates(text, never_say):
        logger.info("never_say blocked a line: language=%s", language)
        return SAFE.get(language, SAFE["en"])
    return text


# a parent asks about their own child's account ("how much do I still owe?", "ఇంకా ఎంత కట్టాలి", "what is my son's fee?"): the general fee is no answer to that (owner, 25 Dec 2026)
# the money words of an account: they always win, whatever else is said
CHILD_MONEY = re.compile(
    r"\bow(?:e|es|ed|ing)\b|\bdues?\b|\bpending\b|\boutstanding\b|\bunpaid\b|\bbalance\b(?! between)|\barrears\b|\bremaining\b|\bleft\b(?! (?:to do|side|turn|hand))|\bstill (?:have to |need to |to )?pay\b|\byet to pay\b|\bmore to pay\b|\bmore (?:do|should|must|to) .{0,20}\bpay\b"
    r"|\b(?:have|did|has|had) (?:i|we|he|she) (?:already )?pa(?:id|y)\b|\b(?:i|we|he|she) (?:have |has |had )?(?:already )?paid\b|\bpaid (?:so far|till now|until now|already)\b|\b(?:is|are|was) .{0,40}\bpaid\b|\bba+ki\b|\bbakaya\b"
    r"|బకాయి|బాకీ|బాకి|పెండింగ్|బ్యాలెన్స్|డ్యూ|మిగతా|మిగిలి|ఇంకా ఎంత(?! ?మంది)|ఎంత కట్టా(?:ను|ం|ము|డు)"
    r"|बकाया|बाकी|बाक़ी|बची|बचा|बचे|पेंडिंग|बैलेंस|ड्यू|और कितन[ाीे]|कितन[ाीे] (?:फीस |फ़ीस )?(?:भर|दे|जमा)\S* ?(?:दी|दिया|चुके|की|हो)(?!\S)"
    r"|ಬಾಕಿ|ಉಳಿದ|ಪೆಂಡಿಂಗ್|ಬ್ಯಾಲೆನ್ಸ್|ಡ್ಯೂ|ಇನ್ನೂ ಎಷ್ಟು(?! ?ಜನ)|ಇನ್ನು ಎಷ್ಟು(?! ?ಜನ)|ಎಷ್ಟು ಕಟ್ಟಿದ್ದೇ", re.IGNORECASE)
# somebody's own child: the account too, unless the turn names a class or asks about joining
OWN_CHILD = re.compile(
    r"\b(?:my|our) (?:\w+ )?(?:child(?:ren)?|sons?|daughters?|kids?|boys?|girls?|wards?|brother|sister|grandson|granddaughter|baby)(?:['’]s|s['’])|\b(?:for|of|does|must|should|will) (?:my|our) (?:\w+ )?(?:child(?:ren)?|sons?|daughters?|kids?|boys?|girls?|wards?|brother|sister|grandson|granddaughter|baby)\b|\b(?:my|our) (?:sons|daughters|childs|kids) (?:\w+ )?fees?\b"
    r"|\b(?!(?:school|class|today|month|year|teacher|it|what|that|there|here|who|let|he|she)\b)[a-z]{3,}['’]s fees?\b|\b(?:does|do) (?!(?:i|we|you|one|it|parents|students|people|everyone|a|an|each|every|new|the)\b)\w+ (?:have|need) to pay\b"
    r"|(?:మా|నా) (?:\S+ )?(?:బాబు|పాప|అబ్బాయి|అమ్మాయి|కొడుకు|కూతురు|పిల్ల|వాడి|బిడ్డ)"
    r"|कितन[ाीे][^?।]{0,15}(?:देना|देनी|देने|भरना|भरनी|भरने|जमा करनी|जमा करना) (?:है|हैं|होगा|होगी)|(?:मेर[ेीा]|हमार[ेीा]|अपन[ेीा]) (?:बेट|बच्च|लड़क|बाबू|पोत)"
    r"|(?:ನನ್ನ|ನಮ್ಮ) (?:ಮಗ|ಮಕ್ಕಳ|ಹುಡುಗ|ಪಾಪು|ಪಾಪ)", re.IGNORECASE)
# places that are left, the day a fee falls due, and what is still "to be paid" are nobody's account
_NO_ACCOUNT = re.compile(r"\bseats?\b[^,.?]{0,20}?\b(?:remaining|left|pending|available)\b|\b(?:remaining|balance) seats?\b|\bwhen (?:is|are|will)\b[^?.,]{0,30}\bdue\b|\bdue date\b|\b(?:to )?be paid\b"
                         r"|సీట్[^,.?]{0,15}?(?:మిగిలి\S*|బాకీ)|(?:మిగతా|మిగిలిన) సీట్|सीट[^,.?।]{0,15}?(?:बाकी|बची|बचे)|(?:बाकी|बची) सीट|ಸೀಟ್[^,.?]{0,15}?(?:ಉಳಿದ\S*|ಬಾಕಿ)|ಉಳಿದ ಸೀಟ್", re.IGNORECASE)
# asks for the fee anybody pays: only this ends the turns after a question about a child's account ("he got admission last year" does not)
ASKS_GENERAL = re.compile(r"\bin general\b|\bgenerally\b|\bgeneral fees?\b|\bfee structure\b|\bnew (?:admission|student|joining)s?\b|\bfor (?:a |any )?(?:new child|anyone|everyone|all|others)\b|\b(?:every|each|per|any) (?:child|student)\b"
                          r"|జనరల్|సాధారణ|మామూలుగా|అందరికీ|కొత్త (?:అడ్మిషన్|స్టూడెంట్|విద్యార్థి|పిల్ల)|जनरल|सामान्य|आम तौर|सबकी|सभी (?:बच्च|के लिए)|(?:नए|नये|नया|नई) (?:एडमिशन|स्टूडेंट|छात्र|विद्यार्थी|बच्च|दाखिल|प्रवेश)|ಜನರಲ್|ಸಾಮಾನ್ಯ|ಎಲ್ಲರಿಗೂ|ಹೊಸ (?:ಅಡ್ಮಿಷನ್|ವಿದ್ಯಾರ್ಥಿ|ಸ್ಟೂಡೆಂಟ್|ಪ್ರವೇಶ)", re.IGNORECASE)
# a parent who is choosing a school, or names the class: the general fee, although it is "for my son"
_JOINS_SCHOOL = re.compile(r"\badmissions?\b|\badmit|\bjoin(?:ing|s)?\b|\benrol|\blooking for (?:a |an |any |some )?(?:\w+ )?school|\bwants? to (?:study|join|come|put|send|get|admit)|\b(?:put|send|shift|change|move) (?:him|her|my|our)\b|\bmoving to\b|\bnext year\b"
                           r"|అడ్మిషన్|చేర్|చేరా|చేరు|జాయిన్|వేయాల|వేద్దా|పంపాల|చదివించ|एडमिशन|दाखिल|प्रवेश|जॉइन|पढ़ना चाह|पढ़ना चाह|पढ़ाना|पढ़ाना|डालना|भेजना|भर्ती|ಅಡ್ಮಿಷನ್|ಪ್ರವೇಶ|ಸೇರ|ಜಾಯಿನ್|ಹಾಕಬೇಕು|ಕಳಿಸಬೇಕು|ಕಳುಹಿಸಬೇಕು|ಓದಿಸ", re.IGNORECASE)
_CLASS_NAMED = re.compile(r"\b(?:class|grade|std|standard)\.? ?(?:\d{1,2}|[ivx]+|one|two|three|four|five|six|seven|eight|nine|ten)\b|\b(?:\d{1,2}(?:st|nd|rd|th)?|first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth) (?:class|grade|std|standard)\b|\b(?:lkg|ukg|nursery)\b"
                          r"|(?:\d{1,2}\s?\S{0,3}|మొదటి|రెండ\S*|మూడ\S*|నాలుగ\S*|ఐద\S*|ఆర\S*|ఏడ\S*|ఎనిమిద\S*|తొమ్మిద\S*|పద\S*) ?(?:తరగతి|క్లాస్)|నర్సరీ|ఎల్\s?కే\s?జీ"
                          r"|(?:कक्षा|क्लास) (?:\d{1,2}|एक|दो|तीन|चार|पांच|पाँच|छह|सात|आठ|नौ|दस)|(?:\d{1,2}\s?\S{0,3}|पहली|दूसरी|तीसरी|चौथी|पांचवीं|पाँचवीं|छठी|सातवीं|आठवीं|नौवीं|दसवीं) (?:कक्षा|क्लास)|नर्सरी"
                          r"|(?:\d{1,2}\s?\S{0,3}|ಒಂದ\S*|ಎರಡ\S*|ಮೂರ\S*|ನಾಲ್ಕ\S*|ಐದ\S*|ಆರ\S*|ಏಳ\S*|ಎಂಟ\S*|ಒಂಬತ್ತ\S*|ಹತ್ತ\S*) ?(?:ತರಗತಿ|ಕ್ಲಾಸ್)|ನರ್ಸರಿ", re.IGNORECASE)
PHOTO_TURNS = 4   # the caller's turn that speaks of photos and the next three
CHILD_ACCOUNT_TURNS = 5   # the question itself and the caller's next four turns
CHILD_ACCOUNT_SAFE = {   # drafts for native review
    "en": "The school will tell you about your child's account.",
    "te": "మీ పిల్లల fees account గురించి school వాళ్ళు చెప్తారండీ.",
    "hi": "आपके बच्चे के fees account के बारे में school आपको बताएगा।",
    "kn": "ನಿಮ್ಮ ಮಗುವಿನ ಫೀಸ್ ಅಕೌಂಟ್ ಬಗ್ಗೆ ಶಾಲೆಯವರು ನಿಮಗೆ ಹೇಳ್ತಾರೆ.",
}

TAG = re.compile(r"\{(?!refusal\})[A-Za-z][A-Za-z0-9_]{0,40}\}\s*", re.IGNORECASE)   # a topic tag the model puts before a question: {q_parent}. ANY name counts (2 Dec 2026: the model wrote {ask_visit}, and only q_ tags were removed: the voice said them)
REFUSAL_TAG = re.compile(r"\{refusal\}\s*", re.IGNORECASE)   # the model starts every refusal to a person who may not hear the subject with this tag (counted and removed here, never spoken)
LOOSE_TAG = re.compile(r"\{(?!refusal\})[A-Za-z_][A-Za-z0-9_]*\}?|\{[A-Za-z_][A-Za-z0-9_]*$|[{}]", re.IGNORECASE)   # a tag cut in pieces, and any brace left over (never spoken)


async def _silence() -> AsyncIterator[bytes]:
    """Nothing to say (a sentence that only repeated a question): an empty stream."""
    return
    yield b""


def _words(sentence: str) -> frozenset[str]:
    """The words of a sentence, letters and marks and digits only (Telugu vowel signs are marks, not letters: they stay inside their word), lower case."""
    text = "".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in unicodedata.normalize("NFC", sentence).casefold())
    return frozenset(w for w in text.split() if len(w) > 1)


class GuardedTts:
    """The voice, with the never-say check in front of it: each sentence sent to be spoken is checked first."""

    def __init__(self, inner: Any, never_say: Sequence[str], *, goal_tone: str | None = None, addressed_name: str | None = None, titles_gender: str | None = None, allowed_paise: frozenset[int] | None = None, allowed_percents: frozenset[str] | None = None, call_titles: tuple[str, ...] = (), respectful_reactions: bool = True, fixed_title: str | None = None) -> None:
        self._inner, self._never = inner, list(never_say)
        # the fact pack's rule about money (28 Nov 2026): when set, a sentence that holds a rupee amount which is not one of these (a price-list amount) is never spoken; a short deflection is said instead
        self._allowed_paise = allowed_paise
        self._allowed_percents = allowed_percents   # PERCENT_GUARD: the percent figures the owner wrote; a sentence with another one is never spoken (None: the guard is off)
        self.replaced = False   # the last line given to stream() was not said: another one (a safe line) was. The opening line's audio is kept for later calls only when this is False
        self.item_names: frozenset[str] | None = None   # set with a fact pack (knows()): bare numbers said as a price are checked too
        self.own_numbers: frozenset[int] = frozenset()
        self.percents_blocked = 0
        self.no_prices = False      # this call's AI employee may not state a price: small and bare numbers count too, and a fee word is a price word (25 Dec 2026)
        self.school = False         # a school's incoming call: no amount answers a question about one child's account
        self._child_turns = 0
        self._price_turns = 0
        self._price_now = False     # ... this very turn
        self._safe_line_said: bool | None = None   # was a safe line said in this reply? One is enough (24 Dec 2026). None: no caller has spoken yet (an opening line, a preview): each line stands alone
        self._spoke = False         # was anything of this reply said already?
        self.openers = openers.Openers()   # no "yes" after a statement, no same acknowledgement in two replies running (app/telephony/openers.py)
        self._price_asked = False   # the caller's last turn, or the one before it, asked about a price: a bare "five hundred" in the next answer is an amount
        self._time_asked = False    # ... or about a time ("ಎಷ್ಟು ಗಂಟೆಗೆ" is both to the price reader): a clock time in the answer is then not an amount
        self.amounts_blocked = 0
        self.last_said: str | None = None   # what an incoming call's voice was really given for the last piece ("" = nothing); None on a goal call, which keeps `said_lines`
        self.hours_guard: Any = None   # hours_guard.Guard on a call with the shop's saved opening hours, set where the call's parts are built
        self._goal_tone = goal_tone   # set on an OUTBOUND goal call: no promise is spoken, and the tone's particles are taken out (app/telephony/promises.py, tone.py)
        self._addressed_name = addressed_name  # the called person's own name (Lead Desk): the only name "గారు" may follow, and only in Respectful
        self._titles_gender = titles_gender    # "male" / "female" when the name is unknown and the gender is known: Respectful may use sir / madam, at most twice in the call
        self._titles_used = 0
        self._fixed_title = fixed_title        # the business's title for EVERY caller (సార్ or మేడం): the other one is taken out of any line, goal call or not
        self._call_titles = call_titles        # సార్ / మేడం where the business allows them on a Telugu call (once clear: the instructions say when)
        self.reactions = reactions_mod.Reactions(enabled=respectful_reactions)   # no bare ఆ / ఆహా / ఓహో in front of a reply (app/telephony/reactions.py); the casual tone keeps them
        self.sample_rate = getattr(inner, "sample_rate", 24000)
        self.blocked = 0
        self.promises_blocked = 0
        self.repeats_blocked = 0
        self.honorifics_stripped = 0            # honorifics (గారు, గారి, గారికి ...) taken out of what the voice was about to say on this goal call: a metric
        self.bookish_words: list[str] = []      # the written words (app/agents/register/data/bookish.json) the voice was given on this goal call: a metric, nothing is swapped
        self.child_terms: list[str] = []        # words that must never name a child in a Respectful call (వాడు, పిల్లవాడి ...), spoken on this goal call: a metric
        self.refusals = 0                       # refusals to a person who may not hear the subject (12 Nov 2026): at most REFUSAL_LIMIT, then the short close and the hang-up
        self.everyday_swaps = 0                 # written forms swapped for what people say (ధన్యవాదాలు -> థాంక్స్ అండి, పేరెంట్స్ -> parents): a metric
        self.on_refusals_exhausted: Any = None  # set by the call session: the line closes after this turn
        # an INCOMING call (set by the call session): awaited before a sentence that says somebody will find out or call back. It writes the business's to-do and answers whether it did;
        # when it did not, the sentence is not spoken (owner, 1 Dec 2026: no promise that nothing stands behind)
        self.follow_up_gate: Any = None
        self.follow_ups_refused = 0
        # who the assistant says will follow up (set where the call's parts are built); None: the long-standing team lines, and no swap
        self.follow_up: follow_up_mod.FollowUp | None = None
        self.i_will_call_swapped = 0
        # what an incoming call says instead of "I have sent you the photos" (app/telephony/photo_claims.py): the real state in the call's language. None: nothing can be sent from this call, which is the usual case
        self.photo_state: Any = None
        self.photo_claims_replaced = 0
        self._photo_turns = 0
        self._photo_line_said = False
        self._refusal_closed = False
        self.speaks_as_a_man = False            # an AI employee made with a man's voice (set by the call; False: every line as it is written)
        self.said_lines: list[str] = []         # every line the voice was really given on a goal call, in order (after the guards): the call's transcript shows THESE, not the model's raw reply (12 Nov 2026)
        self.particles = 0                      # the polite particle (అండి / అండీ) spoken, and the sentences it was spoken in: particles per sentence
        self.sentences = 0
        self._code_lines: list[tuple[str, bool]] = []   # what the CODE handed over to be spoken in this turn and has not been spoken yet (letters only; `code_says`), and whether it is spoken whatever the never-say list holds
        self._asked: list[frozenset[str]] = []   # the questions already spoken on a goal call (as word sets): the same question is never spoken twice
        self._at_turn: tuple[tuple[frozenset[str], ...], frozenset[str], tuple[str, ...], int, int] = ((), frozenset(), (), 0, 0)   # what `unheard` goes back to
        self._tags: set[str] = set()             # the topic tags of the questions already asked ({q_parent}): the same POINT is never asked twice, in whatever words

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    def _as_spoken(self, text: str) -> str:
        """The speaker's own grammar: a copy of the assistant with a man's voice says "करता हूँ" (app/employees/copies.py); everybody else speaks the line as it is."""
        if not self.speaks_as_a_man:
            return text
        from app.employees.copies import as_a_man

        return as_a_man(text)

    def code_says(self, text: str) -> None:
        """The next words are one of the code's own fixed lines ("shall we not call you again?", 24 Dec 2026), not the model's: a goal call speaks them as they are, every time they are due. On an English goal call
        "we will not call you again" was taken for a promise and replaced, and a question asked a second time was dropped. Good for this text, once, until the caller's next turn."""
        from app.telephony import persona

        always = text in persona.DNC_CONFIRM.values() or text in persona.STOP_ACK.values()   # who asks not to be called hears a clear answer, always (24 Dec 2026)
        self._code_lines = [*self._code_lines[-3:], (self._letters(text), always)]

    def asks_again(self, text: str) -> None:
        """The code says a question of ours once more, or asks "anything else?" (24 Dec 2026): the line is looked at like the model's own words (promises, refusals, the never-say list), only it is not dropped as a repeat."""
        for sentence in re.split(r"(?<=[.?!।])\s+", text.strip()):
            words = _words(TAG.sub("", sentence))
            self._asked = [old for old in self._asked if not (words and old and len(words & old) / min(len(words), len(old)) >= 0.75)]
            self._tags.difference_update(TAG.findall(sentence))

    @staticmethod
    def _letters(text: str) -> str:
        return "".join(c for c in unicodedata.normalize("NFC", text).casefold() if unicodedata.category(c)[0] in "LMN")

    def _code_line(self, piece: str) -> str | None:
        """The voice gets a line in pieces: each must be exactly the next part of a line the code handed over. "always": also when a word of it is on the never-say list; "code": any other line of the code; None: the model's words."""
        letters = self._letters(piece)
        for i, (line, always) in enumerate(self._code_lines):
            if letters and line.startswith(letters):
                self._code_lines[i] = (line[len(letters):], always)
                return "always" if always else "code"
        return None

    def _refusal_words(self, sentence: str) -> bool:
        """Exactly "shall we not call you again?" or a sentence of "we will not call you again", whoever writes it: the model may have to ask it too, and what it says about not calling is recorded (triggers.says_wont_call).
        No other line of the code is excused in the model's mouth: "someone will call you back" is true only when the code says it."""
        from app.telephony import persona, triggers

        known = [*persona.DNC_CONFIRM.values()] + [line.split(",", 1)[1] for line in persona.DNC_CONFIRM.values()]   # (the voice may get "Sorry," as a piece of its own)
        known += [part for line in persona.STOP_ACK.values() for part in re.split(r"(?<=[.?!।])\s+", line) if triggers.says_wont_call(part)]
        plain = self._plain(TAG.sub("", sentence))   # (the model puts a topic tag before every question)
        return bool(plain) and plain in {self._plain(k) for k in known}

    def _goal_words(self, text: str, language: str) -> str:
        """The model's words on a goal call: each sentence is checked, except the ones about not calling again, which are spoken as they are, also the second time."""
        sentences = re.split(r"(?<=[.?!।])\s+", text.strip())
        if not any(self._refusal_words(s) for s in sentences):
            return self._goal_line(text, language)
        return " ".join(filter(None, (TAG.sub("", s).strip() if self._refusal_words(s) else self._goal_line(s, language) for s in sentences)))

    def _without_repeats(self, text: str) -> str:
        """Owner, 11 Nov 2026: "do not ask the same question twice". Two ways to catch it. (1) TAGS: the model puts a topic tag in curly braces at the start of every question ({q_parent}); a question whose tag was already used is the same
        point asked again, in other words, and is not spoken. The tags are removed from everything spoken. (2) WORDS: a question of three words or more, three quarters of whose words (of the shorter one) are in a question
        already spoken on this call, is not spoken again."""
        kept: list[str] = []
        for sentence in re.split(r"(?<=[.?!])\s+", text.strip()):
            tags = TAG.findall(sentence)
            sentence = TAG.sub("", sentence).strip()
            if tags and any(t in self._tags for t in tags):
                self.repeats_blocked += 1
                logger.info("repeat blocked: a point already asked on this call (same tag)")   # no text in the log
                continue
            if "?" in sentence:
                words = _words(sentence)
                if len(words) >= 3 and any(len(old) >= 3 and len(words & old) / min(len(words), len(old)) >= 0.75 for old in self._asked):
                    self.repeats_blocked += 1
                    logger.info("repeat blocked: a question already asked on this call")   # no text in the log
                    continue
                self._asked.append(words)
            self._tags.update(tags)
            if sentence:
                kept.append(sentence)
        return " ".join(kept)

    def _titles(self, said: str) -> str:
        """sir / madam (the 30 Oct 2026 removal applies outside Respectful): Respectful may use them when the name is unknown and the gender is known, at most twice in the call; everywhere else they are taken out."""
        from app.agents.register import address

        found = address.gendered_words(said)
        if not found:
            return said
        if self._goal_tone == "respectful" and self._titles_gender and len(found) + self._titles_used <= 2:
            self._titles_used += len(found)
            return said
        return address.clean(said, self._call_titles)

    @staticmethod
    def _plain(sentence: str) -> str:
        """A sentence as letters only (no punctuation, spaces, particles, tags): how a refusal or an invitation is recognised."""
        text = unicodedata.normalize("NFC", sentence).casefold().replace("\u200c", "")
        text = re.sub(r"అండీ|అండి|andi", "", text)
        return "".join(c for c in text if unicodedata.category(c)[0] in "LMN")

    def _refusals(self, text: str, language: str) -> str:
        """A person who may not hear the subject is refused at most REFUSAL_LIMIT times (owner, 12 Nov 2026: one line said five times, then "ఇంకేమైనా ఉంటే చెప్పండి"). A refusal is a sentence the model tagged {refusal} or one of the fixed refusal lines;
        the one after the limit, and any "anything else?" invitation after a refusal, is replaced by the short close, and the line is told to hang up after this turn."""
        from app.telephony import closing, persona
        from app.telephony import tone as tone_mod

        if language not in ("te", "en"):
            return REFUSAL_TAG.sub("", text)
        refusal_lines = {self._plain(v) for table in (tone_mod.ONLY_PARENTS_TE, tone_mod.ONLY_PARENTS_2_TE) for v in table.values()} | {self._plain(tone_mod.ONLY_PARENTS_EN), self._plain(tone_mod.ONLY_PARENTS_2_EN)}
        invitations = {self._plain(v) for v in tone_mod.CLOSE_TE.values()} | {self._plain("Anything else you would like to say?")} | {self._plain(form) for v in persona.ANYTHING_ELSE.values() for form in (v, closing.without_first_okay(v))}   # (with and without its okay: phone_llm.py)
        close = tone_mod.REFUSED_CLOSE_TE.get(self._goal_tone or "friendly", tone_mod.REFUSED_CLOSE_TE["friendly"]) if language == "te" else tone_mod.REFUSED_CLOSE_EN
        kept: list[str] = []
        for sentence in re.split(r"(?<=[.?!])\s+", text.strip()):
            tagged = bool(REFUSAL_TAG.search(sentence))
            clean = REFUSAL_TAG.sub("", sentence).strip()
            plain = self._plain(clean)
            if tagged or plain in refusal_lines:
                self.refusals += 1
                if self.refusals > tone_mod.REFUSAL_LIMIT:
                    kept.append(close)
                    self._close_after_refusals()
                    break   # nothing after the close is spoken
            elif self.refusals and plain in invitations:
                kept.append(close)   # no "anything else?" after a refusal
                self._close_after_refusals()
                continue
            kept.append(clean)
        return " ".join(s for s in kept if s)

    def _close_after_refusals(self) -> None:
        if not self._refusal_closed:
            self._refusal_closed = True
            logger.info("refusals closed: n=%d", self.refusals)   # a count, never the line
            if self.on_refusals_exhausted is not None:
                self.on_refusals_exhausted()

    def _goal_line(self, text: str, language: str) -> str:
        """What a goal call's voice is really given: no promise, no giving up, no honorific, no repeated point, no tag; and the metrics of what was said. "" = nothing to say."""
        from app.agents import register
        from app.telephony import promises, tone

        assert self._goal_tone is not None  # noqa: S101 - the caller checks
        text = self._refusals(text, language)
        if not text:
            return ""
        plain = TAG.sub("", text)
        word = promises.find(plain)
        if word == "gives_up":
            self.promises_blocked += 1
            logger.info("goal dropped blocked: kind=gives_up language=%s tone=%s", language, self._goal_tone)
            self.replaced = True
            return tone.ACK_LINE_TE.get(self._goal_tone, tone.ACK_LINE_TE["friendly"]) if language == "te" else promises.safe_line(language, self._goal_tone)
        if word is not None:
            self.promises_blocked += 1
            logger.info("promise blocked: kind=%s language=%s tone=%s", word, language, self._goal_tone)   # the closed word only, never the line
            self.replaced = True
            return promises.safe_line(language, self._goal_tone)
        n_honorifics = tone.honorifics_in(plain, self._goal_tone, language, self._addressed_name)   # exactly what soften() takes out: the count a call reports is what was really removed
        if n_honorifics:
            self.honorifics_stripped += n_honorifics
            logger.info("honorific stripped: n=%d", n_honorifics)   # a count, never the line
        said = self._without_repeats(tone.soften(text, self._goal_tone, language, self._addressed_name))
        said = LOOSE_TAG.sub("", said).strip()
        said = self._titles(said)
        said, swapped = tone.everyday(said, self._goal_tone, language)
        if swapped:
            self.everyday_swaps += swapped
            logger.info("everyday forms swapped: n=%d", swapped)   # a count, never the line
        if said:
            self.particles += tone.particles_in(said)
            self.sentences += tone.sentences_in(said)
            found = register.bookish_in(language, said)
            if found:
                self.bookish_words.extend(found)
                logger.info("bookish words spoken: n=%d words=%s", len(found), ",".join(found))   # list words only, never the line
            kids = register.child_terms_in(language, said)
            if kids:
                self.child_terms.extend(kids)
                logger.info("child terms spoken: n=%d words=%s", len(kids), ",".join(kids))
        return said

    def knows(self, pack: Any) -> None:
        """The call's fact pack: the shop's item names, and the numbers the owner wrote, for the check of bare numbers. No pack: that check is off."""
        if pack is not None:
            self.item_names, self.own_numbers = pack.names, pack.own_numbers

    def unheard(self) -> None:
        """Nothing of the reply since the caller's last words was heard (they went on speaking, 28 Dec 2026): its questions were not asked, its refusals not said."""
        self._asked, tags, self.said_lines[:], self.refusals, self._titles_used = list(self._at_turn[0]), self._at_turn[1], self._at_turn[2], self._at_turn[3], self._at_turn[4]
        self._tags = set(tags)
        self.openers.unheard()

    def note_caller(self, text: str) -> None:
        """The caller's last words (the phone session tells the voice before each reply): only whether a price was asked is kept, never the words."""
        self._at_turn = (tuple(self._asked), frozenset(self._tags), tuple(self.said_lines), self.refusals, self._titles_used)
        from app.telephony.clock_words import asks_a_time, without_how_late
        from app.telephony.fact_pack import asks_price
        from app.telephony.spoken_amounts import FEE_WORDS

        no_time = without_how_late(text)   # ("at how many hours" asks for no price)
        asked = asks_price(no_time) or self.no_prices and FEE_WORDS.search(no_time) is not None
        if asked:
            self._price_turns = 2   # this answer and the next one: "ధర ఎంత?", then "మెరూన్ ది" (24 Dec 2026)
        else:
            self._price_turns = max(0, self._price_turns - 1)
        self._price_asked = self._price_turns > 0
        self._price_now = asked
        if self.school:
            asked_of = _NO_ACCOUNT.sub(" ", text)
            if CHILD_MONEY.search(asked_of):
                self._child_turns = CHILD_ACCOUNT_TURNS
            elif ASKS_GENERAL.search(text):
                self._child_turns = 0
            elif OWN_CHILD.search(asked_of) and not _JOINS_SCHOOL.search(text) and not _CLASS_NAMED.search(text):
                self._child_turns = CHILD_ACCOUNT_TURNS
            else:
                self._child_turns = max(0, self._child_turns - 1)
        self._photo_turns = PHOTO_TURNS if photo_claims.names_photos(text) else max(0, self._photo_turns - 1)   # "yes, I have sent them" is about the photos asked for a moment ago
        self._photo_line_said = False
        self._safe_line_said = False
        self._spoke = False
        self._caller_said = text   # (this turn only, for `false_yes`; never logged)
        self.openers.heard(text)
        self._time_asked = asks_a_time(text)   # (this turn only; the price question counts for two answers)
        if self.hours_guard is not None:
            self.hours_guard.owner_line = lambda language: self._who_finds_out(SAFE.get(language, SAFE["en"]), language)   # a festival nobody saved: the line that names who finds out (it opens the to-do)
            self.hours_guard.heard(text)
        self._code_lines = []

    def stream(self, text: str, language: str, *args: Any, **kwargs: Any) -> AsyncIterator[bytes]:
        self.replaced = False
        code_line = self._code_line(text)
        ours = code_line is not None or self._safe_line_said is None or text == self.ready_answer(language)   # the code's own words (or the opening line): their yes is never taken out
        if not ours and not self._spoke:
            self.openers.wrote(text)
        if code_line is None and self._goal_tone is None and self._safe_line_said is not None:   # (once a caller has spoken: the opening line is the shop's own)
            text = self._true_photos(text, language)
            if not text:
                self.last_said = ""
                return _silence()
        if code_line is None:
            text = false_yes.checked(text, language, first=not self._spoke and self._goal_tone is None, caller=getattr(self, "_caller_said", ""))   # no "yes" in front of "I don't know"
        if self._goal_tone is None:
            self.last_said = ""
        if self.hours_guard is not None and code_line is None and self._goal_tone is None:
            text, wrote = self._right_hours(text, language), text
            ours = ours or text != wrote   # (the saved hours may begin with a yes of the code's)
            if not text:
                return _silence()
        said = text if code_line == "always" or self._refusal_words(text) else safe_line(text, self._never, language)
        if code_line is not None and said == text and self._goal_tone is not None:
            pass   # the code's own line: no promise to look for, no repeat to drop, no word to change (the never-say list was looked at above)
        elif said == text and self._allowed_percents is not None and self._goal_tone is None and percent_guard.violations(text, self._allowed_percents):
            self.percents_blocked += 1
            logger.info("percent blocked: language=%s", language)   # a closed line, never the figure or the sentence
            said = self._deflect(SAFE.get(language, SAFE["en"]), language)
        elif said == text and self._allowed_paise is not None and self._goal_tone is None:
            if self._unlisted_amount(text, language):
                said = self._once(CHILD_ACCOUNT_SAFE.get(language, CHILD_ACCOUNT_SAFE["en"])) if self._child_turns else self._deflect(PRICE_SAFE.get(language, SAFE.get(language, SAFE["en"])), language, price=True)
        elif said != text:
            self.blocked += 1
            if self._goal_tone is not None:   # (the usual safe line says "I will check with the team and get back to you": a promise a goal call cannot keep)
                from app.telephony import promises

                self.replaced = True
                said = promises.safe_line(language, self._goal_tone)
            else:
                said = self._deflect(said, language)
        elif self._goal_tone is not None and self._allowed_paise is not None and self._unlisted_amount(text, language):   # a goal call too says only listed prices and the amounts of the goal (24 Dec 2026)
            said = self._once(self._goal_price_line(language))
        elif self._goal_tone is not None:
            said = self._goal_words(text, language)
            if not said:
                return _silence()
        if not said:   # the safe line was said already in this reply
            return _silence()
        if said and self._fixed_title:
            from app.agents.register import address

            said = address.clean(said, self._call_titles)   # (only the fixed title is allowed: a title the model wrote for the other gender is taken out)
        if said:
            before = self.reactions.stripped
            said = self.reactions.filter(said, language)
            if self.reactions.stripped != before:
                logger.info("bare interjection taken out: n=%d", self.reactions.stripped - before)   # a count, never the line
            if not said:
                return _silence()
        said = self._as_spoken(said)
        if self.follow_up is not None and self._goal_tone is None and said:
            said, swapped = follow_up_mod.without_i_will_call(said, language, self.follow_up)
            if swapped:
                self.i_will_call_swapped += swapped
                logger.info("first-person call promise swapped: n=%d language=%s", swapped, language)   # a count, never the line
        if self._goal_tone is None and said and code_line is None and self._safe_line_said is not None:   # (once a caller has spoken: the opening line is the shop's own)
            said = without_stock(said, language, spoken=self._spoke)
            if not said:
                return _silence()
        said = self._as_spoken(said)   # (once more: a line put in after the first time)
        judged = said
        if not ours and not self._spoke and not self.replaced:   # last of all: every check above and the one below judges the words with their yes, which says that something was agreed to
            before = self.openers.taken_out
            said = self.openers.checked(said, only_yes=self._goal_tone is not None)
            if self.openers.taken_out != before:
                logger.info("reply opener taken out: language=%s", language)   # a closed line, never the words
        self._spoke = True
        if self._safe_line_said is not None:
            self.openers.said(said)
        if self._goal_tone is not None and said:
            self.said_lines.append(said)
        if self.follow_up_gate is not None and self._goal_tone is None and said:
            from app.telephony import promises

            if promises.follow_up_promised([judged], self.follow_up.name if self.follow_up else None) or any(photo_claims.claims(s, about=self._photo_turns > 0) == "theirs" for s in photo_claims.sentences(judged)):
                return self._once_written(said, language, args, kwargs)
        if self._goal_tone is None:
            self.last_said = said   # the pipeline keeps this in the history and the transcript, not what the model wrote (24 Dec 2026)
        result: AsyncIterator[bytes] = self._inner.stream(said, language, *args, **kwargs)
        return result

    def holds_piece(self, piece: str) -> bool:
        """Must the first words of a reply wait for the end of their sentence (a time that is not a saved one, app/telephony/hours_guard.py)?"""
        return self._goal_tone is None and (cut_inside(piece) or photo_claims.unfinished(piece, about=self._photo_turns > 0) or self.hours_guard is not None and bool(self.hours_guard.holds(piece)))

    def instead_of_silence(self, language: str) -> str:
        """The last net (24 Dec 2026): the model wrote a reply and the checks here left nothing of it. The one line the caller then hears, to be given to stream() like any other: the shop's hours when they asked about them,
        else "I will ask the owner"; a goal call promises nothing and asks them to say it again. "" when something was said, or nobody has spoken yet."""
        if self._safe_line_said is None or self._spoke:
            return ""
        if self._goal_tone is not None:
            from app.telephony import apology

            line = apology.lines_of(language)[0]
        else:
            hours = getattr(self.hours_guard, "hours_line", None)
            line = (str(hours(language)) if callable(hours) else "") or self._who_finds_out(SAFE.get(language, SAFE["en"]), language)
        self.code_says(line)
        logger.info("nothing was left of a reply: one line is said instead language=%s", language)   # never the words
        return line

    def photo_line(self, language: str) -> str:
        """The true line about photos on this call: what really became of them, else that nothing can be sent from here and who gets back to the caller."""
        state = self.photo_state(language) if callable(self.photo_state) else None
        return str(state) if state else follow_up_mod.photo_line(language, self.follow_up or follow_up_mod.TEAM)

    def _true_photos(self, text: str, language: str) -> str:
        """The piece with every sentence that says photos were sent, are being sent or will be sent by us replaced by the true line, once in a reply. Nothing such in it: the piece as it came."""
        parts = photo_claims.sentences(text)
        about = self._photo_turns > 0
        can_send = callable(self.photo_state) and self.photo_state(language) is not None   # (a business that cannot send photos from a call: as it always was)
        false = [photo_claims.claims(part, about=about) == "ours" or (can_send and photo_claims.says_they_go(part)) for part in parts]
        if not any(false):
            return text
        self.photo_claims_replaced += 1
        logger.info("photo claim replaced: language=%s", language)   # a closed line, never the sentence
        self.replaced = True
        kept: list[str] = []
        for part, wrong in zip(parts, false, strict=True):
            if not wrong:
                kept.append(part)
            elif not self._photo_line_said:
                self._photo_line_said = True
                kept.append(self.photo_line(language))
            if wrong and can_send and (asks := photo_claims.question_after(part)):
                kept.append(asks)
        return " ".join(kept)

    def ready_answer(self, language: str) -> str:
        """The code's own answer when the caller clearly asked about the opening hours, said before the model's words; "" otherwise."""
        return "" if self.hours_guard is None or self._goal_tone is not None else str(self.hours_guard.ready_answer(language))

    def _right_hours(self, text: str, language: str) -> str:
        """The piece with a wrong opening time or day replaced by the saved one, and the code's answer to a question about the hours (app/telephony/hours_guard.py)."""
        before = self.hours_guard.wrong_times, self.hours_guard.dodges
        said: str = self.hours_guard.check(text, language)
        if (self.hours_guard.wrong_times, self.hours_guard.dodges) != before:
            logger.info("opening hours put right: language=%s", language)   # a closed line, never the time or the sentence
        return said

    def _unlisted_amount(self, text: str, language: str) -> bool:
        """Does the sentence hold a rupee amount that is not allowed, or one that cannot be read?"""
        from app.telephony.clock_words import without_half_hours, without_times
        from app.telephony.fact_pack import UNKNOWN, all_amounts_paise, half_left_on_a_call
        from app.telephony.spoken_amounts import bare_paise, possible_prices

        assert self._allowed_paise is not None  # noqa: S101 - the caller checks
        # both readers get the text without its clock times. "This turn asked the price" (not the two-turn memory) keeps a doubtful one as an amount: "how much?" "ten and a half"; one turn later "come at half past ten" is a time
        low = " ".join(text.split()).casefold()
        named = any(len(n) >= 4 and n in low for n in self.item_names or ())
        text = without_times(without_half_hours(text, item_named=named, time_asked=self._time_asked and not self._price_now, price_before=self._price_asked), price_asked=self._price_now or named, time_asked=self._time_asked)
        amounts = all_amounts_paise(text, price_context=self._price_asked)
        if self.item_names is not None:   # a bare "14,000" said as a price
            amounts += bare_paise(text, price_context=self._price_asked, names=self.item_names, known=self.own_numbers)
        if self.no_prices:
            amounts += possible_prices(text, asked=self._price_asked)
        if half_left_on_a_call(text, pointed=named or self._price_asked):
            amounts.append(UNKNOWN)
        if all(a in self._allowed_paise for a in amounts) and not (amounts and self._child_turns):
            return False
        self.amounts_blocked += 1
        logger.info("amount blocked: language=%s", language)   # a closed line, never the amount or the sentence
        return True

    def _goal_price_line(self, language: str) -> str:
        from app.telephony import promises

        return PRICE_UNSURE.get(language) or promises.safe_line(language, self._goal_tone or "friendly")

    def _once(self, line: str) -> str:
        """The safe line, at most once in one reply; "" = it was said already, so nothing is said for this sentence."""
        self.replaced = True
        if self._safe_line_said:
            return ""
        if self._safe_line_said is not None:
            self._safe_line_said = True
        return line

    def _deflect(self, team_line: str, language: str, *, price: bool = False) -> str:
        """The safe line said instead of a blocked one: the long-standing team line, or the one naming who follows up."""
        return self._once(self._who_finds_out(team_line, language, price=price))

    def _who_finds_out(self, team_line: str, language: str, *, price: bool = False) -> str:
        if self.follow_up is not None and self.follow_up.value != "team":
            return follow_up_mod.price_line(language, self.follow_up) if price else follow_up_mod.deflect_line(language, self.follow_up)
        return team_line

    async def _once_written(self, said: str, language: str, args: tuple[Any, ...], kwargs: dict[str, Any]) -> AsyncIterator[bytes]:
        """A promise is spoken only after it is written down."""
        from app.telephony import promises

        try:
            written = await self.follow_up_gate()
        except Exception:  # noqa: BLE001 - not written: not promised
            written = False
        if not written:
            self.follow_ups_refused += 1
            logger.warning("follow_up not_recorded: the promise was not spoken language=%s", language)   # never the line
            said = promises.safe_line(language, "friendly")
        said = self._as_spoken(said)
        self.last_said = said
        async for chunk in self._inner.stream(said, language, *args, **kwargs):
            yield chunk

    def as_said(self, text: str, language: str) -> str:
        """A piece of the model's reply (for example what was heard of it before a barge-in) the way the guards would have spoken it: no honorific where it is not allowed, no topic tag. No counter moves."""
        text = self._as_spoken(text)
        if self._goal_tone is None:
            return text
        from app.telephony import tone

        softened = tone.everyday(tone.soften(REFUSAL_TAG.sub("", text), self._goal_tone, language, self._addressed_name), self._goal_tone, language)[0]
        return " ".join(LOOSE_TAG.sub("", TAG.sub("", softened)).split()) or text
