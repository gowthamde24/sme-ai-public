"""Turn-taking for Live talk (owner standard, 31 Oct 2026, job live-conversation-standard A, B, D). Pure rules: no network, no clock, no model; the session feeds it facts and acts on what it says.

  A1  `completeness(text, language)`: is this partial or final transcript a COMPLETE thought? ("complete" reply after the usual short silence; "unsure" wait a little; "incomplete" wait up to ~2.5-3 s for the rest:
      "2000 sq ft ki...", "నాకు కావాలి...", "और फिर"). A cheap rule classifier for te / en / hi / kn / ta / ml and their romanised forms. The open turn models were checked first (docs/runbooks/live-turn-models.md):
      Pipecat Smart Turn and the LiveKit detector do not cover Telugu, Kannada, Tamil or Malayalam; the community Indic Smart Turn does and is the audio-side upgrade path (an `AudioTurnModel` can overrule this).
  A2  `PauseModel`: the pause THIS speaker takes inside a turn, learned in the session; the silence that ends their turn follows it (people pause longer in Telugu / Kannada while thinking).
  B1/B2/B4  `classify_interruption`: a cough, a click, a TV, "hmm", "haan", "ok", "అవును" do not take the turn; speech of 300 ms or two real words does.
  B3  `spoken_prefix`: the assistant's stored turn is only what was actually spoken before it was cut.
  D3/D4/D5  `silence_action`, `is_goodbye`, `soft_warning_due`: the check-in, the polite end, the session cap's warning.
Everything the caller said is untrusted data: it is only compared with closed word lists."""

# ruff: noqa: E501

from __future__ import annotations

import re
import statistics
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal, Protocol

Completeness = Literal["complete", "unsure", "incomplete"]
Interruption = Literal["barge_in", "backchannel", "noise"]

# ---- A1: the classifier ------------------------------------------------------------------------------------------------------------------------

HOLD_COMPLETE_MS = 0        # a complete thought: answer as soon as the line has been quiet for the usual short time
HOLD_UNSURE_MS = 900        # might go on: a little longer
HOLD_INCOMPLETE_MS = 2800   # clearly unfinished: wait for the rest (the standard says 2.5 to 3 s)
MAX_HOLD_PARTS = 4          # a turn is at most this many pieces joined (a speaker who never finishes is answered)

