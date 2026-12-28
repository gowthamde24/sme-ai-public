"""The invitation before a goodbye (owner's phone test, 1 Dec 2026: the assistant said "సరే అండి, ఇంకేమైనా ఉంటే చెప్పండి, thanks bye" and hung up: it asked the person to speak and gave them no time).

The rule, in code and not only in the instructions:
  * an invitation ("anything else?") ENDS the assistant's turn: whatever the model wrote after it (the goodbye, the end mark) is not spoken, and nothing hangs up;
  * the person's "no / nothing / that's all" is answered by one short goodbye, and the call ends (they can still talk over it);
  * about five seconds of quiet: one short goodbye, the same way (app/telephony/call_session.py);
  * anything else they say is answered and the call goes on;
  * the assistant invites at most once in a call.
"Do not call me" and the close after a second refusal never invite (they are decided elsewhere and end at once). Pure functions and one stream filter; nothing is logged."""

# ruff: noqa: E501
from __future__ import annotations

import re
import unicodedata
from collections.abc import AsyncIterator

INVITE_WAIT_S = 8.0   # quiet after the invitation (counted once our words have played) before the one short goodbye (24 Dec 2026: 5 s was short for someone thinking or asking a person beside them)

# where an invitation starts: "anything else" as people say it in the call languages
_STEM = re.compile(
    r"ఇంకేమైనా|ఇంకేమన్నా|ఇంకా ఏమైనా|ఇంకేదైనా|ఇంకా ఏదైనా|\banything else\b|\bany other (?:questions?|doubts?)\b|और कुछ|कुछ और|ಇನ್ನೇನಾದರೂ|ಇನ್ನೇನಾದ್ರೂ|ಬೇರೆ ಏನಾದರೂ|ಬೇರೆ ಏನಾದ್ರೂ|"
    r"வேற ஏதாவது|வேறு ஏதாவது|വേറെ എന്തെങ്കിലും|आणखी काही",
    re.IGNORECASE)
# where the goodbye the model glued onto it starts
_BYE_START = re.compile(
    r"\[END\]|\bthank you\b|\bthanks\b|\bbye\b|\bgoodbye\b|\bhave a\b|\btake care\b|థాంక్స్|థ్యాంక్స్|థాంక్యూ|ధన్యవాదాలు|బై(?=$|[\s.,!?])|బాయ్|धन्यवाद|शुक्रिया|बाय(?=$|[\s.,!?।])|"
    r"ಧನ್ಯವಾದ|ಥ್ಯಾಂಕ್ಸ್|ಬೈ(?=$|[\s.,!?])|நன்றி|பை(?=$|[\s.,!?])|നന്ദി|ബൈ(?=$|[\s.,!?])",
    re.IGNORECASE)
_SENTENCE_END = re.compile(r"[.?!।\n]")
# it asks them to speak NOW (a question, or "if there is, tell me") ...
_ASKS = re.compile(
    r"\?|ఉంటే|ఉందా|ఉన్నాయా|కావాలా|చెప్పండి|చెప్పు|అడగండి|అడుగు|\btell me\b|\bi can (?:help|do)\b|\b(?:can|could|may) i (?:help|do)\b|\blet me know\b|\bask\b|\byou(?:'d| would)? (?:like|want|need)\b|बताइए|बताएं|बताओ|पूछ|ಇದ್ರೆ|ಇದ್ದರೆ|ಇದೆಯಾ|ಹೇಳಿ|"
    r"இருந்தா|இருக்கா|சொல்லுங்க|ഉണ്ടെങ്കിൽ|ഉണ്ടോ|പറയൂ|असेल|आहे का|सांगा",
    re.IGNORECASE)
# ... and is not "if there is anything else, CALL US" (that is part of a goodbye)
_LATER = re.compile(r"\bcall\b|\bmessage\b|\bwhatsapp\b|\bcontact\b|కాల్|ఫోన్|మెసేజ్|कॉल|फोन|ಕಾಲ್|ಫೋನ್|கால்|போன்|കോൾ|വിളിക്ക", re.IGNORECASE)


def _is_invitation(segment: str) -> bool:
    return _ASKS.search(segment) is not None and _LATER.search(segment) is None


def _clause_end(text: str, start: int, stem_end: int, *, final: bool) -> int | None:
    """Where the invitation that starts at `start` ends: after its sentence's end mark, or just before the goodbye glued onto it. None: more of the reply is needed to know."""
    stop = _SENTENCE_END.search(text, stem_end)
    bye = _BYE_START.search(text, stem_end)
    if bye is not None and (stop is None or bye.start() < stop.start()):
        return bye.start()
    if stop is not None:
        return stop.end()
    return len(text) if final else None


def has_invitation(text: str) -> bool:
    """Does this line ask the other person whether there is anything else?"""
    for found in _STEM.finditer(text or ""):
        end = _clause_end(text, found.start(), found.end(), final=True)
        if end is not None and _is_invitation(text[found.start():end]):
            return True
    return False