# words a sentence cannot END on (connectives, postpositions, determiners, fillers), per language and romanised
_DANGLING = {
    "en": "and but or so because if when while that which who where with without for to of in on at by from about like my your the a an this these those is are was were am be been have has had do does did will would can could should shall may might not no then also plus um uh er erm hmm ah well actually basically around approximately roughly maybe".split(),
    "te": "మరియు కానీ లేదా అయితే ఎందుకంటే అని అంటే కి కు తో తోపాటు గురించి కోసం లో నుంచి నుండి పై మీద వద్ద ఇంకా పైగా అప్పుడు మరి ఏమో అదేంటంటే".split(),
    "hi": "और लेकिन या तो क्योंकि अगर जब कि के को का की में से पर साथ बारे लिए फिर यानी मतलब जैसे वो ये मेरा मेरी तक भी ही कुछ".split(),
    "kn": "ಮತ್ತು ಆದರೆ ಅಥವಾ ಹಾಗಾದರೆ ಏಕೆಂದರೆ ಎಂದು ಅಂದರೆ ಗೆ ಅನ್ನು ಜೊತೆ ಬಗ್ಗೆ ಕ್ಕೆ ನಲ್ಲಿ ಇಂದ ಮೇಲೆ ಇನ್ನೂ ಆಮೇಲೆ ಮತ್ತೆ ಅಂದ್ರೆ ಅಲ್ಲಿ".split(),
    "ta": "மற்றும் ஆனால் அல்லது என்றால் ஏனெனில் என்று க்கு உடன் பற்றி இல் இருந்து மேல் இன்னும் பிறகு அப்புறம் அதாவது".split(),
    "ml": "ഉം എന്നാൽ പക്ഷേ അല്ലെങ്കിൽ കാരണം എന്ന് ലേക്ക് കൂടെ കുറിച്ച് ഇൽ നിന്ന് പിന്നെ അതായത്".split(),
    "mr": "आणि पण किंवा कारण जर जेव्हा ला चा ची चे च्या मध्ये पासून बरोबर साठी बद्दल मग म्हणजे जसे माझा माझी तुमचा पर्यंत".split(),
    # Telugu / Hindi / Kannada typed in English letters
    "rom": "ki ku ni nu tho toh to ni lo nundi nunchi gurinchi kosam mariyu kani leda ante endukante anni inka alage appudu mari aa pai meeda daggara aur lekin ya kyunki agar jab ke ko ka ki mein se par saath liye phir matlab jaise ye woh mera meri tak bhi hi kuch mattu aadare ge alli".split(),
}
_FILLER_ONLY = {"um", "uh", "er", "erm", "hmm", "mm", "ah", "so", "well", "ఆ", "ఏ", "అంటే", "మరి", "ఉమ్", "హ్మ్", "यानी", "मतलब", "अम", "ಅಂದ್ರೆ", "ಉಂ", "அதாவது", "ஆ", "ante", "matlab", "basically"}
# a word that only POINTS at what comes next ("your", "our", "a"): said last, the speaker is not done, even when the recogniser put a full stop after it (owner's Telugu practice, 30 Nov 2026: "మీ" was
# answered as a whole turn). A question mark still ends it. Number words that are also answers (एक, ಒಂದು, ఒకటి) are not here.
_CANNOT_END = {"మీ", "మా", "మన", "నా", "నీ", "ఒక", "mee", "oka", "आपका", "आपकी", "आपके", "हमारा", "हमारी", "हमारे", "ನಿಮ್ಮ", "ನಮ್ಮ", "ನನ್ನ", "உங்கள்", "உங்க", "எங்கள்", "നിങ്ങളുടെ", "ഞങ്ങളുടെ"}
_ENDERS = ".?!।॥…"   # (an ellipsis is an unfinished sentence: handled before this)
_TRAIL_OPEN = re.compile(r"(?:\.{2,}|…|[,;:\-–—])\s*$")
_BARE_NUMBER = re.compile(r"(?:^|\s)[\d][\d,.]*\s*$")
_UNIT_TAIL = re.compile(r"(?:^|\s)(?:sq\.?\s?ft|sqft|sq\.?\s?feet|feet|ft|kg|kgs|tons?|pieces?|pcs|nos|bags?|lakhs?|crores?|thousand|hundred|వేలు|లక్షలు|వందలు|हज़ार|लाख|ಸಾವಿರ|ಲಕ್ಷ)\s*$", re.IGNORECASE)
_EDGE = ".,;:!?¿¡…\"'’‘“”()[]{}<>।॥-–—/\\|*_~`"   # what sticks to a word's edges; the vowel signs of the Indian scripts are inside words and stay
_QUESTIONISH = re.compile(r"[?？]\s*$")


def _tokens(text: str) -> list[str]:
    return [t for t in (w.strip(_EDGE) for w in text.casefold().split()) if t]


def completeness(text: str, language: str = "en") -> Completeness:
    """Is `text` (a partial or final transcript) a complete thought? Closed, cheap, conservative: when it cannot tell it says "unsure", never "complete" for something that visibly trails off."""
    stripped = (text or "").strip()
    if not stripped:
        return "incomplete"
    if _TRAIL_OPEN.search(stripped):
        return "incomplete"
    tokens = _tokens(stripped)
    if not tokens:
        return "incomplete"
    last = tokens[-1]
    if len(tokens) == 1 and last in _FILLER_ONLY:
        return "incomplete"
    if last in _CANNOT_END and not _QUESTIONISH.search(stripped):
        return "incomplete"
    dangling = set(_DANGLING.get(language, ())) | set(_DANGLING["rom"]) | set(_DANGLING["en"] if language == "en" or stripped.isascii() else ())
    if last in dangling and (last in _DANGLING["en"] or stripped[-1] not in _ENDERS):
        # "to", "and", "ki", "కి": a sentence does not end there (a closing mark from the recogniser on a dangling word is not trusted for English connectives)
        return "incomplete"
    if stripped[-1] in _ENDERS or _QUESTIONISH.search(stripped):
        return "complete"
    if _UNIT_TAIL.search(stripped) and len(tokens) <= 4:
        return "unsure"   # "2000 sq ft": a size on its own, the thing it is a size OF may still be coming
    if _BARE_NUMBER.search(stripped):
        return "unsure"   # a number said last: the digits may still be going on
    if len(tokens) == 1:
        return "complete"   # "hello", "yes", "haan"
    if last in _FILLER_ONLY:
        return "incomplete"
    return "complete"