# the small words an invitation starts with, before "anything else": "is there", "do you need", "क्या आपको", "మీకు", "ನಿಮಗೆ"
_LEADS_IN = frozenset(("is are there there's do does did you need want have would like to know can could may i we help with if tell me let any please so and or also for your "
                       "मुझे क्या आपको आपका आपकी आप अगर कोई मैं और तो फिर మీకు మీరు మరి ఇక ఇంకా మీ ನಿಮಗೆ ನಿಮ್ಮ ನೀವು ಮತ್ತೆ ಮತ್ತು ಇನ್ನು").split())


def news_before_invitation(sentence: str) -> str:
    """"Sunday is noted, is there anything else?" -> "Sunday is noted.": what a sentence says before it invites; empty when that is nothing."""
    for found in _STEM.finditer(sentence):
        end = _clause_end(sentence, found.start(), found.end(), final=True)
        if end is not None and _is_invitation(sentence[found.start():end]):
            head = sentence[:found.start()].split()
            while head and head[-1].casefold() in _LEADS_IN:
                head.pop()
            news = _tidy(" ".join(head))
            return news if has_substance(news) and any(word not in _LEADS_IN for word in _words(news).split()) else ""
    return ""


def _tidy(segment: str) -> str:
    """The invitation as it is spoken: no comma left hanging where the goodbye was cut off."""
    out = segment.rstrip(" ,;:-–—\n")
    return out if not out or out[-1] in ".?!।" else out + "."


class InvitationFilter:
    """The model's reply, passed through until it invites. `first`: may this reply still invite (nobody invited earlier in the call)?
    After the stream: `invited` (this reply ended on the invitation), `dropped` (a SECOND invitation was left out)."""

    def __init__(self, *, first: bool) -> None:
        self.first = first
        self.invited = False
        self.dropped = False

    async def run(self, pieces: AsyncIterator[str]) -> AsyncIterator[str]:
        async for out in (self._until_invited(pieces) if self.first else self._without_inviting(pieces)):
            if out:
                yield out

    async def _until_invited(self, pieces: AsyncIterator[str]) -> AsyncIterator[str]:
        text = ""
        sent = 0       # how much of `text` has been passed on
        looked = 0     # invitations before this point are settled
        async for piece in pieces:
            if self.invited:
                continue   # the rest of the reply is read to the end (the model's usage is counted) and never spoken
            text += piece
            while True:
                found = _STEM.search(text, looked)
                if found is None:
                    yield text[sent:]
                    sent = len(text)
                    break
                if found.start() > sent:
                    yield text[sent:found.start()]
                    sent = found.start()
                end = _clause_end(text, found.start(), found.end(), final=False)
                if end is None:
                    break   # held back until it is clear where the invitation ends
                looked = max(end, found.end())
                if _is_invitation(text[found.start():end]):   # (else, "if there is anything else, call us": part of a goodbye, passed on with what follows)
                    self.invited = True
                    yield _tidy(text[sent:end])
                    sent = len(text)
                    break
        if not self.invited and len(text) > sent:
            found = _STEM.search(text, looked)
            if found is not None and _is_invitation(text[found.start():]):   # the reply ended inside the invitation
                self.invited = True
                yield _tidy(text[sent:])
            else:
                yield text[sent:]

    def _allowed(self, sentence: str) -> str:
        """One sentence of a reply that may not invite again: a second invitation goes, whole; a goodbye glued behind it stays."""
        for found in _STEM.finditer(sentence):
            end = _clause_end(sentence, found.start(), found.end(), final=True)
            if end is not None and _is_invitation(sentence[found.start():end]):
                self.dropped = True
                tail = sentence[end:]
                news = news_before_invitation(sentence)   # (24 Dec 2026: the news in front of it went too, and the caller heard nothing)
                return (news + " " if news else "") + (tail if _BYE_START.match(tail) else "")
        return sentence

    async def _without_inviting(self, pieces: AsyncIterator[str]) -> AsyncIterator[str]:
        """After the call's one invitation, a reply is passed on a sentence at a time (its first words cannot be taken back once spoken)."""
        text = ""
        async for piece in pieces:
            text += piece
            while (stop := _SENTENCE_END.search(text)) is not None:
                yield self._allowed(text[:stop.end()])
                text = text[stop.end():]
        if text:
            yield self._allowed(text)


# ---- "no, nothing, that's all" ------------------------------------------------------------------------------------------------------------------
_POLITE = ("thank you so much", "thank you", "thanks", "okay", "ok", "sir", "madam", "ji", "జీ", "ಜೀ", "जी", "andi", "మేడం", "మేడమ్", "సార్", "సర్", "మేడమ్ గారు", "सर", "मैडम", "मैम", "ಮೇಡಂ", "ಸರ್", "மேடம்", "சார்", "മാഡം", "സർ", "मॅडम", "అండీ", "అండి", "సరే", "ఓకే", "థాంక్స్", "థ్యాంక్స్", "థాంక్యూ", "ధన్యవాదాలు", "जी", "ठीक है", "धन्यवाद", "ರೀ", "ಸರಿ", "ಧನ್ಯವಾದ",
           "ಥ್ಯಾಂಕ್ಸ್", "சரிங்க", "சரி", "ங்க", "நன்றி", "ശരി", "നന്ദി", "बरं", "ठीक आहे",
           "ओके", "ओक", "ओके जी", "ಓಕೆ", "ಓಕೆ ರೀ", "ಓಕೇ",
           "ఓ.కే", "ఓకె", "అలాగే", "అలాగేనండి", "సరేనండి", "సరేనండీ", "ఓకేనండి", "ओ.के", "ठीक", "अच्छा", "ಓ.ಕೆ", "ಒಕೆ", "ಆಯ್ತು", "alright", "all right", "fine",
           "థాంక్ యూ", "థ్యాంక్ యూ", "థ్యాంక్యూ", "थैंक यू", "थैंक्यू", "थैंक्स", "ಥ್ಯಾಂಕ್ ಯೂ", "ಥ್ಯಾಂಕ್ಯೂ", "ಥಾಂಕ್ ಯು")   # (24 Dec 2026, gate D: "okay" as a Hindi or Kannada recogniser writes it, the word of a synthetic call that ended after it)
_THANKS = re.compile(r"\bthank|థాంక్|థ్యాంక్|ధన్యవాద|धन्यवाद|थैंक|ಧನ್ಯವಾದ|ಥ್ಯಾಂಕ್|ಥಾಂಕ್|நன்றி|നന്ദി", re.IGNORECASE)
_NOTHING = (
    "no i am fine", "no i'm fine", "i am good", "i'm good", "no questions", "nothing else", "nothing more", "nothing", "that is all", "that's all", "thats all", "that is it", "that's it", "thats it", "all good", "not now", "no", "nope",
    "ledu", "ledhu", "em ledu", "emi ledu", "inkem ledu", "anthe", "vaddu",
    "ఇంకా ఏమీ లేదు", "ఇంకా ఏం లేదు", "ఇంకేమీ లేదు", "ఇంకేమి లేదు", "ఇంకేం లేదు", "ఇంకేమీ లేవు", "ఇంకేం లేవు", "ఏమీ లేదు", "ఏమి లేదు", "ఏం లేదు", "ఏమీ లేవు", "ఏం లేవు", "ఏం లేదండి", "ఏం లేదండీ", "ఏమీ లేదండి", "ఇంకేం లేదండి", "ఇంకేమీ లేదండి", "ఏం వద్దు", "లేదండీ", "లేదండి", "లేదు", "లేవండి", "లేవు", "అంతేనండి", "అంతేనండీ", "అంతే", "వద్దండి", "వద్దు", "చాలు",
    "और कुछ नहीं", "कुछ नहीं", "नहीं", "बस इतना ही", "बस इतना", "बस",
    "ಇನ್ನೇನೂ ಇಲ್ಲ", "ಏನೂ ಇಲ್ಲ", "ಏನಿಲ್ಲ", "ಇಲ್ಲ", "ಅಷ್ಟೇ", "ಬೇಡ",
    "ஒன்னும் இல்ல", "ஒண்ணும் இல்ல", "ஒன்றும் இல்லை", "இல்லை", "இல்ல", "அவ்ளோதான்", "அவ்வளவுதான்", "வேண்டாம்",
    "ഒന്നുമില്ല", "ഇല്ല", "അത്രേ ഉള്ളൂ", "വേണ്ട",
    "काही नाही", "नाही", "एवढंच",
)


def _words(text: str) -> str:
    """The letters and marks of each word, in order, one space between (no punctuation)."""
    t = unicodedata.normalize("NFC", text or "").casefold().replace("‌", "").replace("’", "'")
    return " ".join("".join(c if unicodedata.category(c)[0] in "LMN" or c == "'" else " " for c in t).split())


_POLITE_SET = sorted({_words(p) for p in _POLITE}, key=len, reverse=True)
_NOTHING_SET = sorted({_words(p) for p in _NOTHING}, key=len, reverse=True)


def nothing_more(text: str) -> bool:
    """Asked "anything else?", the person says there is nothing more, and says NOTHING ELSE ("no, what are the fees?" is a question). A bare "okay" is left to the model."""
    rest = _words(text)
    if not rest or len(rest) > 80:
        return False
    said_nothing = False
    while rest:
        for group, counts in ((_NOTHING_SET, True), (_POLITE_SET, False)):
            hit = next((p for p in group if rest == p or rest.startswith(p + " ")), None)
            if hit is not None:
                rest = rest[len(hit):].strip()
                said_nothing = said_nothing or counts
                break
        else:
            return False
    return said_nothing or _THANKS.search(text) is not None