# ---- A1b: command-like turns (owner decision, 31 Oct 2026) ------------------------------------------------------------------------------------
# "Lakshmi gaariki quote pampinchu" ... (a short pause) ... "40 sarees": a finished-looking COMMAND is the one kind of turn that is acted on, so losing what comes after the pause (a quantity, a name) costs a wrong plan. A command-like turn waits
# COMMAND_HOLD_MS for more before it is handed over; a question or a chat never does. Commands are their own latency group in the reports. Telugu, English and Kannada imperatives that DO something to people; "tell me", "explain", "write"
# are chat and are not here.
COMMAND_HOLD_MS = 900
_COMMAND_EN_START = re.compile(
    r"^(?:(?:please|pls|kindly|can you|could you|would you|will you|just|now|also|then|and|ok|okay)\s+)*"
    r"(?:send|call|phone|ring|message|text|whatsapp|remind|forward|share|book|schedule|create|add|prepare|draft|quote|invoice|follow[ -]?up|e-?mail|mail|ping|notify|cancel|confirm|update|assign|set)\b"
)
_NOT_A_COMMAND_START = re.compile(r"^(?:how|what|what's|who|whom|which|when|why|where|is|are|was|were|do|does|did|have|has|should|shall)\b")
_COMMAND_END = (
    # Telugu
    "పంపించు", "పంపించండి", "పంపండి", "పంపు", "పంపేయి", "చేయి", "చేయండి", "చెయ్యి", "చెయ్యండి", "చేసెయ్", "చేయు", "పెట్టు", "పెట్టండి",
    # Telugu typed in English letters
    "pampinchu", "pampinchandi", "pampandi", "pampu", "pampey", "pampeyi", "cheyyi", "cheyi", "cheyandi", "cheyyandi", "chesey", "cheseyyi", "pettu", "pettandi",
    # Kannada
    "ಕಳುಹಿಸಿ", "ಕಳುಹಿಸು", "ಕಳಿಸು", "ಕಳಿಸಿ", "ಮಾಡಿ", "ಮಾಡು", "ಹಾಕಿ", "ಹಾಕು",
    # Kannada typed in English letters
    "kalisu", "kalisi", "kaluhisi", "maadi", "maadu",
)


_DO_NOT = re.compile(r"(?:కండి|యకు|వద్దు|వద్దండి|ొద్దు|ొద్దండి|ಬೇಡ|ಬೇಡಿ|ಬ್ಯಾಡ|ಬ್ಯಾಡಿ)[.!।]*\s*$|(?<![\u0900-\u097f])(?:मत|न|नहीं)(?![\u0900-\u097f])")   # "call చేయకండి", "call मत करना", "call ಮಾಡ್ಬೇಡಿ"


def told_not_to(text: str) -> bool:
    """A Telugu, Hindi or Kannada "do not": the English word in it ("call") asks for nothing to be done."""
    return _DO_NOT.search(unicodedata.normalize("NFC", text)) is not None


def is_command(text: str, language: str = "en") -> bool:
    """Is this finished-looking turn an instruction to DO something (send, call, remind ...) rather than a question or chat? Verb-final languages end on the verb; English starts on it."""
    stripped = (text or "").strip()
    if not stripped or _QUESTIONISH.search(stripped):
        return False
    tokens = _tokens(stripped)
    if not tokens:
        return False
    lowered = " ".join(tokens)
    if _NOT_A_COMMAND_START.match(lowered):
        return False
    if _COMMAND_EN_START.match(lowered) and not told_not_to(stripped):
        return True
    return tokens[-1] in _COMMAND_END


def hold_ms(state: Completeness, pause: PauseModel | None = None) -> int:
    """How long to wait for a continuation AFTER the line went quiet (on top of the quiet that ended the speech)."""
    if state == "complete":
        return HOLD_COMPLETE_MS
    base = HOLD_UNSURE_MS if state == "unsure" else HOLD_INCOMPLETE_MS
    if pause is not None and state == "incomplete":
        return int(min(HOLD_INCOMPLETE_MS + 400, max(base, 1.4 * pause.typical_ms())))
    return base


# ---- A2: the speaker's own pause ---------------------------------------------------------------------------------------------------------------