# ---- a goodbye only after a turn that is not a question (3 Dec 2026, the owner's second Bhavani call: the caller asked 'కాస్ట్ చెప్తారా?' and the answer came with 'సరే, thank you, bye!' and a hang-up) -------------------------
_QUESTION_WORDS = re.compile(
    r"\?|\b(?:what|how|when|where|who|whom|whose|why|which|do you|can you|could you|will you|would you|is it|are you|is there|are there)\b|"
    r"ఎంత|ఏమిటి|ఏంటి|ఎక్కడ|ఎప్పుడు|ఎలా|ఎందుకు|ఎవరు|ఏమి|ఏది|ఏ రోజు|ఎన్ని|"
    r"क्या|कितना|कितने|कितनी|कब|कहाँ|कहां|कैसे|कौन|क्यों|कौनसा|"
    r"ಎಷ್ಟು|ಎಲ್ಲಿ|ಯಾವಾಗ|ಹೇಗೆ|ಏನು|ಯಾರು|ಯಾಕೆ|"
    r"எவ்வளவு|எப்போது|எங்கே|எப்படி|என்ன|ஏன்|யார்|"
    r"എത്ര|എപ്പോൾ|എവിടെ|എങ്ങനെ|എന്ത്|ആര്|എന്തിന്|"
    r"किती|केव्हा|कुठे|कसे|काय|कोण|का\b",
    re.IGNORECASE)
_ASKING_END = re.compile(r"(?:ఉందా|ఉన్నాయా|ఉన్నారా|ఉంటుందా|ఉంటాయా|చెప్తారా|చెప్పగలరా|చెబుతారా|కావాలా|వస్తారా|వస్తుందా|అవుతుందా|అవుతాయా|ఇస్తారా|చేస్తారా|ఎంతా|అవునా)\s*[.!]?\s*$")   # Telugu question words that end an utterance (a bare closing vowel is NOT one: అనుకుంటా, వస్తా are statements)


def is_question(text: str) -> bool:
    """Is what the caller just said a question (a question mark, a question word in any call language, or a Telugu question ending)? A wrong 'yes' only keeps the call open one more turn, so it errs that way."""
    t = (text or "").strip()
    if not t or nothing_more(t):
        return False
    return _QUESTION_WORDS.search(t) is not None or _ASKING_END.search(t) is not None


_BYE_SENTENCE_END = re.compile(r"(?:\bbye(?:\s+bye)?|\bgoodbye|\bhave an? (?:good|nice|great|lovely|wonderful) (?:day|evening|night|one)(?:,? [a-z'’]{1,12})?|\btake care|బై|బాయ్|అలవిదా|अलविदा|बाय|ಬೈ|பை|ബൈ)[\s!.\u0964,)\"']*$", re.IGNORECASE)
_OPEN_STOP = re.compile(r"[.!?\u0964]+$")
_TERMINATOR = re.compile(r"[.!?\u0964]+\s+|\n+")


def _is_goodbye_sentence(sentence: str) -> bool:
    """A sentence that is the goodbye: it ends on a goodbye word, carries the end mark, or is nothing but thanks and polite words (a bare 'okay' is not a goodbye). A sentence that only MENTIONS 'have a good day in mind?' is not."""
    text = sentence.strip()
    if not text:
        return False
    return "[END]" in text or _BYE_SENTENCE_END.search(text) is not None or (len(text.split()) <= 6 and _THANKS.search(text) is not None and _polite_only(text))


def thanks_only(sentence: str) -> bool:
    """A short thank-you with no goodbye word and no end mark: "సరే అండి, thank you." Said in the middle of a call as well as at its end, so by itself it never ends one."""
    text = sentence.strip()
    return "[END]" not in text and _BYE_SENTENCE_END.search(text) is None and len(text.split()) <= 6 and _THANKS.search(text) is not None and _polite_only(text)


def ends_on_thanks(reply: str) -> bool:
    """The last sentence of a reply is only a thank-you: how our own closing line reads (21 Dec 2026)."""
    sentences = [s for s in _TERMINATOR.split((reply or "").strip()) if s.strip()]
    return bool(sentences) and thanks_only(sentences[-1])


def clearly_closed(text: str, *, asked_more: bool) -> bool:
    """The caller closed the call beyond doubt: nothing else / that's all / bye, or a polite word right after "anything else?". A bare "thank you" in the middle of a call is NOT that (is_closing_signal lets the model close there with the
    end mark, but its own thank-you alone must not hang up)."""
    return is_closing_signal(text, asked_more=asked_more) and (asked_more or not _polite_only(text))


class GoodbyeStripper:
    """The model's reply passed through with its goodbye taken out, for a caller turn that does not close (see is_closing_signal): the goodbye sentence ('సరే, thank you, bye!'), the end mark and everything after them. A sentence is
    held back only while it is short (a goodbye is) and its end is not yet seen; a long sentence flows at once, so the answer is not delayed. An invitation that has a goodbye glued to it keeps its invitation. After the stream
    `stripped` says whether a goodbye was taken out. A sentence that is only a thank-you ("సరే అండి, thank you.") is a goodbye only at the END of an answer or before the end mark: when more follows ("... మీకు ఏ సైజు కావాలి?") or when it is the
    whole reply it is spoken as it is (21 Dec 2026: it is also how one thanks a caller for a name)."""

    HOLD_CHARS = 60

    def __init__(self) -> None:
        self.stripped = False

    def _keep_of(self, sentence: str) -> str:
        found = _STEM.search(sentence)
        bye = _BYE_START.search(sentence)
        if found is not None and bye is not None and bye.start() > found.start() and _is_invitation(sentence[found.start():bye.start()]):
            return _tidy(sentence[: bye.start()]) + " "   # the invitation stays, the goodbye behind it goes
        glued = _GLUED_BYE.search(sentence)
        if glued is not None and has_substance(sentence[: glued.start()]):
            return _tidy(sentence[: glued.start()]) + " "   # ("Sunday at four is noted, bye!": the news stays)
        return ""

    async def run(self, pieces: AsyncIterator[str]) -> AsyncIterator[str]:
        buf, passing = "", False   # `passing`: the sentence in progress is long, so it is content and flows through
        thanks, spoke = "", False  # a thank-you held until it is known whether anything follows it; whether anything was passed on
        async for piece in pieces:
            if self.stripped:
                continue   # the rest is read to the end (the model's usage is counted) and never spoken
            buf += piece
            while not self.stripped:
                end = _TERMINATOR.search(buf)
                if end is None:
                    if len(buf) > self.HOLD_CHARS and not passing:
                        passing = True
                    if passing and buf:
                        stop = _OPEN_STOP.search(buf)   # a full stop whose blank comes with the next piece: held until then, else the goodbye behind it looks like a part of this long sentence
                        ready, buf = (buf[: stop.start()], stop[0]) if stop else (buf, "")
                        if ready:
                            yield thanks + ready
                            thanks, spoke = "", True
                    break
                sentence, buf = buf[: end.end()], buf[end.end():]
                if passing:
                    passing = False
                    yield sentence
                elif thanks_only(sentence):
                    thanks += sentence
                elif _is_goodbye_sentence(sentence):
                    self.stripped, thanks = True, ""
                    keep = self._keep_of(sentence)
                    if keep.strip():
                        yield keep
                else:
                    yield thanks + sentence
                    thanks, spoke = "", True
        if self.stripped:
            return
        if buf and not passing and thanks_only(buf):
            thanks, buf = thanks + buf, ""
        if buf and not passing and _is_goodbye_sentence(buf):
            self.stripped = True
            keep = self._keep_of(buf)
            if keep.strip():
                yield keep
        elif buf:
            yield thanks + buf
        elif thanks and spoke:
            self.stripped = True   # the answer was given; the thank-you behind it is the goodbye
        elif thanks:
            yield thanks


# ---- an ALLOW-LIST for the goodbye (3 Dec 2026, the fourth Bhavani call): the model's goodbye / end mark is kept ONLY after a caller turn that closes ------------------------------------------------------
# A question ('కాస్ట్ చెప్తారా?') was covered on its own; a REQUEST ('అదే ప్రైస్ డీటెయిల్స్ కావాలి', no question mark, no question word) still closed the call. So the rule is turned round: anything that is not a closing signal
# (a question, a request, a new fact, a correction, an 'ok' with no invitation before it) gets its answer and no goodbye; the normal ~5 s quiet then gives the one short goodbye.
def polite_only(text: str) -> bool:
    """Nothing but polite words ("okay", "సరే అండీ", "ठीक है", "ಸರಿ"): the public name of _polite_only."""
    return _polite_only(text)


def _sentences(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"(?<=[.?!।])\s+", (text or "").strip()) if p.strip()]


# our own question written without its mark. Strict, unlike is_question (which is for the caller's words and errs towards "yes"): "the owner will tell you when it is ready" and "a saree which is maroon" ask nothing
_ASKS_THEM = re.compile(
    r"^(?:(?:okay|ok|so|and|sure)[, ]+)?(?:shall|would you|do you|can you|could you|will you|are you|may i|which|what (?:day|time|date|is|are|would)|when (?:will|would|can|do|are|is)|where (?:do|are|will|is)|how (?:many|much|would|do))\b|"
    r"\btell me (?:which|what|when|where|how|who)\b|"
    r"(?:ఉందా|ఉన్నాయా|ఉంటుందా|చెప్తారా|చెప్పగలరా|చెబుతారా|కావాలా|వస్తారా|ఇస్తారా|చేస్తారా|చూస్తారా|తీసుకుంటారా|అవునా|కదా|ఓకేనా|కోనా|చేయనా|చెప్పనా|పెట్టనా|పంపనా)\s*[.!]?\s*$|"
    r"^क्या\s|(?:है क्या|हैं क्या|लूँ क्या|चाहेंगे क्या)\s*[.!।]?\s*$|"
    r"(?:ಕೊಳ್ಳಲಾ|ಹೇಳಲಾ|ಮಾಡಲಾ|ತೀರಾ|ತ್ತೀರಾ|ಬೇಕಾ|ಇದೆಯಾ|ಅಲ್ವಾ|ಓಕೆನಾ)\s*[.!]?\s*$",
    re.IGNORECASE)