@dataclass
class PauseModel:
    """The silences this speaker took INSIDE a turn (they stopped, and then went on). `silence_ms(base)` is the quiet that ends their turn: never below the language's base, longer for someone who pauses more."""

    gaps_ms: list[int] = field(default_factory=list)
    keep: int = 8
    lowest: int = 200
    highest: int = 900
    # 2 Dec 2026 (the owner's mother found the reply "lazy": after two mid-sentence pauses the quiet that ends her turn went from 350 to 900 ms and stayed there for the whole call): the learned quiet falls back toward the
    # language's base after two quick turns in a row (a turn that ended with no pause inside it), by half each time, and is back in full as soon as the speaker pauses mid-turn again.
    relief: float = 1.0
    quick_turns: int = 0

    def observe_gap(self, gap_ms: int) -> None:
        """They paused `gap_ms` and then continued the same turn."""
        if 150 <= gap_ms <= 6000:
            self.gaps_ms = [*self.gaps_ms, int(gap_ms)][-self.keep :]
            self.relief, self.quick_turns = 1.0, 0

    def note_turn(self, had_pause: bool) -> None:
        """A turn of the speaker ended; `had_pause`: they stopped and went on inside it."""
        if had_pause:
            self.quick_turns = 0
            return
        self.quick_turns += 1
        if self.quick_turns >= 2:
            self.relief = max(0.0, self.relief - 0.5)

    def typical_ms(self) -> int:
        return int(statistics.median(self.gaps_ms)) if self.gaps_ms else 600

    def silence_ms(self, base: int) -> int:
        if len(self.gaps_ms) < 2:
            return max(self.lowest, min(self.highest, base))
        wanted = min(self.highest, max(base, int(0.85 * self.typical_ms())))
        wanted = base + int((wanted - base) * self.relief) if wanted > base else wanted   # (after two quick turns: part of the way back to the base)
        return max(self.lowest, min(self.highest, wanted))


# ---- B: interruptions --------------------------------------------------------------------------------------------------------------------------

BARGE_IN_MIN_MS = 300     # speech this long counts as the caller talking
BARGE_IN_MIN_WORDS = 2
RESUME_AFTER_MS = 1800    # a false interruption: pick up where we stopped after this much quiet
BACKCHANNELS = {
    "hmm", "hm", "mm", "mmm", "mhm", "uh-huh", "uhhuh", "ok", "okay", "k", "yes", "yeah", "yep", "yup", "right", "sure", "fine", "good", "nice", "cool", "acha", "achha", "accha", "haan", "han", "haa", "ha", "hnn", "ji", "theek", "thik", "hai", "ho",
    "avunu", "avnu", "sare", "saree", "ela", "cheppandi", "cheppu", "oho", "aa", "ah", "oh", "ohh", "hmmm", "arre", "sari", "houdu", "howdu", "sariyagide", "aama", "aamam", "seri", "sollunga", "athe", "shari",
    "అవును", "సరే", "ఆ", "ఓ", "హా", "హూ", "హ్మ్", "ఓకే", "చెప్పండి", "అలాగే", "అవునా", "ఊ", "ఊఁ", "ఊహూ", "ఊహు", "అలాగా", "అలాగ", "అవునండీ", "అవునండి", "సరేనండి", "అచ్చా", "ఆహా", "हाँ", "हां", "जी", "ठीक", "है", "अच्छा", "हूँ", "हम्म", "ओके", "बोलिए", "ಹೌದು", "ಸರಿ", "ಹೂಂ", "ಓಕೆ", "ಹೇಳಿ", "ஆமா", "ஆமாம்", "சரி", "ஹ்ம்", "சொல்லுங்க", "ഉം", "അതെ", "ശരി", "ഹ്മ്", "പറയൂ",
}


# ---- B: stop words, and a language gate for barge-in (owner decision, 31 Oct 2026) -----------------------------------------------------------
# A stop word ALWAYS barges in, in any language: one word like "stop" is a real word the speaker meant, however short the sound, whatever the language pill says. The list is config (BROWSER_VOICE_STOP_WORDS).
STOP_WORDS: tuple[str, ...] = (
    "stop", "wait", "one minute", "one second", "just a minute", "hold on", "hang on", "aagu", "aagandi", "aapu", "aapandi", "oka nimisham", "ruko", "rukiye",
    "ఆగు", "ఆగండి", "ఆపు", "ఆపండి", "ఒక నిమిషం", "ನಿಲ್ಲಿಸಿ", "ನಿಲ್ಲಿಸು", "ರುಕೋ", "रुको", "रुकिए", "रुक जाओ", "ठहरो",
    # what the recogniser writes when the language pill is set and someone says the English word (measured 31 Oct 2026: "stop" -> స్టాప్, "wait" -> వెయిట్, "hold on" -> హోల్డన్ / "Holden"): the sound in the pill's own script
    "holden", "స్టాప్", "వెయిట్", "హోల్డన్", "హోల్డ్ ఆన్", "వన్ మినిట్", "వన్ సెకండ్", "జస్ట్ ఏ మినిట్", "स्टॉप", "वेट", "होल्ड ऑन", "वन मिनट", "ಸ್ಟಾಪ್", "ವೇಟ್", "ಹೋಲ್ಡ್ ಆನ್", "ಒನ್ ಮಿನಿಟ್",
    "ஸ்டாப்", "வெயிட்", "ஹோல்ட் ஆன்", "സ്റ്റോപ്പ്", "വെയിറ്റ്",
)
# Words of English that an Indian-language sentence written in Latin letters does not have. A Telugu or Hindi sentence in Latin ("Ramesh ki", "2000 square feet ki", "Lakshmi gaariki coat pampinchu") has too few of them.
# Measured on the owner's recordings (31 Oct 2026): Sarvam labels such Tenglish "en-IN" with 0.94 to 0.99 confidence, so the recogniser's own language code cannot tell Tenglish from English; a pinned session returns no code at all.
_ENGLISH_COMMON = frozenset(
    "the a an and or but if then so of in on at by for with without from to into out up down over about like as is are was were be been am do does did have has had will would can could should shall may might must i you he she it we they me him her us them my your his its our their this that these "
    "those what who whom whose which when where why how not no yes there here all any some more most other such only own same than too very just also now today tomorrow yesterday first last next new old good great find look let lets get give take make see say tell ask want need help please "
    "thanks thank hello hi dates date time day week month year people thing things".split()
)
_ROMAN_INDIAN = frozenset(
    "ki ku ni nu tho toh lo nundi nunchi gurinchi kosam mariyu kani leda ante inka alage appudu mari aa pai meeda daggara aur lekin ya kyunki agar jab ke ko ka mein se par hai hain nahi nahin kya aap mera meri mere gaariki gariki garu garuki "
    "pampinchu pampu pampandi cheyyi cheyi cheyandi cheyyandi chesey enta entha enti emi evaru ekkada eppudu ippudu repu ninna nenu meeru naaku miku meeku andi anta kavali undi unnaru chala bagunnara cheppu cheppandi ela kotha eeroju roju edaina maatlu".split()
)
_ENGLISH_SHARE = 0.6


def stop_word_heard(text: str | None, words: Sequence[str] = STOP_WORDS) -> bool:
    """Did the speaker say one of the stop words? Latin words match whole words or phrases; the Indian scripts match inside a word (those languages put endings on it)."""
    t = " " + " ".join(_tokens(text or "")) + " "
    if not t.strip():
        return False
    for word in words:
        w = word.casefold().strip()
        if not w:
            continue
        if w.isascii():
            if f" {w} " in t:
                return True
        elif w in t:
            return True
    return False


def looks_english(text: str | None) -> bool:
    """Is this clearly English? Two or more words, most of them common English words, none of them a marker of Telugu/Hindi/Kannada written in Latin letters, no Indian script. A sentence that mixes ("2000 square feet ki") is NOT English."""
    tokens = [t for t in _tokens(text or "") if t]
    if len(tokens) < 2:
        return False
    if any(ord(ch) >= 0x0900 for t in tokens for ch in t) or any(t in _ROMAN_INDIAN for t in tokens):
        return False
    letters = [t for t in tokens if t.isalpha()]
    return bool(letters) and sum(1 for t in letters if t.strip("'’").rstrip("s") in _ENGLISH_COMMON or t in _ENGLISH_COMMON or t.replace("’", "'") in _ENGLISH_COMMON) / len(tokens) >= _ENGLISH_SHARE


_INDIAN_SCRIPTS = {"te": (0x0C00, 0x0C7F), "hi": (0x0900, 0x097F), "kn": (0x0C80, 0x0CFF), "ta": (0x0B80, 0x0BFF), "ml": (0x0D00, 0x0D7F)}   # (Marathi: Devanagari, the "hi" block)