def _own_small_lines() -> frozenset[str]:
    """The sentences of our check-ins and apologies: they end on a question mark and ask nothing that needs asking again."""
    from app.telephony import apology, persona, tone

    lines = [*persona.CALL_CHECK_IN.values(), *tone.CHECK_IN_TE.values(), *(line for two in apology.LINES.values() for line in two)]
    return frozenset(_words(s) for line in lines for s in _sentences(line))


def _asks(sentence: str) -> bool:
    return (sentence.rstrip(" \"')”").endswith("?") or _ASKS_THEM.search(sentence) is not None) and not has_invitation(sentence) and _words(sentence) not in _own_small_lines()


def asks_something(text: str) -> bool:
    """One of the sentences of our reply asks the caller something real (not "anything else?", not "are you there?")."""
    return any(_asks(s) for s in _sentences(text))


def last_question(text: str) -> str | None:
    """The question a line of ours ended on ("... आप किस दिन आना चाहेंगे?"), looking past a check-in or an apology said after it; None when it ended on anything else."""
    small = _own_small_lines()
    parts = _sentences(text)
    while parts and _words(parts[-1]) in small:
        parts.pop()
    return parts[-1] if parts and _asks(parts[-1]) else None


def times_asked(question: str, ours: list[str]) -> int:
    """How many of our lines so far ended on this very question."""
    return sum(1 for line in ours if (q := last_question(line)) is not None and _words(q) == _words(question))


# a goodbye glued to the news before it: ", thank you", "- bye", or the end mark straight after the words
_GLUED_BYE = re.compile(r"(?:\s*[,;–—-]\s*(?:(?:okay|ok|సరే|ఓకే|ठीक है|ओके|ಸರಿ|ಓಕೆ)[, ]+)?(?=" + _BYE_START.pattern + r")|\s*\[END\])", re.IGNORECASE)
_THANKS_FOR = re.compile(r"\bfor (?:calling|contacting|visiting|your (?:call|time))(?: [\w'’]+){0,4}(?=\s*[.!]?\s*$)|(?:కాల్|call)\s*చేసినందుకు|(?:कॉल|call)\s*करने के लिए|(?:ಕಾಲ್|call)\s*ಮಾಡಿದ್ದಕ್ಕೆ", re.IGNORECASE)
_EMPTY = frozenset({"sure", "great", "perfect", "you're welcome", "you are welcome", "welcome", "no problem", "మంచిది", "తప్పకుండా", "बढ़िया", "बहुत अच्छा", "ज़रूर", "ಒಳ್ಳೆಯದು", "ಖಂಡಿತ"})


def _bye_words(sentence: str) -> bool:
    """A sentence of a reply that is only thanks or a goodbye ("Thank you for calling.", "Have a good day!")."""
    bare = _THANKS_FOR.sub(" ", sentence)
    return (_THANKS.search(sentence) is not None and _polite_only(bare)) or (_is_goodbye_sentence(sentence) and _GLUED_BYE.search(sentence) is None)


def without_goodbye(reply: str) -> str:
    """Our reply without its thanks, its goodbye and its "anything else?": what it really says."""
    kept: list[str] = []
    for sentence in _sentences(reply):
        if has_invitation(sentence):
            sentence = news_before_invitation(sentence)
        if not sentence or _bye_words(sentence):
            continue
        glued = _GLUED_BYE.search(sentence)
        if glued is not None and (_polite_only(sentence[glued.end():]) or _is_goodbye_sentence(sentence[glued.end():])):
            sentence = _tidy(sentence[: glued.start()])
            if not has_substance(sentence):
                continue   # ("Okay, thank you.")
        kept.append(sentence)
    return " ".join(kept)


# our question needs a word of its own ("which day?"): a yes does not answer it. "Shall I send the photos?" is answered by one
_OPEN_QUESTION = re.compile(r"^(?:(?:okay|ok|so|and|sure)[, ]+)?(?:which|what|when|where|who|how|(?:at|on|in|for|from) (?:which|what))\b|"
                            r"(?<!\S)(?:ఏ|ఏది|ఏం|ఏంటి|ఏమిటి|ఎప్పుడు|ఎన్ని|ఎంత|ఎలా|ఎక్కడ|ఎవరు|ఎవరికి|किस|कौन|कौनसा|कौनसी|कब|कितने|कितना|कितनी|कहाँ|कहां|कैसे|ಯಾವ|ಯಾವಾಗ|ಎಷ್ಟು|ಎಲ್ಲಿ|ಹೇಗೆ|ಏನು|ಯಾರು)(?![^\s?.!,।])", re.IGNORECASE)


def wants_more_than_yes(question: str) -> bool:
    return _OPEN_QUESTION.search(question) is not None


_FINISHED = re.compile(r"[.!?\u0964]+[\"')”]*(?:\s+|$)|\n+")
_AFTER_COMMA = re.compile(r"\s*[,;–—-]\s*([^,;–—-]*)$")
_GLUED_WORDS = ("thank you", "thanks", "bye", "goodbye", "have a", "take care", "థాంక్స్", "థ్యాంక్స్", "థాంక్యూ", "ధన్యవాదాలు", "బై", "బాయ్", "धन्यवाद", "शुक्रिया", "बाय", "ಧನ್ಯವಾದ", "ಥ್ಯಾಂಕ್ಸ್", "ಬೈ")