_SAID_EVERYWHERE = frozenset("thank thanks you so much very bye good morning evening afternoon night day okay ok hello hi sorry please yes no one minute second".split())   # English that a Telugu, Hindi or Kannada speaker says too


def foreign_to_pin(text: str | None, pin: str | None) -> bool:
    """With the language pill set to `pin`: is what was heard clearly in ANOTHER language (so, while the assistant speaks, probably the TV or someone else)? Pin "en": speech in an Indian script. Pin an Indian language: clear English in Latin
    letters, or a different Indian script. Tenglish in Latin never counts. Pin None (auto) or unknown: never."""
    if not pin or not text or pin not in ("en", "mr", *_INDIAN_SCRIPTS):
        return False
    pin = "hi" if pin == "mr" else pin   # Marathi is written in Devanagari, like Hindi (job M1): heard Hindi is not "another script" for a Marathi pill
    scripts = {lang for lang, (lo, hi) in _INDIAN_SCRIPTS.items() if any(lo <= ord(ch) <= hi for ch in text)}
    if pin == "en":
        return bool(scripts)
    if scripts:
        return pin not in scripts and len(scripts) == 1
    return looks_english(text) and not all(t in _SAID_EVERYWHERE for t in _tokens(text))


_FILLER_SOUND = re.compile(r"(?:m+h?m*|h+m+|hu+m+|um+|umm+h*|u+h+|e+r+m*|huh+|mm-?hm+|uh-?huh)")


def _is_filler_sound(word: str) -> bool:
    """How a recogniser writes a hum: "Hmm", "Hmmmm", "Mm-hmm", "Um", "Uhh", "Hum", "Erm" (owner's Talk test, 15 Nov: a short "hmm" stopped the reply instead of letting it go on). Only sounds, never a word of any language."""
    return bool(_FILLER_SOUND.fullmatch(word.replace("\u2011", "-")))


def classify_interruption(speech_ms: int, text: str | None = None, *, foreign: bool = False, stop_words: Sequence[str] = STOP_WORDS, min_ms: int = BARGE_IN_MIN_MS) -> Interruption:
    """What was that sound while we spoke? `text` is what the recogniser made of it (None = nothing yet / nothing). `foreign`: the language gate says it is another language than the pill's.
    barge_in: stop and listen. backchannel: "hmm", "ok", "haan": they are following, do not stop (or pick up again). noise: a cough, a click, a TV: same."""
    if stop_word_heard(text, stop_words):
        return "barge_in"   # (always, whatever the language, however short)
    if foreign:
        return "noise"
    words = _tokens(text or "")
    if words:
        real = [w for w in words if w not in BACKCHANNELS and not _is_filler_sound(w)]
        if not real:
            return "backchannel"
        return "barge_in" if (len(real) >= BARGE_IN_MIN_WORDS or speech_ms >= min_ms) else "backchannel"
    return "barge_in" if speech_ms >= 800 else "noise"   # sound with no words: a long one is still someone talking (the recogniser may be late); a short one is a cough or a click


def should_resume(kind: Interruption, quiet_ms: int) -> bool:
    """After a pause for a possible interruption: pick the reply up again?"""
    return kind != "barge_in" and quiet_ms >= RESUME_AFTER_MS


def spoken_prefix(clauses: list[tuple[str, float]], played_s: float) -> str:
    """What of the reply was actually spoken: `clauses` are (text, seconds of audio), `played_s` how much of the audio the caller heard. A clause cut in the middle keeps the words up to the cut, at a word boundary."""
    out: list[str] = []
    left = max(0.0, played_s)
    for text, seconds in clauses:
        if seconds <= 0:
            break   # no audio of it reached the line yet: it was not spoken
        if left >= seconds - 1e-6:
            out.append(text)
            left -= seconds
            continue
        words = text.split()
        keep = int(len(words) * (left / seconds)) if left > 0 else 0
        if keep:
            out.append(" ".join(words[:keep]) + "…")
        break
    return " ".join(out).strip()


# ---- D: the session ----------------------------------------------------------------------------------------------------------------------------

CHECK_IN_AFTER_S = 8.0
END_AFTER_S = 30.0
SOFT_WARNING_BEFORE_S = 120.0