def _goodbye_may_start(text: str) -> int:
    """Where a goodbye glued to this unfinished sentence starts, or may start (", tha"); its length when none does."""
    glued = _GLUED_BYE.search(text)
    if glued is not None:
        return glued.start()
    tail = _AFTER_COMMA.search(text)
    return tail.start() if tail is not None and any(word.startswith(tail[1].casefold()) for word in _GLUED_WORDS) else len(text)


class WithoutGoodbye:
    """`without_goodbye` for a reply that is still arriving (it comes from GoodbyeStripper, a sentence at a time or, when long, as it is written): each sentence is passed on at once, a goodbye or an "anything else?" is not. Of a long
    sentence only a goodbye glued to its end can still be kept back. `said`: what was passed on. `closing`: something was kept back. `invited`: "anything else?" was in a long sentence that was already being spoken."""

    def __init__(self) -> None:
        self.said, self.closing, self.invited = "", False, False
        self._buf = ""
        self._long = ""   # the long sentence being passed on, as far as it is spoken

    def _pass(self, text: str) -> list[str]:
        if text and self.said and not self.said[-1].isspace() and not text[0].isspace() and not self._long:
            text = " " + text
        self.said += text
        return [text] if text else []

    def _end(self, sentence: str) -> list[str]:
        after = " " if sentence[-1:].isspace() else ""
        if self._long:
            glued = _GLUED_BYE.match(sentence)
            if glued is not None and (_polite_only(sentence[glued.end():]) or _is_goodbye_sentence(sentence[glued.end():])):
                self.closing, sentence = True, "." + after
            self.invited = self.invited or has_invitation(self._long + sentence)
            out = self._pass(sentence)
            self._long = ""
            return out
        if not sentence.strip():
            return []
        kept = without_goodbye(sentence)
        self.closing = self.closing or kept != " ".join(sentence.split())
        return self._pass(kept + after) if kept else []

    def feed(self, piece: str) -> list[str]:
        self._buf += piece
        out: list[str] = []
        while (end := _FINISHED.search(self._buf)) is not None:
            sentence, self._buf = self._buf[: end.end()], self._buf[end.end():]
            out += self._end(sentence)
        if self._long or len(self._buf) > GoodbyeStripper.HOLD_CHARS:
            cut = _goodbye_may_start(self._buf)
            if cut:
                text, self._buf = self._buf[:cut], self._buf[cut:]
                out += self._pass(text)
                self._long += text
        return out

    def rest(self) -> list[str]:
        sentence, self._buf = self._buf, ""
        return self._end(sentence) if sentence or self._long else []


def has_substance(text: str) -> bool:
    """Does it say anything beyond polite words ("okay", "సరే అండి", "you're welcome")?"""
    return any(_words(s) not in _EMPTY and not _polite_only(s) for s in _sentences(text) if _words(s))


def language_of(texts: list[str], language: str) -> str:
    """The language of the first of these lines that shows one: any Indian script counts before the English words in it; English only from three words on (a price or a name says nothing). None shows one: the call's."""
    from app.telephony.language_rule import content_words, main_language

    for text in texts:
        words = content_words(text)
        found = main_language(words)
        if found == "en" and len(words) < 3:
            continue
        if found is not None:
            return language if language == "mr" and found == "hi" else found   # (Marathi is written in the same letters as Hindi)
    return language


def _polite_only(text: str) -> bool:
    """Nothing but polite words: 'okay', 'సరే అండీ', 'ఓకే మేడం', 'thank you'."""
    rest = _words(text)
    if not rest or len(rest) > 40:
        return False
    while rest:
        hit = next((p for p in _POLITE_SET if rest == p or rest.startswith(p + " ")), None)
        if hit is None:
            return False
        rest = rest[len(hit):].strip()
    return True


# "okay" at the start of a sentence, in the languages of the phone
_FIRST_OKAY = re.compile(r"(?:^|(?<=[.?!।]\s))\s*(?:okay|ok|alright|all right|సరేనండీ|సరేనండి|సరే|ఓకే|ठीक है|ओके|अच्छा|ಸರಿ|ಓಕೆ|ಆಯ್ತು)(?![\w\u0900-\u0963\u0966-\u0d7f])(?:\s*(?:అండీ|అండి|जी|ರೀ))?[\s,.!।]*", re.IGNORECASE)


def says_okay(text: str) -> bool:
    return _FIRST_OKAY.search(text or "") is not None


def without_first_okay(line: str) -> str:
    """"సరే, ఇంకేమైనా ఉంటే చెప్పండి." -> "ఇంకేమైనా ఉంటే చెప్పండి."; a line that is nothing else stays."""
    found = _FIRST_OKAY.match(line)
    return (line[found.end():] or line) if found is not None else line