CHECK_IN: dict[str, str] = {
    "en": "Still there?",
    "te": "ఉన్నారా అండీ?",
    "hi": "आप वहाँ हैं, जी?",
    "kn": "ಇದ್ದೀರಾ?",
    "ta": "இருக்கீங்களா?",
    "ml": "അവിടെയുണ്ടോ?",
    "mr": "तुम्ही आहात ना?",
}
GOODBYE_QUIET: dict[str, str] = {
    "en": "I'll close this now. Tap Live whenever you want to talk again.",
    "te": "సరే అండీ, ఇప్పుడు ముగిస్తున్నాను. మళ్ళీ మాట్లాడాలంటే Live నొక్కండి.",
    "hi": "ठीक है जी, अब बंद कर रही हूँ। फिर बात करनी हो तो Live दबाइए।",
    "kn": "ಸರಿ, ಈಗ ಮುಗಿಸುತ್ತೇನೆ. ಮತ್ತೆ ಮಾತಾಡಲು Live ಒತ್ತಿ.",
    "ta": "சரிங்க, இப்போ முடிக்கிறேன். மறுபடி பேச Live தட்டுங்க.",
    "ml": "ശരി, ഇപ്പോൾ അവസാനിപ്പിക്കുന്നു. വീണ്ടും സംസാരിക്കാൻ Live അമർത്തുക.",
    "mr": "ठीक आहे, आता बंद करते. पुन्हा बोलायचं असेल तर Live दाबा.",
}
GOODBYE_REPLY: dict[str, str] = {
    "en": "Okay, talk soon.",
    "te": "సరే అండీ, మళ్ళీ మాట్లాడదాం.",
    "hi": "ठीक है जी, फिर बात करते हैं।",
    "kn": "ಸರಿ, ಮತ್ತೆ ಮಾತಾಡೋಣ.",
    "ta": "சரிங்க, அப்புறம் பேசலாம்.",
    "ml": "ശരി, പിന്നെ സംസാരിക്കാം.",
    "mr": "ठीक आहे, नंतर बोलूया.",
}
SOFT_WARNING: dict[str, str] = {
    "en": "We have about two minutes left in this session.",
    "te": "ఈ సెషన్ లో ఇంకా రెండు నిమిషాలే ఉన్నాయి అండీ.",
    "hi": "इस सेशन में करीब दो मिनट बचे हैं जी।",
    "kn": "ಈ ಸೆಷನ್ ನಲ್ಲಿ ಇನ್ನು ಎರಡು ನಿಮಿಷ ಮಾತ್ರ ಇದೆ.",
    "ta": "இந்த செஷன்ல இன்னும் இரண்டு நிமிஷம் தான் இருக்கு.",
    "ml": "ഈ സെഷനിൽ ഏകദേശം രണ്ടു മിനിറ്റ് ബാക്കിയുണ്ട്.",
    "mr": "या सेशनमध्ये साधारण दोन मिनिटं उरली आहेत.",
}
_GOODBYE = [
    r"\bbye\b", r"\bgoodbye\b", r"\bthat'?s all\b", r"\bthat is all\b", r"\bthank(?:s| you),? (?:that'?s|that is) (?:all|it)\b", r"\bwe'?re done\b", r"\bsee you\b", r"\bstop (?:now|listening)\b",
    r"ఇంక చాలు", r"ఇక చాలు", r"చాలు అండీ", r"బై(?=\s|$|[.,!?])", r"ధన్యవాదాలు,? (?:ఇంక|ఇక) చాలు", r"సరే ఉంటాను",
    r"बस इतना ही", r"बस इतना", r"बाय(?=\s|$|[.,!?।])", r"अलविदा", r"ठीक है,? चलता हूँ", r"धन्यवाद,? बस",
    r"ಸಾಕು", r"ಬೈ(?=\s|$|[.,!?])", r"ಮತ್ತೆ ಸಿಗೋಣ", r"போதும்", r"பை(?=\s|$|[.,!?])", r"മതി(?=\s|$|[.,!?])", r"ബൈ(?=\s|$|[.,!?])",
    r"\bbye bye\b", r"\bbaye\b", r"\binka chalu\b", r"\bcalu andi\b", r"\bsaaku\b", r"\bbas itna\b",
    # how the recognisers spell "bye" in each script (owner, 6 Nov 2026: a caller's "ok bye" did not end the call)
    # (only at the END of what they said: "బాయ్ ఫ్రెండ్ కోసం చీర" is a saree for a boyfriend, not a goodbye)
    r"(?:బాయ్|बाय|ಬಾಯ್|பாய்|ബായ്)(?:\s+(?:బాయ్|बाय|ಬಾಯ್|பாய்|ബായ്|అండీ|जी|ರೀ|ங்க))?\W*$",
]
# "I'll keep the phone now" ends a call only when it is the whole (short) reply: "నేను ఇంట్లో ఉంటాను" (I'll be at home) must never hang up
_SHORT_BYE = re.compile(r"^\W*(?:(?:సరే|ok|okay|ఓకే|thanks|thank you|థాంక్స్|థ్యాంక్స్|ठीक है|ಸರಿ|ಆಯ್ತು|ಓಕೆ|ಥ್ಯಾಂಕ್ಸ್|ಧನ್ಯವಾದಗಳು|ಧನ್ಯವಾದ|சரி|ശരി|ठीक आहे)\W*)?"
                        r"(?:ఉంటాను|ఉంటానండి|ఉంటానండీ|ఉంటా|untanu|untanandi|ఫోన్ పెడతాను|పెట్టేస్తాను|रखता हूँ|रखती हूँ|रखता हूं|रखती हूं|ಇಡ್ತೀನಿ|ಇಡ್ತೀನಿ ರೀ|ಇಡ್ತೇನೆ|ಫೋನ್ ಇಡ್ತೀನಿ|ಕಾಲ್ ಇಡ್ತೀನಿ|ಹೋಗಿ ಬರ್ತೀನಿ|ಹೋಗ್ಬರ್ತೀನಿ|வைக்கிறேன்|வெச்சிடறேன்|വെക്കട്ടെ|ठेवतो|ठेवते)\W*$",
                        re.IGNORECASE)
_GOODBYE_RE = re.compile("|".join(_GOODBYE), re.IGNORECASE)


def is_goodbye(text: str) -> bool:
    """'bye', 'thank you that's all', 'ఇంక చాలు', 'बस इतना ही', 'ಸಾಕು': the caller is done."""
    return bool(text) and len(text) <= 120 and (_GOODBYE_RE.search(text) is not None or _SHORT_BYE.search(text.strip()) is not None)


SilenceAction = Literal["wait", "check_in", "end"]


def silence_action(quiet_s: float, checked_in: bool) -> SilenceAction:
    """The line has been quiet for `quiet_s` seconds (after we finished speaking): after ~8 s one gentle check-in, after ~30 s in all end politely."""
    if quiet_s >= END_AFTER_S:
        return "end"
    if quiet_s >= CHECK_IN_AFTER_S and not checked_in:
        return "check_in"
    return "wait"


def soft_warning_due(elapsed_s: float, cap_s: float, warned: bool) -> bool:
    """Two minutes before the session cap (13 of 15 minutes), once."""
    return not warned and cap_s > SOFT_WARNING_BEFORE_S and elapsed_s >= cap_s - SOFT_WARNING_BEFORE_S


class AudioTurnModel(Protocol):
    """The audio side (Indic Smart Turn, app/conversation/audio_turn.py): the last 8 s of 16 kHz audio -> the probability that the turn is over, or None when it cannot say."""

    def probability_complete(self, pcm16_16k: bytes) -> float | None: ...


AUDIO_SURE_DONE = 0.7        # the voice sounds finished
AUDIO_SURE_NOT_DONE = 0.2    # the voice sounds like it is going on
AUDIO_VERY_SURE_DONE = 0.85


def blend(state: Completeness, audio_p: float | None) -> Completeness:
    """The text reading of the words, moved at most ONE step by what the voice sounds like (a rising or trailing-off voice, a breath): the audio never turns a finished sentence into "wait for more" on its own, nor an unfinished one into "answer now".
    No audio opinion (None) leaves the text reading as it is."""
    if audio_p is None:
        return state
    if state == "complete" and audio_p < AUDIO_SURE_NOT_DONE:
        return "unsure"
    if state == "unsure":
        if audio_p >= AUDIO_SURE_DONE:
            return "complete"
        if audio_p <= AUDIO_SURE_NOT_DONE:
            return "incomplete"
        return "unsure"
    if state == "incomplete" and audio_p >= AUDIO_VERY_SURE_DONE:
        return "unsure"
    return state