# what people say as they put the phone down (review of 28 Dec 2026). Only after "anything else?" or our goodbye, and only as the whole of what they say: at the start of a call "నమస్తే" is a greeting, and "నమస్తే, saree ఉందా?" is a question
_FAREWELLS = (
    "నమస్తే", "నమస్కారం", "మంచిది", "మంచిదండి", "మంచిదండీ", "చాలా థాంక్స్", "చాలా థ్యాంక్స్", "చాలా ధన్యవాదాలు", "వస్తాను", "వస్తానండి", "పెట్టేస్తున్నాను", "పెట్టేస్తున్నా", "గుడ్ నైట్",
    "नमस्ते", "नमस्कार", "शुक्रिया", "बहुत शुक्रिया", "बहुत बहुत शुक्रिया", "बहुत धन्यवाद", "बहुत बहुत धन्यवाद", "चलिए ठीक है", "चलो ठीक है", "ठीक है फिर", "राम राम", "शुभ रात्रि", "गुड नाइट", "मिलते हैं", "फिर मिलते हैं",
    "ಧನ್ಯವಾದಗಳು", "ತುಂಬಾ ಧನ್ಯವಾದಗಳು", "ಥ್ಯಾಂಕ್ ಯು", "ತುಂಬಾ ಥ್ಯಾಂಕ್ಸ್", "ನಮಸ್ಕಾರ", "ನಮಸ್ತೆ", "ಒಳ್ಳೆಯದು", "ಹಾಂ ಸರಿ", "ಬರ್ತೀನಿ", "ಶುಭ ರಾತ್ರಿ", "ಗುಡ್ ನೈಟ್",
    "good night", "you too", "same to you", "take care", "have a nice day", "have a good day", "yes thank you", "yes thanks", "thanks a lot", "thank you very much", "great thanks", "great thank you", "no problem", "welcome", "you are welcome", "you're welcome",
)
_FAREWELL_SET = sorted({_words(p) for p in (*_FAREWELLS, *_POLITE, *_NOTHING)}, key=len, reverse=True)


def _farewell_only(text: str) -> bool:
    """Nothing but farewells, thanks and polite words."""
    rest = _words(text)
    if not rest or len(rest) > 60:
        return False
    while rest:
        hit = next((p for p in _FAREWELL_SET if rest == p or rest.startswith(p + " ")), None)
        if hit is None:
            return False
        rest = rest[len(hit):].strip()
    return True


_REQUEST = frozenset(("చెప్పండి చెప్పు కావాలి పంపండి పంపించండి చూపించండి ఇవ్వండి బుక్ चाहिए बताइए बताओ बताइये भेजिए भेजो दिखाइए दीजिए ಹೇಳಿ ಹೇಳು ಬೇಕು ಬೇಕಿತ್ತು ಕಳಿಸಿ ತೋರಿಸಿ ಕೊಡಿ").split())
_REQUEST_EN = re.compile(r"\b(?:i (?:want|need)|i would like|i'd like|tell me|show me|one more (?:thing|question)|do you|can i|could i|may i)\b", re.IGNORECASE)


def is_request(text: str) -> bool:
    """A question, or a plain "I want / tell me / send me": what a person says to us and a television beside them seldom does."""
    from app.conversation.turntaking import is_command

    if is_question(text) or _REQUEST_EN.search(text or "") is not None:
        return True
    return is_command(text or "", "en") or any(word in _REQUEST for word in _words(text).split())


SHORT_ANSWER = 4   # words: an answer to a question of ours ("Monday", "లక్ష్మి", "मेरी माँ के लिए") is seldom longer; a sentence of the news mostly is


def says_something_new(text: str, before: list[str]) -> bool:
    """The caller's words after our "anything else?" are an answer (29 Dec 2026): a question or a wish; or, not said before, a short answer or a sentence of any length with a day, a date or a clock time in it. Not a "no", thanks or a
    goodbye, and not a long sentence without any of these (a television). `before`: what they said earlier in the call."""
    from datetime import date

    from app.telephony import clock_words, hours_guard

    said = _words(text)
    if not said or is_closing_signal(text, asked_more=True):
        return False
    if is_request(text):
        return True
    if any(said == _words(one) for one in before):
        return False
    return len(said.split()) <= SHORT_ANSWER or bool(hours_guard._dates_in(text, date(2026, 1, 1))) or clock_words.without_times(text) != text   # (only whether one is named)


def is_closing_signal(text: str, *, asked_more: bool) -> bool:
    """The caller's last turn CLOSES the call: a no / nothing else / that's all / 'ఏం లేదు' / 'అంతే' / bye / thanks-and-bye in any call language, or (only right after the one 'anything else?' invitation, or over our goodbye) a bare 'okay',
    a 'thank you' or a farewell ('నమస్తే', 'good night'). Everything else is not a closing signal."""
    from app.conversation.turntaking import is_goodbye

    if not (text or "").strip():
        return False
    return nothing_more(text) or is_goodbye(text) or (asked_more and (_polite_only(text) or _farewell_only(text)))
