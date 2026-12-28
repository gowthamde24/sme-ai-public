"""The second ear of a phone call: which language is the caller really speaking? (23 Dec 2026)

The call's own recogniser is locked to the call's language, so Kannada spoken on a Telugu line arrives written in Telugu letters and app/telephony/language_rule.py, which reads the letters, can never see it (a real call
of 23 Dec 2026: seven Kannada turns, all answered in Telugu). The lock stays, because "auto" once let a "hello" turn a Telugu call English (6 Nov 2026) and because Telugu is written best with it.

While the language is still open (the first `turns` caller turns, and as many again after every switch) the SAME audio also goes to a second recogniser set to detect the language. Its answer decides only the language:
  * the call's own recogniser, its words and its timing are untouched; the second one never holds a turn, except up to WAIT_S while a run is open (the turn before, or the one before an "ok", was heard in another language);
  * Sarvam's detector calls a short sentence of ANY language "English", with a low confidence, when it is made to answer in the pause after the words. So it is given a long pause of its own and told when the turn is over
    (`end`): the same sentences were then named rightly (measured 23 Dec 2026, docs/runbooks/call-language.md);
  * a turn counts for a language when the detector is sure and, after greetings, fillers, words of address and numbers, there are two words or more and one of the small words every sentence of that language has. Names, numbers
    and product words never count, whatever letters they are written in;
  * the call switches at two such turns in a row in the SAME language, one of them with three words or more. A turn with nothing in it (a name, "ok") is passed over once; a turn the detector is not sure of, or any other language,
    ends the run. One turn alone switches only when it asks for a language by name.
  * (24 Dec 2026, after a real Kannada call on a Telugu line was half "unsure" and never switched) a turn the detector names in the language of a run a SURE turn opened, at WEAK_CONFIDENCE or more, with words that
    count, does not end the run: two of them in a row count as one sure turn (they never start a run). One turn of ONE_TURN_WORDS counted words at ONE_TURN_CONFIDENCE in te, kn or hi switches alone (English never);
  * what the detector named in the caller's last two turns since the last switch is kept: the call's reply in another script switches the call only when the caller backed that language there (app/telephony/call_session.py).
  * (25 Dec 2026, measured on scripted calls: docs/runbooks/call-language.md) the detector is saaras:v4 (`decides`). It names a language only after about three seconds of sound and says so: no confidence = not decided yet, written as
    "English". So it gets quiet, faster than it would be spoken, until it has DECIDE_S, and with the caller's next words it also gets their turns so far that decided nothing (callers speak short); what it writes then only says which language is spoken. An answer without a
    confidence never counts, and such turns do not use up a listening turn; MAX_LISTEN_S bounds the cost.
The first connection that fails ends the ear for the rest of the call. Off unless TELEPHONY_LANGUAGE_LISTEN_TURNS is above 0. Nothing the caller said is logged: one line per listened turn with codes and numbers only (phone_language_turn)."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import logging
import re
from collections import deque
from collections.abc import AsyncIterator, Callable, Iterable, Mapping
from contextlib import suppress
from dataclasses import dataclass, field
from typing import Any

from app.assistant.language import ROMAN_WORDS
from app.borrowed_words import in_its_letters
from app.conversation.endpointing import rms
from app.conversation.parts import Opens, StreamingStt, SttEvent
from app.telephony import language_rule, language_signs

log = logging.getLogger("app.telephony.call")

PRODUCT_LANGUAGES = ("te", "kn", "hi", "en")   # what an assistant can be set to speak in the app (Settings > AI team); the rule's other languages are still reached by asking for them
# Measured 23 Dec 2026 on scripted clips as telephone sound: right answers in Telugu, Kannada and Hindi 0.67 to 0.98 and never one of them taken for another; right English 0.95 to 1.0, but other languages were heard as English up to 0.84 when the detector had to answer too early
MIN_CONFIDENCE = {"en": 0.9}
MIN_CONFIDENCE_OTHER = 0.6
WEAK_CONFIDENCE = 0.4      # (24 Dec 2026) an unsure turn in the language of an open run, at least this sure: two in a row count as one sure turn. English never (its own bar stays 0.9)
FREE_WORDS = 4             # (24 Dec 2026) this many words that are not greetings, fillers, numbers or loan words count without a small word (three names in a row do not)
ONE_TURN_WORDS = 3         # (24 Dec 2026, gate D) one sure turn with this many counted words in te/kn/hi switches alone ...
ONE_TURN_CONFIDENCE = 0.8  # ... at this confidence or more (synthetic phone sound: first turns kn 0.85-0.95, hi 0.95-0.98; no Telugu turn was ever named kn/hi; the 23 Dec clips 0.67-0.98: below 0.8 the two-turn rule)
BACK_CONFIDENCE = 0.4      # what the detector named in one of the caller's last two turns backs a reply's script only at this confidence or more
HOLD_CONFIDENCE = 0.4      # ... and holds the listening sounds back only at this confidence (English: two turns in a row at ENGLISH_HOLD)
ENGLISH_HOLD = 0.8
PLAIN_ENGLISH_CONFIDENCE = 0.97   # (25 Dec 2026, gate D, jen-02) English this sure ...
PLAIN_ENGLISH_WORDS = 5    # ... with this many counted words is English, whatever Telugu the locked recogniser made of it
MAX_LISTENED = 20          # (24 Dec review 2) at most this many turns are ever listened to in a call
MAX_HEARD_SWITCHES = 4     # (24 Dec review 5) switches by hearing in a call (a mixed speaker must not flip every turn); a request always works
MAX_EN_GAPS = 2            # (24 Dec review 4) a run survives at most this many short "en" readings in a row
RELISTENS = 2              # after a switch the ear listens again for `turns` more turns, at most this many times in a call (a call that switches back and forth must not keep the second recogniser for ever)
# product and shop words borrowed from English, as Kannada or Devanagari letters write them: a Telugu caller says them too, so they never count as a word of kn or hi
_LOANS = frozenset("ಸಿಲ್ಕ್ ಸಿಲ್ಕ ಕಲರ್ ಕಲರ್ಸ್ ರೇಟ್ ಪ್ರೈಸ್ ಶಾಪ್ ಡಿಸೈನ್ ಸಾರಿ ಓಕೆ ಓಕೇ ಪ್ಲೀಸ್ ಆರ್ಡರ್ ಡೆಲಿವರಿ ಫೋಟೋ ವಾಟ್ಸಾಪ್ "
                   "ಥ್ಯಾಂಕ್ ಥ್ಯಾಂಕ್ಸ್ ಥ್ಯಾಂಕ್ಯು ಥ್ಯಾಂಕ್ಯೂ ಯು ಯೂ थैंक थैंक्स थैंक्यू यू "
                   "ಬ್ಲೌಸ್ ಪೀಸ್ ಬಾರ್ಡರ್ ಮ್ಯಾಚಿಂಗ್ ಸ್ಟಾಕ್ ಆಫರ್ ಗ್ರೀನ್ ರೆಡ್ ಬ್ಲೂ ಗೋಲ್ಡ್ ಪಿಂಕ್ ಯೆಲ್ಲೋ ಬ್ಲಾಕ್ ವೈಟ್ ಮೆರೂನ್ ವಿತ್ ಗದ್ವಾಲ್ ಬನಾರಸಿ ಕಂಚಿ ಪೋಚಂಪಲ್ಲಿ ಇಳಕಲ್ ಧರ್ಮವರಂ ಉಪ್ಪಾಡ ಮಂಗಳಗಿರಿ "
                   "सिल्क कलर रेट प्राइस शॉप शाप डिज़ाइन डिजाइन सॉरी ओके प्लीज़ प्लीज ऑर्डर डिलीवरी फोटो व्हाट्सएप "
                   "ब्लाउज़ ब्लाउज पीस बॉर्डर बार्डर मैचिंग स्टॉक ऑफर ग्रीन रेड ब्लू गोल्ड पिंक येलो ब्लैक व्हाइट मैरून विथ गढ़वाल गदवाल बनारसी कांची पोचमपल्ली धर्मावरम "
                   "ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस तीस चालीस पचास साठ सत्तर अस्सी नब्बे पच्चीस पैंतीस पैंतालीस पचपन पैंसठ पचहत्तर पचासी पंचानवे अट्ठानवे निन्यानवे लाख करोड़ "
                   "ಹನ್ನೊಂದು ಹನ್ನೆರಡು ಇಪ್ಪತ್ತೈದು ಮೂವತ್ತು ನಲವತ್ತು ಅರವತ್ತು ಎಪ್ಪತ್ತು ಎಂಬತ್ತು ತೊಂಬತ್ತು ಲಕ್ಷ ಕೋಟಿ".split())
REPLY_MIN_LETTERS = 12     # a reply's first piece speaks for a script only with this many Indian letters
REPLY_SHARE = 0.85         # ... of which this share is ONE script
WAIT_S = 0.5               # the longest a reply waits for the detector, and only while a run of another language is open
OPEN_AFTER_S = 0.3         # the second connection opens this long after the first at the earliest: Sarvam refuses connections opened in a burst, and the call's own must never be the one refused (the audio in between is kept)
MAX_RECONNECTS = 2         # a detector that was refused or broke is tried again from the caller's next turn on, at most this often in a call: the connections stay for the callers' own recognisers
FINISH_S = 3.0             # a detector that has said nothing this long after the turn is given up
EAR_MODEL = "saaras:v4"    # (25 Dec 2026) whatever model the calls use: right in 34 of 37 sentences and never wrong when it gave a confidence of 0.95 and there was a sentence in it; v3-realtime was wrong up to 0.99
DECIDED = 0.95             # what saaras:v4 says when it is decided (0.99 to 1.0 for sentences; single names and "thank you" 0.89 to 1.0, so the words must still count)
DECIDE_S = 4.0             # the sound a detector of this kind gets at least, from the first word's lead-in (PREROLL_S) on: 3.3 s from the first word was enough for every sentence
LAST_QUIET_S = 0.4         # ... and at least this much quiet after the last word
JOIN_S = 6.0               # the most sound of earlier turns that decided nothing which it hears again before the caller's next words
MAX_LISTEN_S = 150.0       # the most sound it is given in one call (Rs 1.25 at Rs 0.50 a minute)
ENGLISH_ALONE = 5          # one English sentence alone moves a call only with this many counted words (Telugu callers say short English sentences); fewer need a second turn
HOME_WORDS = 3             # one turn brings the call back to the line's language only as a sentence of this many counted words; shorter ones need two in a row
DETECTOR_SILENCE_MS = 3000 # the detector is told when the turn is over (the call's own recogniser decides that), so its own pause rule only has to stay out of the way
OPENS_A_MINUTE = 90        # (25 Dec 2026) no second ear while this process opened this many recogniser connections in the last minute: 60 % of 150, the smallest limit Sarvam documents for an account (docs.sarvam.ai, rate limits); the rest is for the callers' own
OPENS_APART_S = 0.3        # ... and never within this of any other one, also another call's: a burst is refused well below that limit
GIVE_WAY_S = 1.0           # how long it waits for such a moment (its audio is kept) before it leaves the turn out
PREROLL_S = 0.6            # the audio before the recogniser's "speech started" that belongs to the first word
KEEP_S = 8.0               # the most audio of a turn's earlier pieces that is given to the detector with the last one
LEFTOVER_S = 3.0           # after the call (they hung up, or our goodbye was played in full; the reply to nobody waits for it): how long a detector that is still at work may take, for a last "do not call me". It gives up by itself FINISH_S after the turn (27 Dec 2026)
LEFTOVER_OPEN_S = 1.0      # ... of which so much with the line still open when WE ended the call; then the line is closed, so that the caller does not listen to silence
LOUD = 400                 # a sound this loud (rms), for ...
LOUD_S = 0.5               # ... this long, that the call's own recogniser did not even notice as speech, is given to the detector for a "do not call me" (27 Dec 2026) ...
UNNOTICED = 3              # ... at most this often in a call (a noisy street costs no more than that)
RATE = 16000
_GAP = b"\0" * int(0.1 * RATE) * 2

_GREETINGS = frozenset({"namaste", "namaskar", "namaskaram", "namaskara", "నమస్తే", "నమస్కారం", "నమస్కారమండి", "नमस्ते", "नमस्कार", "ನಮಸ್ತೆ", "ನಮಸ್ಕಾರ", "ಹೌದು", "ಹಾ", "ಹಾಂ", "ಸರಿ", "హాయ్", "అవును", "సరే", "अच्छा", "अलो", "alo"})
_NUMBERS = frozenset(
    "zero one two three four five six seven eight nine ten hundred thousand double triple "
    "సున్నా జీరో ఒకటి రెండు మూడు నాలుగు ఐదు ఆరు ఏడు ఎనిమిది తొమ్మిది పది వంద వెయ్యి డబుల్ ట్రిపుల్ వన్ టూ త్రీ ఫోర్ ఫైవ్ సిక్స్ సెవెన్ ఎయిట్ నైన్ "
    "शून्य ज़ीरो जीरो एक दो तीन चार पांच पाँच छह छः छे सात आठ नौ दस बीस पचास सौ हज़ार हजार डबल ट्रिपल वन टू थ्री फोर फाइव सिक्स सेवन एट नाइन "
    "ಸೊನ್ನೆ ಜೀರೋ ಒಂದು ಎರಡು ಮೂರು ನಾಲ್ಕು ಐದು ಆರು ಏಳು ಎಂಟು ಒಂಬತ್ತು ಒಂಭತ್ತು ಹತ್ತು ಇಪ್ಪತ್ತು ಐವತ್ತು ನೂರು ಸಾವಿರ ಡಬಲ್ ಟ್ರಿಪಲ್ ಒನ್ ಟೂ ತ್ರೀ ಫೋರ್ ಫೈವ್ ಸಿಕ್ಸ್ ಸೆವೆನ್ ಎಯ್ಟ್ ನೈನ್".split())
# words that only join others ("Ravi Kumar ka"): neither a sign of a sentence nor a word of it
_JOINING = frozenset("का की के को से में पर और भी व کا کی کے کو سے میں اور ಈ ಮತ್ತು".split())
# the small words (and verb endings) that a sentence of the language has and a name, a number or a product does not
_SMALL: dict[str, frozenset[str]] = {
    "en": frozenset("the is are am was do does did have has can could will would should what when where which who why how i you your my me we it this that there want need know tell".split()),
    "hi": frozenset("है हैं था थी थे हूँ हूं हो होगा होगी क्या कब कितना कितने कितनी कहाँ कहां कैसे कैसा कौन कौनसा क्यों मुझे मैं हम हमें हमको आप आपका आपके आपकी आपको मेरा मेरी मेरे यह ये वह वो इस उस चाहिए नहीं मत करना करो कीजिए कीजिये दीजिए दीजिये बताइए बताओ बताना रहा रही रहे "
                    "کیا ہے ہیں نہیں مجھے آپ یہ وہ کب کتنا کتنے کتنی چاہیے".split()),
    "kn": frozenset("ಇದೆ ಇದೆಯಾ ಇದೆಯೇ ಇದಿಯಾ ಇಲ್ಲ ಇಲ್ಲಾ ಬೇಕು ಬೇಕಾ ಬೇಕಿತ್ತು ಬೇಡ ಎಷ್ಟು ಯಾವಾಗ ಯಾವ ಯಾವುದು ಎಲ್ಲಿ ಹೇಗೆ ಹೆಂಗೆ ಏನು ಯಾಕೆ ಯಾರು ನನಗೆ ನಂಗೆ ನಮಗೆ ನಾನು ನಾವು ನೀವು ನಿಮ್ಮ ನನ್ನ ನಮ್ಮ ಇದು ಅದು ಅವರ ಅವರು ಅವರಿಗೆ ಮತ್ತು ಅಥವಾ ಮಾಡಿ ಹೇಳಿ ಕೊಡಿ ಬನ್ನಿ ಇವತ್ತು ನಾಳೆ ಎಲ್ಲಾ ಬಂದಿವೆ ಬರುತ್ತಾ".split()),
    "te": frozenset("నాకు మాకు మీరు మీకు మీ మేము నేను నా మా ఎంత ఎంతా ఎప్పుడు ఎక్కడ ఎలా ఎందుకు ఏమైనా ఏంటి ఏమిటి ఏమి ఏం ఎవరు ఉంది ఉందా ఉన్నాయి ఉన్నాయా ఉన్నారా లేదు లేదా లేవు వద్దు కాదు అది ఇది అవి ఇవి ఈరోజు రోజు రేపు నుంచి నుండి గారి గారు కోసం అయితే అంటే".split()),
}
# (24 Dec, fourth check) everyday shop words of a language: with them a two- or three-word answer ("చీర ధర", "పట్టు చీర") is the caller's own language, a name or a place is not
_EVERYDAY: dict[str, frozenset[str]] = {
    # (no shared loan words: షాప్, రేట్, మీటర్, బ్లౌజ్, బార్డర్, జరీ, కాటన్, అంగడి are said by Kannada callers too; numbers of the language count: "రెండు వేలు")
    "te": frozenset("చీర చీరలు చీరా ధర ధరలు పట్టు రంగు రంగులు కావాలి వద్దు ఎంత కొంగు పెళ్లి ఈరోజు రేపు సాయంత్రం ఉదయం చూపించు చూపించండి తక్కువ ఎర్రది ఎరుపు "
                    "ఒకటి రెండు మూడు నాలుగు ఐదు ఆరు ఏడు ఎనిమిది తొమ్మిది పది వంద వందలు వేలు వేల వెయ్యి".split()),
    "kn": frozenset("ಸೀರೆ ಸೀರೆಗಳು ಬೆಲೆ ರೇಷ್ಮೆ ಬಣ್ಣ ಬೇಕು ಬೇಡ ಎಷ್ಟು ಮದುವೆ ಇವತ್ತು ನಾಳೆ ಸಂಜೆ ಬೆಳಿಗ್ಗೆ ತೋರಿಸಿ ಕಡಿಮೆ ಕೆಂಪು ಒಂದು ಎರಡು ಮೂರು ನೂರು ಸಾವಿರ".split()),
    "hi": frozenset("साड़ी साड़ियाँ दाम कीमत रेशम रंग चाहिए नहीं कितना कितने शादी आज कल शाम सुबह दिखाइए कम लाल एक दो तीन सौ हज़ार हजार".split()),
}


def home_words(language: str, text: str) -> bool:
    """Two or more words (not greetings or fillers; the language's numbers count) and one of them an everyday word, a small word or a verb ending of the language: the caller's own speech,
    not a name, a place or loan words."""
    words = [w for w in language_rule.content_words(language_rule.without_address(text)) if w not in _GREETINGS and w not in _JOINING]
    return len(words) >= 2 and (speaks(language, words) or any(w in _EVERYDAY.get(language, frozenset()) for w in words))


_ENDINGS: dict[str, re.Pattern[str]] = {
    "kn": re.compile(r"(?:ತ್ತದೆ|ತ್ತದೆಯೇ|ತ್ತದೆಯಾ|ತ್ತೆ|ತ್ತಾ|ಬೇಕು|ಿಸಿ|ದ್ದೀನಿ|ದೀನಿ|ತೀನಿ|ತೀರಾ|ತಿದೀನಿ|ತಿದ್ದೀನಿ|್ತಾ|ತಾರೆ|ಬಹುದಾ|ಕೊಡಿ|ತೋರಿಸಿ)$"),   # (24 Dec 2026: everyday endings, "ನೋಡ್ತಾ ಇದ್ದೀನಿ")
    "te": re.compile(r"(?:ండి|ాలి|ుతుంది|స్తుంది|ుతుందా|స్తుందా|తాను|తారా|ుందా|ున్నాయి|ున్నాయా|చ్చాయా|చ్చాయి)$"),
}
# a request made through this ear must SAY "speak": "do you have hindi books" is not one. (The name alone, or with "please", is.)
_SPEAK = language_rule.SPEAK
# (24 Dec 2026, third review) "tell" asks for a language only in the "in" form with nothing else asked: "తెలుగు లో చెప్పండి", "ಕನ್ನಡದಲ್ಲಿ ಹೇಳಿ", "हिंदी में बताइए";
# "హిందీ ట్యూషన్ ఫీజు ఎంత చెప్పండి" (tell me the Hindi tuition fee) is not
_TELL = re.compile(r"చెప్ప|ಹೇಳಿ|बताइ|बताओ|\btell\b", re.IGNORECASE)
_IN = frozenset({"లో", "में", "lo", "in", "mein", "ಅಲ್ಲಿ", "ಲ್ಲಿ"})
_PRICE_WORDS = frozenset("ధర ధరలు రేటు రేట్ ఎంత ಬೆಲೆ ಎಷ್ಟು ರೇಟು दाम कीमत रेट कितना price rate cost".split())
_PLEASE = frozenset({"please", "plz", "in", "ప్లీజ్", "प्लीज", "प्लीज़", "में", "ಪ್ಲೀಸ್", "ದಯವಿಟ್ಟು"})


@dataclass(frozen=True)
class Heard:
    language: str | None      # what the detector heard, as one of our codes; None: another language
    confidence: float | None
    text: str

    @property
    def sure(self) -> bool:
        return self.language is not None and self.confidence is not None and self.confidence >= MIN_CONFIDENCE.get(self.language, MIN_CONFIDENCE_OTHER)

    @property
    def weak(self) -> bool:
        """Not sure, but named in one of our Indian languages with some confidence: may carry a run on (never English, never alone)."""
        return not self.sure and self.language not in (None, "en") and self.confidence is not None and self.confidence >= WEAK_CONFIDENCE


OTHER_CONFIDENCE = 0.5     # one weak word of another language counts when the detector named something else than the call's language at this confidence or more
SCRIPTS = ("te", "hi", "kn")   # the scripts a reply may move a call to (English: only the ear, since a Telugu reply has English words in it)


def script_of(text: str) -> str | None:
    """The ONE Indian script a piece of text is written in: REPLY_MIN_LETTERS Indian letters or more, REPLY_SHARE of them one script. Else None (too short, mixed, Latin)."""
    from app.assistant.language import _counts

    per, _ = _counts(text)
    indian = {lang: per.get(lang, 0) for lang in ("te", "hi", "kn", "ta", "ml")}
    total = sum(indian.values())
    if total < REPLY_MIN_LETTERS:
        return None
    top = max(indian, key=lambda lang: indian[lang])
    return top if top in SCRIPTS and indian[top] >= REPLY_SHARE * total else None


CALLER_MIN_LETTERS = 8     # the caller's own turn backs a script with this many of its letters ...
CALLER_SHARE = 0.25        # ... and this share of the turn's Indian letters (one Kannada-looking name in a Telugu sentence does not)


def caller_backs(text: str, language: str) -> bool:
    """The call's own recogniser wrote enough of the language's letters into the caller's turn (a Telugu-locked recogniser writes some Kannada letters when Kannada is spoken: a real call, 24 Dec 2026)."""
    from app.assistant.language import _counts

    per, _ = _counts(in_its_letters(text))   # ("photo WhatsApp ಮಾಡಿ" backs Kannada as "ಫೋಟೋ ವಾಟ್ಸಾಪ್ ಮಾಡಿ" does)
    mine = int(per.get(language, 0))  # type: ignore[call-overload]
    indian = sum(int(per.get(lang, 0)) for lang in ("te", "hi", "kn", "ta", "ml"))
    return mine >= CALLER_MIN_LETTERS and mine >= CALLER_SHARE * indian


class _Piece:
    """One listening of the call's own recogniser, as the detector gets it: nothing until the caller speaks, then the first word's audio and the rest."""

    def __init__(self) -> None:
        self.queue: asyncio.Queue[bytes | None] = asyncio.Queue()
        self.spoke = asyncio.Event()
        self.opened = asyncio.get_running_loop().time()
        self.audio = bytearray()
        self.heard: Heard | None = None   # everything up to and with this piece, as the detector heard it
        self.before: list[tuple[int, int]] = []   # how many words each of the earlier turns in it has: as the detector read it by itself, and as the call's own recogniser did (0: nothing)
        self.said_once = False            # joined: a turn in it holds a "do not call me", or a language is named
        self.aside = False                # the call's own recogniser wrote nothing of it: it is no part of the turn, says nothing about the language, and only a "do not call me" in it counts, at the end of the call
        self.refusal: Heard | None = None # joined: a "do not call me" in it that hearing this turn by itself has not confirmed or explained yet (LanguageEar.leftover)
        self.joined = False               # ... with earlier turns before it: it says which language is spoken, and its words are never the caller's words of this turn
        self.recent: deque[bytes] = deque()   # the last KEEP_S of a listening in which nobody has been noticed to speak
        self._recent_bytes = 0
        self._before: deque[bytes] = deque()
        self._before_bytes = 0

    def put(self, frame: bytes) -> None:
        if self.spoke.is_set():
            self.audio += frame
            self.queue.put_nowait(frame)
            return
        self.recent.append(frame)
        self._recent_bytes += len(frame)
        while self._recent_bytes > int(KEEP_S * RATE) * 2:
            self._recent_bytes -= len(self.recent.popleft())
        self._before.append(frame)
        self._before_bytes += len(frame)
        while self._before_bytes - len(self._before[0]) >= int(PREROLL_S * RATE) * 2:
            self._before_bytes -= len(self._before.popleft())

    def speech(self) -> None:
        if not self.spoke.is_set():
            self.spoke.set()
            first = b"".join(self._before)
            if first:
                self.audio += first
                self.queue.put_nowait(first)

    def unnoticed(self) -> bool:
        """Nobody was noticed to speak, and yet there is a sound as long and loud as words: it is given to the detector."""
        step = int(0.02 * RATE) * 2
        pcm = b"".join(self.recent)
        if self.spoke.is_set() or sum(rms(pcm[i : i + step]) >= LOUD for i in range(0, len(pcm), 2 * step)) * 0.04 < LOUD_S:   # (every second one: the call waits for this)
            return False
        self._before = deque([speech_only(pcm)])
        self.speech()
        return True

    def end(self) -> None:
        self.speech()   # (a recogniser that gave words without saying that speech had started)
        self.queue.put_nowait(None)


@dataclass(eq=False)
class _Turn:
    pieces: list[_Piece] = field(default_factory=list)
    open: set[asyncio.Future[None]] = field(default_factory=set)   # pieces still being recognised
    whole: bool = True               # all of the turn's audio fitted, and nothing of an earlier turn was joined to it
    away: bool = False               # the call was not in the line's own language when this turn ended
    own: str = ""                    # what the call's own recogniser wrote
    over_at: float | None = None     # when the caller's turn was over (the reply is decided from here on) ...
    done_at: float | None = None     # ... and when its last detector had finished
    held_ms: int = 0                 # how long its detector waited for a free moment to connect (GIVE_WAY_S)
    opened: bool = False             # a detector was connected for it
    counted: bool = False            # it uses up one of MAX_LISTENED
    n: int = 0                       # which turn of the call; 0: it is not over yet
    answered: bool = False           # its detector wrote something down

    @property
    def heard(self) -> Heard | None:
        """The last piece was given the audio of all of them: only its result speaks for the turn."""
        return self.pieces[-1].heard if self.pieces else None

    @property
    def language(self) -> str | None:
        return self.heard.language if self.heard is not None and self.heard.sure else None


@dataclass(frozen=True)
class Late:
    n: int        # which turn of the call
    own: str      # the call's own words of that turn
    heard: Heard


@dataclass(frozen=True)
class Verdict:
    switch_to: str | None = None
    why: str = ""             # heard_request | heard_turns | heard_one | heard_short | heard_home | words_one | words_turns
    text: str | None = None   # the turn as the detector wrote it, when it has all of it in the new language: what the reply answers (the call's own recogniser wrote it in the old language's letters)
    also: tuple[Heard, ...] = ()              # what the detector heard of THIS turn, piece by piece
    late: tuple[Late, ...] = ()               # what it said about EARLIER turns after their reply had begun: only "do not call me" and "please call" in it still matter


def allowed_languages(employee: Mapping[str, Any] | None) -> frozenset[str]:
    """The languages a caller may bring the call to just by speaking them. An AI employee: the languages ticked for it, none when "Switch to the customer's language" is off. None (the record could not be read): none, only asking
    by name as before. The main assistant has no such list in the app (its row only repeats its main language), so all four are its languages, as they are when the caller asks for one."""
    if employee is None:
        return frozenset()
    if employee.get("persona_in") == "my_assistant" or not isinstance(employee.get("languages"), list):
        return frozenset(PRODUCT_LANGUAGES)
    if employee.get("auto_switch_language") is False:
        return frozenset()
    return frozenset(str(lang) for lang in employee["languages"] if lang in PRODUCT_LANGUAGES)


def _words(text: str) -> list[str]:
    return [w for w in language_rule.content_words(language_rule.without_address(text).replace("ठीक है", " ")) if w not in _GREETINGS and w not in _NUMBERS and w not in _JOINING]


def speaks(language: str, words: Iterable[str]) -> bool:
    """One of the small words of the language is among these."""
    small, ending = _SMALL.get(language, frozenset()), _ENDINGS.get(language)
    return any(w in small or (ending is not None and ending.search(w) is not None) for w in words)


def says_something(language: str, text: str) -> int:
    """How many words a turn has that count for the language: 0 when it is only a greeting, a name, a number, product words or one word. (24 Dec 2026, gate D: a list of small words misses
    everyday forms, "ನೋಡ್ತಾ ಇದ್ದೀನಿ") In te, kn and hi every word counts but greetings, fillers, numbers and shared loan words: FREE_WORDS or more count as they are; fewer (names, "ರವಿ ಕುಮಾರ್ ಮತ್ತು
    ಲಕ್ಷ್ಮಿ") still need one of the language's small words or verb endings. English keeps its small words always (the detector writes other languages' short turns as English)."""
    words = [w for w in _words(text) if w not in _LOANS]
    if language != "en" and len(words) >= FREE_WORDS:
        return len(words)
    return len(words) if len(words) >= 2 and speaks(language, words) else 0


def says_a_sentence(language: str, text: str) -> bool:
    """(24 Dec review 3) A sentence of the language, not a list: one of its small words or verb endings is in it (four names, saree names or numbers are not). What one turn alone needs."""
    return speaks(language, [w for w in _words(text) if w not in _LOANS])


_OWN_MORE = {"te": frozenset("అండి అండీ గారు గారూ రాదు కాదు అంటే అన్నారు తెలుసు తెలియదు కూడా మాత్రమే ఇంకా రంగులో".split()), "kn": frozenset("ರೀ ಅಂತ ಗೊತ್ತಿಲ್ಲ".split()), "hi": frozenset("जी नहीं".split())}

# (25 Dec 2026) what the Telugu-locked recogniser does not put into an English sentence it translates: the shop's everyday words ("What would the price be" became "ప్రైస్ ఏంటి అంటే") and Telugu politeness
_NEVER_TRANSLATED = _EVERYDAY["te"] | frozenset("అండి అండీ గారు గారూ రంగులో".split())


def _telugu_only(text: str) -> bool:
    """A word is in it that only a Telugu speaker brings: dialect, or one of _NEVER_TRANSLATED."""
    words = language_rule.content_words(text)
    return language_signs.dialect(words) or any(w in _NEVER_TRANSLATED for w in words)


def own_words(language: str, text: str) -> bool:
    """A clear word of the language is in it: a small word, a verb ending, an everyday word or a word of politeness."""
    words = language_rule.content_words(text)
    return speaks(language, words) or any(w in _EVERYDAY.get(language, frozenset()) or w in _OWN_MORE.get(language, frozenset()) for w in words) or (language == "te" and language_signs.dialect(words))


def clear_words(language: str, text: str) -> int:
    return sum(own_words(language, w) for w in set(language_rule.content_words(text)))


def surely_own(language: str, text: str) -> bool:
    """More than the one everyday word a locked recogniser puts into another language's sentence ("అంగడి ఎంత గంటకి ముచ్చే" was Kannada): a dialect word, or two clear words."""
    words = language_rule.content_words(text)
    return (language == "te" and language_signs.dialect(words)) or clear_words(language, text) >= 2


def sign_of(text: str, written_in: str, home: str | None = None) -> tuple[str, int, int] | None:
    """Words of ANOTHER language in what the call's own recogniser wrote, in the call's letters (language_signs.TABLE): (language, different strong words, different weak ones). None: none, two languages, or a clear
    word of the call's own language is in it too ("ఆ చీర బేకు అండీ" is Telugu)."""
    text = language_signs.SET_PHRASES.sub(" ", text)
    signs = language_signs.found(language_rule.content_words(text), written_in)
    if written_in == "te" and any(verb := language_signs.hindi_verb(text)):
        had = signs.get("hi", (0, 0))
        signs["hi"] = (had[0] + verb[0], had[1] + verb[1])
    if len(signs) != 1:
        return None
    (language, (strong, weak)), = signs.items()
    if own_words(written_in, text) and not (language == home and strong >= 2):   # (two clear words of the line's own language: a way back is never too narrow)
        return None
    return language, strong, weak


def asked_for(text: str) -> str | None:
    """The language the caller asks to speak ("speak in Hindi", "ಕನ್ನಡದಲ್ಲಿ ಮಾತನಾಡಿ", "Hindi please"), else None."""
    low = language_rule.PREVIOUS.sub(" ", language_rule.without_address(text))
    named = [lang for lang, names in language_rule.NAMES.items() if any(n in low for n in names)]
    refused = language_rule.refused(low)
    named = [lang for lang in named if lang not in refused]
    if len(named) != 1:
        return language_rule.told_to_speak(low, named)
    if refused:
        return None if language_rule.only_an_item(low, named[0]) else named[0]   # ("I do not know Hindi, tell me in Telugu")
    every = language_rule.content_words(low)
    words = [w for w in every if w not in _PLEASE]
    names = [w for w in words if any(n in w for n in language_rule.NAMES[named[0]])]
    rest = [w for w in words if w not in names and w not in _IN]
    if not rest or _SPEAK.search(low) or re.search(r"(?:^|[\s,.;])(?:" + "|".join(map(re.escape, names)) + r")[\s,]+(?:please|plz|ప్లీజ్|प्लीज|ಪ್ಲೀಸ್)\s*[.!]*\s*$", low):
        return named[0]   # (also "I can't follow, Telugu please")
    joined = any(w.endswith(("ಲ್ಲಿ", "లో", "ಲಿ")) for w in names)   # (the "in" written onto the name: "తెలుగులో", "ಕನ್ನಡದಲ್ಲಿ")
    in_form = joined or any(w in _IN for w in every)   # ("में" is also a word of _PLEASE)
    if joined and any(_TELL.search(w) for w in rest) and all(_TELL.search(w) or w in _PRICE_WORDS for w in rest):
        return named[0]   # (24 Dec, fourth check) "తెలుగులో ధర చెప్పండి", "ಕನ್ನಡದಲ್ಲಿ ಬೆಲೆ ಹೇಳಿ": the price, told in that language ("హిందీలో పుస్తకాలు చెప్పండి" is not)
    return named[0] if in_form and all(_TELL.search(w) for w in rest) else None


def about_calls(text: str) -> str | None:
    """Sound of several turns, written down: its end that is a "do not call me", else the end that is a "please call me", else None. Looked at as a whole and from its last 12, 8, 5 and 3 words on, because words of an
    earlier turn ("later", "tomorrow", "call me") can hide what was said last. (Not from every word: these rules are slow, and every call of the process waits for them.)"""
    from app.telephony import triggers

    words = text.split()
    ends = [" ".join(words)] + [" ".join(words[-n:]) for n in (12, 8, 5, 3) if n < len(words)]
    kinds = [None] * len(ends) if triggers.not_now_but_later(ends[0]) else [triggers.refusal_kind(end) for end in ends]   # ("now" is cut off in the shorter ends: "... do not call, call tomorrow")
    return next((end for end, kind in zip(ends, kinds, strict=True) if kind is not None), None) or next((end for end in ends if triggers.wants_call(end)), None)


def stop_in_one_turn(text: str, before: list[tuple[int, int]], last: int | None = None) -> str | None:
    """A CLEAR "do not call me" ("stop") that lies within ONE of the turns in joined words, as that turn's words, else None. "I want nothing" + "tell me the phone number", or "never" + "call me", make one that nobody said, so where
    the turns end is counted off: `before` has the earlier turns' numbers of words, `last` that of the newest one when it was heard by itself too."""
    from app.telephony import triggers

    words = text.split()
    cuts = [0]
    for by_the_detector, by_the_call in before:   # (the detector's own count: the call's recogniser often writes a word more, and the first word of the next turn would complete a refusal: fourth review)
        cuts.append(cuts[-1] + (by_the_detector or by_the_call))
    if last:
        cuts[-1] = len(words) - last   # (known, not counted off)
    if not 0 <= cuts[-1] <= len(words):
        return None
    cuts = [min(cut, cuts[-1]) for cut in cuts]
    parts = (" ".join(words[a:b]) for a, b in zip(cuts, [*cuts[1:], len(words)], strict=True))
    return next((part for part in parts if part and triggers.refusal_kind(part) == "stop"), None)


def unsettled_refusal(text: str, end: str, before: list[tuple[int, int]]) -> str | None:
    """Joined words with a refusal in them, whose newest turn cannot be heard by itself: is it one that a person should look at? Where the detector has read every earlier turn by itself, only what lies within ONE turn ("I do not
    want it" + "I will call" were each heard, and are none); else nobody knows whose words it is made of, and it counts (`end`: about_calls)."""
    from app.telephony import triggers

    if triggers.refusal_kind(end) is None:
        return None
    if not before or not all(read for read, _ in before):
        return end
    words, cut = text.split(), 0
    for read, _ in (*before, (len(text), 0)):
        if triggers.refusal_kind(part := " ".join(words[cut : cut + read])) is not None:
            return part
        cut += read
    return None


def speech_only(pcm: bytes, *, end: bool = True) -> bytes:
    """The audio from the first sound to the last (`end=False`: to its end), with a tenth of a second on each side."""
    step = int(0.02 * RATE) * 2
    loud = [rms(pcm[i : i + step]) for i in range(0, len(pcm), step)]
    if not loud or max(loud) <= 0:
        return pcm
    on = [i for i, level in enumerate(loud) if level >= 0.1 * max(loud)]
    return pcm[max(0, on[0] - 5) * step : (on[-1] + 6) * step if end else None]


class LanguageEar:
    def __init__(self, detector: Callable[[], StreamingStt], allowed: Iterable[str], home: str, *, turns: int, wait_s: float = WAIT_S, open_after_s: float = OPEN_AFTER_S, decides: bool = False, opens: Opens | None = None) -> None:
        self._opens = opens       # every recogniser connection of this process: the ear gives way to the calls' own (None: a test)
        self.decides = decides    # the detector gives a confidence only when it has decided (saaras:v4): see the module note, 25 Dec 2026
        self._undecided: list[tuple[bytes, tuple[int, int]]] = []   # (the sound, how many words it had: _Piece.before) the caller's turns since the last one that decided something: heard again with the next words
        self._detector, self._allowed, self._turns = detector, frozenset(allowed) | {home}, turns   # the line's own language can always be come back to
        self._wait_s, self._open_after_s = wait_s, open_after_s
        self._left = turns
        self.turns_over = 0
        self.needed: Callable[[], bool] = lambda: False   # a "do not call me" is open (just asked about, or not acted on yet): the caller's next words are listened to, and waited for, in any language
        self.gone: Callable[[], bool] = lambda: False     # the call is over
        self._failed = False      # refused or broken in this turn: not tried again before the next one
        self._again = False       # the next connection is a new try after a failure
        self._now = _Turn()
        self._unread: list[tuple[_Turn, Heard]] = []   # everything the detector said that no reply has looked at yet: kept across a switch, and to the end of the call
        self._late: _Turn | None = None   # the turn before this one, whose detector had not finished
        self._run: list[int] = []         # turns in a row in `_run_in`: how many words each
        self._run_in: str | None = None
        self._run_strong = False          # one turn of the run was more than weak words: the detector was sure, or a strong word (weak words alone never move a call)
        self._passed_over = False         # the turn before said nothing about the language
        self._weak = 0                    # weak turns in a row in `_run_in` not yet counted (two make one)
        self._recent: deque[tuple[str | None, float, int]] = deque(maxlen=2)   # what the detector named in each of the caller's last two turns since the last switch, how sure, and its counted words
        self._home = home
        self.home_heard = False      # a SURE turn in the line's own language was heard in this call: from then on one turn alone never switches (a television, another person)
        self._home_strong = 0        # turns in a row with two strong words of the line's language in the call's letters, away from it
        self._own_clear = False      # ... with a dialect word or two clear words (one "నా" can be the locked recogniser's)
        self._own_seen = False       # the caller spoke the line's language in the call's own letters: one turn's words alone never switch any more
        self._own_telugu = False     # ... surely, with a word the recogniser never puts into a translated English sentence: the caller speaks Telugu, whatever the detector said or missed
        self._listened = 0           # turns listened to in this call (MAX_LISTENED)
        self._put_off: str | None = None   # the language of a late switch that was dropped one turn ago for Telugu words the detector had not heard yet
        self._late_dropped = False   # a late switch was dropped for the turn whose log line comes next
        self._heard_switches = 0     # switches by hearing in this call (MAX_HEARD_SWITCHES)
        self._en_gaps = 0            # short "en" readings in a row inside a run
        self._home_run = 0           # sure turns in the line's language in a row while away from it (two of them with everyday words bring the call home)
        self._relistens = 0
        self._unsettled: list[tuple[_Turn, Heard]] = []   # a "do not call me" in joined words whose turn could not be heard by itself: for the end of the call only, the live call knows nothing of it
        self._written: set[int] = set()   # the turns of which the detector wrote something down (wrote())
        self._unnoticed = 0               # listenings given to the detector although the call's own recogniser noticed no speech (at most UNNOTICED)
        self._at_work: dict[asyncio.Future[None], tuple[_Turn, _Piece]] = {}
        self._tasks: set[asyncio.Future[None]] = set()
        self.no_speech = 0    # of `no_answer`: the service noticed no speech in the sound at all (the others: speech, but no words)
        self.slowest_ms = 0   # the longest a detector took after the caller's turn was over
        self.closed: dict[int, int] = {}   # the close codes of connections that failed or gave no answer
        self.seconds = 0.0    # the audio the second recogniser was given (it is billed)
        self.usage: Any = None   # the call's own counter (Usage.stt_seconds), for the ledger
        self.counts = {"heard": 0, "unsure": 0, "silent": 0, "failed": 0,
                       "again": 0, "late": 0, "lost": 0, "no_answer": 0, "gave_way": 0}   # no_answer: the service ended without a final; gave_way: left out for the calls' own connections; again: new tries after a failure; late: the reply was decided before the detector had finished; lost: not even finished at the end of the next turn, so it decided nothing (a slow server shows here)

    def summary(self) -> str:
        """For the one log line at the end of a call: numbers only (closed: how the service ended the connections that failed or gave no answer, "1003:2")."""
        return f"seconds={self.seconds:.1f} " + " ".join(f"{name}={n}" for name, n in self.counts.items()) + f" closed={','.join(f'{code}:{n}' for code, n in sorted(self.closed.items())) or '-'} slowest_ms={self.slowest_ms} no_speech={self.no_speech}"

    @property
    def home(self) -> str:
        """The line's own language."""
        return self._home

    @property
    def allowed(self) -> frozenset[str]:
        """The languages this call may move to (the line's own always among them)."""
        return self._allowed

    @property
    def listening(self) -> bool:
        return (self._left > 0 or self.needed()) and not self._failed and len(self._allowed) > 1 and self._listened < MAX_LISTENED and not (self.decides and self.seconds >= MAX_LISTEN_S)

    def over(self, stt: StreamingStt) -> StreamingStt:
        """The call's recogniser with this ear beside it."""
        return _Beside(stt, self)

    # ---- the audio -----------------------------------------------------------------------------------------------------------------------------

    def start(self) -> tuple[_Piece, Callable[[], None]]:
        """One listening of the call begins: where a copy of its audio goes, and what to call when the call's own recogniser heard nothing in it."""
        turn, piece = self._now, _Piece()
        turn.pieces.append(piece)
        task = asyncio.ensure_future(self._detect(piece, turn))
        turn.open.add(task)
        self._tasks.add(task)
        task.add_done_callback(turn.open.discard)
        task.add_done_callback(lambda done: None if done.cancelled() or piece.aside else self._note_done(turn))
        task.add_done_callback(self._tasks.discard)
        self._at_work[task] = (turn, piece)
        task.add_done_callback(lambda done: self._at_work.pop(done, None) and None)

        def drop() -> None:
            """The call's own recogniser wrote nothing in this listening. If somebody spoke in it, the detector finishes it, beside the turn: no reply waits for it (27 Dec 2026: a "do not call me" that only the detector understood)."""
            if not piece.spoke.is_set() and self._unnoticed < UNNOTICED:
                self._unnoticed += piece.unnoticed()
            if piece.spoke.is_set():
                piece.aside = True
                turn.open.discard(task)
                piece.end()
            else:
                task.cancel()
            if piece in turn.pieces:
                turn.pieces.remove(piece)

        return piece, drop

    def _earlier(self, turn: _Turn, piece: _Piece) -> bytes:
        """The earlier pieces of the same turn (the caller paused in the middle): the detector hears all of the turn, so its last answer speaks for all of it."""
        if piece.aside:
            return b""
        parts = [speech_only(bytes(p.audio)) for p in turn.pieces[: turn.pieces.index(piece)] if p.audio]
        audio = b"".join(part + _GAP for part in parts)
        if self.decides and self._undecided and not self.needed():   # (a "do not call me" is open: its answer is heard by itself)
            turn.whole, piece.joined = False, True   # (its text is more than this turn: it is never read as the caller's words, read() below)
            piece.before = [words for _, words in self._undecided]
            audio = b"".join(part + _GAP for part, _ in self._undecided) + audio
        limit = int(KEEP_S * RATE) * 2
        if len(audio) > limit:
            turn.whole, piece.before = False, []   # (its beginning is cut off: where a turn ends is not known any more)
        return audio[-limit:]

    def _keep_stop(self, piece: _Piece, turn: _Turn, heard: Heard, last: int | None, kept: tuple[_Turn, Heard] | None) -> tuple[_Turn, Heard] | None:
        """The clear "do not call me" in joined words, for the caller's next reply to ask about; once. With `last` (the turn was heard by itself) only what fits that counts: one kept before that does not is dropped."""
        part = stop_in_one_turn(heard.text, piece.before, last) if piece.before else None
        piece.said_once = part is not None or bool(language_rule.names_one(heard.text))
        if part is None:
            self._unread = [one for one in self._unread if one is not kept]
            return None
        if kept is None:
            kept = (turn, Heard(heard.language, None, part))
            self._unread.append(kept)
        return kept

    async def _detect(self, piece: _Piece, turn: _Turn) -> None:
        from app.telephony import triggers

        ended = asyncio.Event()
        given = 0.0

        def billed(frame: bytes) -> bytes:
            nonlocal given
            spent = len(frame) / 2 / RATE
            given += spent
            self.seconds += spent
            if self.usage is not None:
                self.usage.stt_seconds += spent
            return frame

        async def frames() -> AsyncIterator[bytes]:
            earlier = self._earlier(turn, piece)
            for at in range(0, len(earlier), 3200):   # 100 ms at a time (Sarvam takes at most half a second in one message)
                yield billed(earlier[at : at + 3200])
            first = True
            while (frame := await piece.queue.get()) is not None:
                if first and earlier:
                    frame = speech_only(frame, end=False)   # no long pause between the earlier words and these
                first = False
                for at in range(0, len(frame), 3200):
                    yield billed(frame[at : at + 3200])
            if self.decides:   # quiet until it can decide, as fast as the line takes it
                quiet = bytes(int(max(LAST_QUIET_S, DECIDE_S - given) * RATE) * 2)
                for at in range(0, len(quiet), 3200):
                    yield billed(quiet[at : at + 3200])
            ended.set()

        async def alone() -> AsyncIterator[bytes]:
            """This turn once more, without the earlier ones."""
            audio = b"".join(speech_only(bytes(p.audio)) + _GAP for p in ([piece] if piece.aside else turn.pieces[: turn.pieces.index(piece) + 1]) if p.audio)
            audio += bytes(max(int(LAST_QUIET_S * RATE) * 2, int(DECIDE_S * RATE) * 2 - len(audio)))
            for at in range(0, len(audio), 3200):
                yield billed(audio[at : at + 3200])

        async def hear(audio: AsyncIterator[bytes]) -> AsyncIterator[Heard]:
            detector = self._detector()
            events = detector.events(audio)
            final = spoke = False
            try:
                async for ev in events:
                    spoke = spoke or ev.kind in ("speech_start", "partial")
                    if ev.kind == "final":
                        final = True
                        if ev.text.strip():
                            yield Heard(ev.language, ev.confidence, ev.text.strip())
                if not final:
                    self.counts["no_answer"] += 1
                    self.no_speech += not spoke
                    self._note_closed(detector)
            except Exception:
                self._note_closed(detector)
                raise
            finally:
                with suppress(Exception):
                    await events.aclose()  # type: ignore[attr-defined]

        async def read() -> None:
            async for heard in hear(frames()):
                if piece.aside:
                    part = about_calls(heard.text) if piece.joined else heard.text
                    refusal = None if part is None else unsettled_refusal(heard.text, part, piece.before)
                    if refusal is not None:
                        piece.refusal = Heard(heard.language, None, refusal)
                    continue
                piece.heard, turn.answered = heard, True
                if turn.n:
                    self._written.add(turn.n)
                if not piece.joined:
                    self._unread.append((turn, heard))
                    continue
                # (25 Dec 2026, review: "call me" two turns back, heard again with "all right", took a "do not call me" back) joined with earlier turns: for the language only, never the caller's words. Is something about calls in
                # it? Then this turn is heard once more by itself, and that counts. Of the joined words only a CLEAR "do not call me" within one turn's words is kept, as an unsure one (asked about, never dropped): until, or
                # unless, the turn by itself says something about calls. ("I do not want it" + "I will call" is no refusal: second review)
                piece.said_once = bool(language_rule.names_one(heard.text))
                if (part := about_calls(heard.text)) is None:
                    continue
                kept = self._keep_stop(piece, turn, heard, None, None)
                if (refusal := unsettled_refusal(heard.text, part, piece.before)) is not None:   # (27 Dec 2026: it was lost when the turn could not be heard by itself in time)
                    piece.refusal = Heard(heard.language, None, refusal)
                if not await self._may_open():
                    continue
                async for again in hear(alone()):
                    if triggers.refusal_kind(again.text) is not None or (again.sure and triggers.wants_call(again.text)):
                        self._unread = [one for one in self._unread if one is not kept]
                    else:
                        kept = self._keep_stop(piece, turn, heard, len(again.text.split()), kept)   # (a stop that is not in this turn was said in an earlier one)
                    self._unread.append((turn, again))
                    if kept is not None or triggers.refusal_kind(again.text) is not None or all(by_the_detector for by_the_detector, _ in piece.before):
                        piece.refusal = None   # (else an earlier turn that the detector has never read by itself is in there: it may have been said in that one)

        reading: asyncio.Future[Any] | None = None
        ending: asyncio.Future[Any] | None = None
        try:
            await piece.spoke.wait()   # no connection for a silence
            await asyncio.sleep(max(0.0, piece.opened + self._open_after_s - asyncio.get_running_loop().time()))
            if self._failed:
                return
            asked_at = asyncio.get_running_loop().time()
            may = await self._may_open()
            turn.held_ms += round((asyncio.get_running_loop().time() - asked_at) * 1000)
            if not may:
                if turn.counted and not turn.opened:   # (left out: it uses up none of the turns that may be listened to)
                    turn.counted = False
                    self._listened -= 1
                return
            turn.opened = True
            if self._again:
                self._again = False
                self.counts["again"] += 1
            reading, ending = asyncio.ensure_future(read()), asyncio.ensure_future(ended.wait())
            both: set[asyncio.Future[Any]] = {reading, ending}
            await asyncio.wait(both, return_when=asyncio.FIRST_COMPLETED)
            await asyncio.wait_for(reading, FINISH_S)   # the call's own turn is over: the detector has the same audio and only its last words to say
        except TimeoutError:
            self.counts["silent"] += 1
        except Exception as exc:  # noqa: BLE001 - the call never depends on this
            self.counts["failed"] += 1
            self._failed = True
            log.warning("phone_language_ear failed=%d class=%s", self.counts["failed"], exc.__class__.__name__)
        finally:
            for fut in (reading, ending):
                if fut is not None:
                    fut.cancel()
            if piece.refusal is not None:   # (too late, no free moment, no answer, or a failure)
                self._unsettled.append((turn, piece.refusal))
                piece.refusal = None

    def _note_done(self, turn: _Turn) -> None:
        turn.done_at = asyncio.get_running_loop().time()
        if turn.opened and not turn.open and (after := self._after_ms(turn)) is not None:
            self.slowest_ms = max(self.slowest_ms, after)

    @staticmethod
    def _after_ms(turn: _Turn) -> int | None:
        """How long after the caller's turn the detector had its answer: its REAL delay (0: before the turn was over). The log line itself comes only when the next turn is over, and `late` counts every turn whose reply did not wait."""
        if turn.over_at is None or turn.done_at is None or turn.open or not turn.opened:
            return None
        return max(0, round((turn.done_at - turn.over_at) * 1000))

    def _note_closed(self, detector: Any) -> None:
        code = getattr(detector, "close_code", None)
        if isinstance(code, int):
            self.closed[code] = self.closed.get(code, 0) + 1

    async def _may_open(self) -> bool:
        """The callers' own recognisers come first, in every call of this process: the ear waits for a quiet moment, and leaves the turn out when none comes."""
        if self._opens is None:
            return True
        clock = asyncio.get_running_loop().time
        until = clock() + GIVE_WAY_S
        while (wait := self._opens.take(OPENS_APART_S, OPENS_A_MINUTE)) > 0:
            if clock() + wait > until:
                self.counts["gave_way"] += 1
                return False
            await asyncio.sleep(wait)
        return True

    # ---- the decision --------------------------------------------------------------------------------------------------------------------------

    async def verdict(self, current: str, own: str = "") -> Verdict:
        """The caller's turn is over (`own`: what the call's recogniser wrote): does the call change its language? Called once per turn, before the reply."""
        turn = self._turn_over(own, current)
        clock = asyncio.get_running_loop().time
        left = self._wait_s

        async def finished() -> None:
            """Waits for this turn's detector: `_wait_s` in all, however often it is asked."""
            nonlocal left
            if turn.open and left > 0:
                began = clock()
                await asyncio.wait(set(turn.open), timeout=left)
                left -= clock() - began

        late, self._late = self._late, None
        put_off, self._put_off = self._put_off, None
        found = self._weigh(late, current) if late is not None else None   # (a switch due to the turn before: the reply answers this one)
        if self.decides and found is not None and turn.open:
            await finished()   # (the late answer moves the call: is it still that language now?)
        if found is not None and found.why != "heard_request" and current == self._home and surely_own(current, own) and not self._decided_other(turn, turn.heard if not turn.open else None, current):
            # (25 Dec 2026, review) the late answer moves the call, but the caller now speaks clear Telugu: no switch, and nothing heard before counts any more
            decided = turn.open and late is not None and self._decided_other(late, late.heard, current) and not language_signs.dialect(language_rule.content_words(own))
            if not (decided and (put_off == found.switch_to or found.why == "heard_turns")):   # (these words may be the locked recogniser's TRANSLATION: a second whole sentence decided in the same language, in a row, moves the call without waiting for this turn's answer)
                self._put_off = found.switch_to if decided else None
                self._clear()
                self._heard_switches = max(0, self._heard_switches - 1)
                self._late_dropped = True
                found = None
        if turn.open and (self._run or found is not None or self.needed() or self._words_of(turn, current) is not None):
            await finished()
        self.counts["late"] += bool(turn.open)
        if found is not None:
            now = turn.heard if not turn.open else None
            if now is not None and now.sure and now.language == current and found.why != "heard_request" and (says_something(current, now.text) or home_words(current, now.text)):
                # (24 Dec review 1) the late answer (a television one turn back) loses to the caller's own turn now, surely in the call's language: no switch, and this turn is counted too
                self._clear()
                if found.why != "heard_home":
                    self._heard_switches = max(0, self._heard_switches - 1)   # (a dropped switch does not count towards MAX_HEARD_SWITCHES)
                self.counts["heard"] += 1
                self._note_named(now)
                self._note_home(now)
                self._use_up(turn, now, current)
                self._log_turn(turn, now, "late_dropped")
                found = None
            else:
                if now is not None:
                    self.counts["heard" if now.sure else "unsure"] += 1
                    self._note_named(now)
                    self._use_up(turn, now, current)
                    self._log_turn(turn, now, "after_late")   # (24 Dec: before, the turn after a late switch was never looked at)
                found = Verdict(found.switch_to, found.why, now.text if now is not None and now.sure and now.language == found.switch_to and turn.whole else None)
        elif turn.open:
            self._late = turn   # not finished: this turn is answered as before, and counted with the next one
        else:
            found = self._weigh(turn, current)
        also, before = self._take(turn)
        self._forget_said_once(own, also, before)
        if found is None:
            return Verdict(also=also, late=before)
        log.info("phone_language_heard to=%s why=%s", found.switch_to, found.why)
        return Verdict(found.switch_to, found.why, found.text, also, before)

    def _turn_over(self, own: str, current: str | None = None) -> _Turn:
        turn, self._now = self._now, _Turn()
        self.turns_over += 1
        if self._failed and self.counts["again"] < MAX_RECONNECTS:
            self._failed, self._again = False, True
        turn.own, turn.n, turn.over_at = own, self.turns_over, asyncio.get_running_loop().time()
        turn.counted = bool(turn.pieces) and (turn.opened or bool(turn.open))
        self._listened += turn.counted
        if turn.answered:
            self._written.add(turn.n)
        turn.away = current is not None and current != self._home
        if not turn.away and not self.decides:
            self._left = max(0, self._left - 1)
        return turn

    def _use_up(self, turn: _Turn, heard: Heard | None, current: str) -> None:
        """(24 Dec, third review) Away from the line's language a turn uses up a listening turn only when the detector was SURE of the call's current language (short answers heard as
        unsure English, six times over, must not stop the ear before the caller's clear Telugu)."""
        if turn.away and heard is not None and heard.sure and heard.language == current:
            self._left = max(0, self._left - 1)
        elif self.decides and not turn.away and self._told(heard):
            self._left = max(0, self._left - 1)   # (a turn that decided nothing, a name or "ok", does not end the listening)

    @staticmethod
    def _told(heard: Heard | None) -> bool:
        """The turn said which language is spoken: the detector was sure and there are words of that language in it."""
        return heard is not None and heard.sure and heard.language is not None and (says_something(heard.language, heard.text) > 0 or home_words(heard.language, heard.text))

    def _keep_undecided(self, turn: _Turn, heard: Heard | None) -> None:
        """The turn is weighed: its sound is heard again with the caller's next words when it decided nothing. Never one that asks not to be called, to be called, or for a language: that was said once and counts once."""
        if not self.decides:
            return
        if self._told(heard) or self._said_once(turn.own) or (heard is not None and (turn.pieces[-1].said_once if turn.pieces[-1].joined else self._said_once(heard.text))):
            self._undecided = []
            return
        audio = b"".join(speech_only(bytes(p.audio)) for p in turn.pieces if p.audio)
        if audio:
            before = turn.pieces[-1].before if turn.pieces else []
            read = len(heard.text.split()) - sum(one[0] or one[1] for one in before) if heard is not None else 0
            self._undecided.append((audio, (max(0, read), len(turn.own.split()))))
        while self._undecided and sum(len(sound) for sound, _ in self._undecided) > int(JOIN_S * RATE) * 2:
            self._undecided.pop(0)

    @staticmethod
    def _said_once(text: str) -> bool:
        """A "do not call me", a "please call me", or a language named: it counts in its own turn and is never heard again with later words."""
        from app.telephony import triggers

        return bool(text) and (triggers.refusal_kind(text) is not None or triggers.wants_call(text) or bool(language_rule.names_one(text)))

    def _forget_said_once(self, own: str, also: Iterable[Heard], late: Iterable[Late]) -> None:
        """After such a turn nothing said before it is heard again either."""
        if self._undecided and any(self._said_once(text) for text in (own, *(h.text for h in also), *(one.heard.text for one in late))):
            self._undecided = []

    def _decided_other(self, turn: _Turn, heard: Heard | None, current: str) -> bool:
        """The detector has DECIDED on a whole sentence of another language: the Telugu words the locked recogniser wrote are its translation of it, not the caller's (a real call, 25 Dec 2026: five Kannada words, "own_words", no
        switch). A dialect word, which only a Telugu speaker brings, still holds the call."""
        return (self.decides and heard is not None and heard.language is not None and heard.language not in (current, "en") and heard.language in self._allowed and float(heard.confidence or 0.0) >= DECIDED
                and says_something(heard.language, heard.text) >= ONE_TURN_WORDS and says_a_sentence(heard.language, heard.text) and not language_signs.dialect(language_rule.content_words(turn.own)))

    def _take(self, turn: _Turn | None) -> tuple[tuple[Heard, ...], tuple[Late, ...]]:
        """What nobody has read yet: of this turn, and of the turns before it. Read once."""
        unread, self._unread = self._unread, []
        return tuple(h for t, h in unread if t is turn), tuple(Late(t.n or self.turns_over + 1, t.own, h) for t, h in unread if t is not turn)

    async def read(self, own: str, current: str | None = None) -> Verdict:
        """The caller's turn is over and the call's own words have already decided the language: only what was heard."""
        turn = self._turn_over(own, current)
        if turn.open and self.needed():
            await asyncio.wait(set(turn.open), timeout=self._wait_s)
        heard = turn.heard if not turn.open else None
        self._note_named(heard)
        if current is not None:
            self._use_up(turn, heard, current)
        self._log_turn(turn, heard, "rule")
        also, late = self._take(turn)
        self._forget_said_once(own, also, late)
        return Verdict(also=also, late=late)

    def _note_named(self, heard: Heard | None) -> None:
        """Every finished turn, heard or not: only the last two speak (a turn with nothing heard pushes an old sign out)."""
        if heard is None or heard.language is None:
            self._recent.append((None, 0.0, 0))
        else:
            self._recent.append((heard.language, float(heard.confidence or 0.0), says_something(heard.language, heard.text)))

    def may_switch_by_hearing(self) -> bool:
        return self._heard_switches < MAX_HEARD_SWITCHES

    def count_switch_by_hearing(self) -> None:
        self._heard_switches += 1

    def _note_home(self, heard: Heard | None) -> None:
        if heard is not None and heard.sure and heard.language == self._home and _words(heard.text):
            self.home_heard = True

    def backs(self, language: str) -> bool:
        """The detector named this language in one of the caller's last two turns since the last switch, at BACK_CONFIDENCE or more."""
        return any(lang == language and conf >= BACK_CONFIDENCE for lang, conf, _ in self._recent)

    def elsewhere(self, current: str) -> bool:
        """No listening sound in the call's language now? While the ear listens: during the caller's first turn (nothing is known yet), or the last turn was named another of our Indian
        languages at HOLD_CONFIDENCE or more, or the last two turns both English at ENGLISH_HOLD or more."""
        if not self.listening:
            return False
        if self.turns_over == 0:
            return True
        last = self._recent[-1] if self._recent else (None, 0.0, 0)
        if last[0] not in (None, "en", current) and last[1] >= HOLD_CONFIDENCE:
            return True
        return current != "en" and len(self._recent) == 2 and all(lang == "en" and conf >= ENGLISH_HOLD and words > 0 for lang, conf, words in self._recent)   # (real English sentences: a Telugu "ok" twice is no reason)

    def _log_turn(self, turn: _Turn, heard: Heard | None, result: str) -> None:
        """One line per listened turn: codes and numbers only, never a word (what decided it: the bar, the word filter, or the detector's own choice)."""
        if self._late_dropped and result != "switch":
            result = "late_dropped"
        self._late_dropped = False
        if heard is None:
            said, conf, words = ("open" if turn.open else "none"), "-", 0
        else:
            said = heard.language or "other"
            conf = "-" if heard.confidence is None else f"{heard.confidence:.2f}"
            words = says_something(heard.language, heard.text) if heard.language is not None else 0
        log.info("phone_language_turn n=%d said=%s conf=%s words=%d own_words=%d result=%s run=%s:%d weak=%d ear_after_ms=%s open_wait_ms=%d", turn.n, said, conf, words, len(_words(turn.own)), result, self._run_in or "-", len(self._run), self._weak, "-" if (after := self._after_ms(turn)) is None else after, turn.held_ms)

    @property
    def unread(self) -> tuple[str, ...]:
        return tuple(h.text for _, h in self._unread)

    def _clear(self) -> None:
        self._run, self._run_in, self._run_strong, self._passed_over, self._weak, self._en_gaps = [], None, False, False, 0, 0

    def _weigh(self, turn: _Turn, current: str) -> Verdict | None:
        """One turn's result; None: the call stays. Logged once (phone_language_turn)."""
        heard = turn.heard if not turn.open else None
        self.counts["lost"] += bool(turn.open)
        if heard is not None:
            self.counts["heard" if heard.sure else "unsure"] += 1
        self._note_named(heard)
        self._note_home(heard)
        self._use_up(turn, heard, current)
        own = current == self._home and own_words(current, turn.own)
        other = heard is not None and heard.sure and heard.language != current   # (a locked recogniser puts an everyday word of its own into another language's sentence: one word against a sure detector decides nothing)
        surely = own and surely_own(current, turn.own)
        if surely and other and heard is not None and (self._backed(turn, heard) or self._plain_english(turn, heard) or self._decided_other(turn, heard, current)):
            surely = False
        if surely or (own and not other):
            self._clear()   # (24 Dec review) the caller's own clear Telugu, also between two turns of a television or a second person: what was counted is gone, whatever the detector says
        if surely and other and heard is not None and asked_for(heard.text) is None:
            found, result = None, "own_words"   # ("ఎర్ర సీరె బేకు మాకి ఎష్టు ఐతాది" is Telugu, also when the detector is sure of Kannada)
        else:
            found, result = self._by_words(turn, heard, current) or self._decide(turn, heard, current)
        sign = self._words_of(turn, current) if current != self._home else None
        if sign is not None and sign[0] == self._home and sign[1] >= 2:
            self._home_strong += 1
            if self._home_strong >= 2 and found is None:   # two turns in a row, each with two strong Telugu words in the call's letters: home, however sure the detector is of something else
                found, result = Verdict(self._home, "heard_home", None), "switch"
        elif _words(turn.own):
            self._home_strong = 0
        if current == self._home and own_words(current, turn.own) and not self._decided_other(turn, heard, current):
            self._own_seen = True
            self._own_clear = self._own_clear or surely_own(current, turn.own)
            self._own_telugu = self._own_telugu or (surely_own(current, turn.own) and _telugu_only(turn.own))
        if found is not None and found.why not in ("heard_request", "heard_home"):   # (asking, and coming back to the line's language, always work)
            if self._heard_switches >= MAX_HEARD_SWITCHES:
                found, result = None, "switch_cap"   # (24 Dec review 5) a mixed speaker: no more switches by hearing in this call (a request still works)
            else:
                self._heard_switches += 1
        self._log_turn(turn, heard, result)
        self._keep_undecided(turn, heard)
        return found

    def _backed(self, turn: _Turn, heard: Heard) -> bool:
        """The one case where two clear Telugu words do not hold the call: the locked recogniser wrote a Kannada caller's second sentence as "నాకు చీర కావాల్సింది" (gate D, jkn-07). The turn before was surely that
        language, the detector is very sure again, no dialect word and no third clear word is in it, and the caller has said nothing clear in the line's language before."""
        return (heard.language == self._run_in and len(self._run) >= 1 and self._run_strong and float(heard.confidence or 0.0) >= ONE_TURN_CONFIDENCE
                and not self._own_clear and not self.home_heard and not language_signs.dialect(language_rule.content_words(turn.own))
                and clear_words(self._home, turn.own) <= 2)

    def _plain_english(self, turn: _Turn, heard: Heard) -> bool:
        """(25 Dec 2026, gate D, jen-02) The recogniser locked to Telugu TRANSLATES whole English sentences ("Hi, can I come to the shop tomorrow morning" was written "హాయ్, నేను అటు మొన్న రోజు షాప్ కి వెళ్ళవచ్చు"), so
        its Telugu words are not the caller's. They do not hold the call against a long English sentence the detector is very sure of, while it has not surely heard Telugu in this call and no dialect word, no everyday shop
        word or politeness ("ధర ఎంత", "ఉందా అండీ": the translation keeps the nouns English, "ప్రైస్ ఏంటి") and no third clear word is there, nor was in an earlier surely Telugu turn. The turn then counts as one turn, no more: English still needs two.
        Only on a Telugu line (what the other recognisers do was not seen), and not for callers heard as Kannada or Hindi: border Telugu is heard as those just as surely."""
        words = _words(heard.text)
        return (self._home == "te" and heard.language == "en" and float(heard.confidence or 0.0) >= PLAIN_ENGLISH_CONFIDENCE and says_something("en", heard.text) >= PLAIN_ENGLISH_WORDS
                and all(w.isascii() and w not in ROMAN_WORDS["te"] for w in words)
                and not self.home_heard and not self._own_telugu and not _telugu_only(turn.own) and clear_words(self._home, turn.own) <= 2)

    def _words_of(self, turn: _Turn, current: str) -> tuple[str, int, int] | None:
        sign = sign_of(turn.own, current, self._home)
        return sign if sign is not None and sign[0] in self._allowed else None

    def _by_words(self, turn: _Turn, heard: Heard | None, current: str) -> tuple[Verdict | None, str] | None:
        """(24 Dec 2026) The detector names no Indian language for sure, but the call's own recogniser wrote words of another language ("ముజు ... చాహియే"): one strong word, two weak ones, or a weak one with a detector
        that heard something else, count as one turn of that language. A sentence with two of them, one strong, switches alone, like `heard_one`: only while the caller has said nothing in the line's language, and
        only when the detector has answered and did not say the call's language."""
        sign = self._words_of(turn, current)
        if sign is None:
            return None
        language, strong, weak = sign
        if heard is not None and heard.sure and not (self._home == current == "te" and language == "hi" and heard.language == "en" and strong + weak >= 2 and asked_for(heard.text) is None):
            return None   # (25 Dec 2026, gate D, jhi-10: "ఛే బజే ఆ సక్తి హూ" was named English at 0.96. Two clear Hindi words in the call's letters: the turn is Hindi and never opens an English run)
        other = heard is not None and heard.language != current
        if not strong and weak < 2 and not (other and heard is not None and heard.language in (language, "en") and float(heard.confidence or 0.0) >= OTHER_CONFIDENCE):
            return None
        words = len(_words(turn.own))
        if self._run_in != language:
            self._clear()
        self._run_in, self._passed_over, self._weak, self._en_gaps = language, False, 0, 0
        self._run.append(words)
        self._run_strong = self._run_strong or bool(strong)
        back = language == self._home
        if len(self._run) >= 2 and (back or (self._run_strong and max(self._run[-2:]) >= 3)):   # (back to the line's own language: one clear word per turn, two turns in a row)
            return Verdict(language, "heard_home" if back else "words_turns"), "switch"
        if strong and strong + weak >= 2 and words >= ONE_TURN_WORDS and other and (back or (not self.home_heard and not self._own_seen)):
            return Verdict(language, "heard_home" if back else "words_one"), "switch"
        return None, "words"

    def _decide(self, turn: _Turn, heard: Heard | None, current: str) -> tuple[Verdict | None, str]:
        if heard is not None and heard.language == "en" and current != "en" and (not heard.sure or not says_something("en", heard.text)):
            self._en_gaps += 1   # (24 Dec 2026, gate D: the detector writes the short turns of EVERY language as unsure English) no evidence: it neither breaks nor carries a run ...
            if self._en_gaps > MAX_EN_GAPS:
                self._clear()    # ... but a run survives at most MAX_EN_GAPS of them in a row (review 4)
                return None, "en_short_ends_run"
            return None, "en_short"
        self._en_gaps = 0
        home_turn = heard is not None and heard.sure and heard.language == self._home and current != self._home
        if home_turn and heard is not None and not _words(heard.text) and not home_words(self._home, heard.text):
            pass   # (only "అవును", "సరే", a greeting: the count stays as it is)
        else:
            self._home_run = self._home_run + 1 if home_turn and home_words(self._home, heard.text if heard else "") else 0
        if home_turn and heard is not None and ((says_a_sentence(self._home, heard.text) and says_something(self._home, heard.text) >= HOME_WORDS if self.decides
                                                 else says_a_sentence(self._home, heard.text) or (says_something(self._home, heard.text) >= 2 and float(heard.confidence or 0.0) >= ONE_TURN_CONFIDENCE))
                                                or self._home_run >= 2):   # (one sentence of the line's language; or two short answers in a row with its everyday words: "చీర ధర", "పట్టు చీర". A name or a place never)
            self._clear()   # (24 Dec 2026) back to the line's own language
            self._home_run = 0
            return Verdict(self._home, "heard_home", heard.text if turn.whole else None), "switch"
        if heard is not None and heard.weak and self._run and self._run_in == heard.language and heard.language != current:
            words = says_something(str(heard.language), heard.text)
            if words:   # (24 Dec 2026) named in the language of a run that a SURE turn opened, not sure enough alone: carries the run on; two in a row count as one sure turn. Never starts a run
                self._run_in, self._passed_over = heard.language, False
                self._weak += 1
                if self._weak < 2:
                    return None, "weak"
                self._weak = 0
                return self._count(str(heard.language), words, heard, turn, "weak_pair")
        if heard is None or not heard.sure:
            if _words(turn.own):
                self._clear()   # not sure of a turn with words in it
                return None, ("open" if heard is None and turn.open else "none" if heard is None else "unsure")
            self._pass_over()
            return None, "empty"
        asked = asked_for(heard.text)
        if asked is not None and asked in self._allowed:
            self._clear()
            return (Verdict(asked, "heard_request", heard.text if heard.language == asked and turn.whole else None), "switch") if asked != current else (None, "asked_same")
        language = heard.language
        if language is None or language == current or language not in self._allowed:
            self._clear()
            return None, ("same" if language == current else "other" if language is None else "not_allowed")
        words = says_something(language, heard.text)
        if not words:
            self._pass_over()
            return None, "no_words"
        if self._run_in != language:
            self._clear()
        self._run_in, self._passed_over = language, False
        self._weak = 0
        return self._count(language, words, heard, turn, "sure")

    def _count(self, language: str, words: int, heard: Heard, turn: _Turn, result: str) -> tuple[Verdict | None, str]:
        self._run.append(words)
        self._run_strong = True
        text = heard.text if turn.whole and heard.sure else None   # (a weak turn's words are not answered: the call's own recogniser writes them next)
        if len(self._run) >= 2 and max(self._run[-2:]) >= 3:
            return Verdict(language, "heard_turns", text), "switch"
        if (language != "en" and not self.home_heard and not self._own_seen and words >= ONE_TURN_WORDS and float(heard.confidence or 0.0) >= ONE_TURN_CONFIDENCE
                and says_a_sentence(language, heard.text)):   # (24 Dec 2026, gate D) one clear SENTENCE in te/kn/hi is enough, but only until the caller has clearly spoken the line's language; English never alone
            return Verdict(language, "heard_one", text), "switch"
        if (self.decides and language == "en" and not self.home_heard and not self._own_seen and words >= ENGLISH_ALONE and float(heard.confidence or 0.0) >= DECIDED):
            return Verdict(language, "heard_one", text), "switch"
        if self._short_sentence(language, words, heard, turn):
            return Verdict(language, "heard_short", text), "switch"
        return None, result

    def _short_sentence(self, language: str, words: int, heard: Heard, turn: _Turn) -> bool:
        """(25 Dec 2026, gate D, jkn-11: "ಸಾರ್, ಆರು ಗಂಟೆಗೆ ಬರಬಹುದಾ", written "సార్ ఆరు గంటెకి బరబహుదా", then only "ok" and "bye") Two counted words are enough for one turn alone when a form only Kannada or Hindi speakers use
        (language_signs.only) stands in BOTH: what the detector wrote and the call's own words. Only on a Telugu line, and with no clear Telugu word but a number in the call's own words."""
        return (self._home == "te" and language in ("kn", "hi") and words == 2 and float(heard.confidence or 0.0) >= ONE_TURN_CONFIDENCE and not self.home_heard and not self._own_seen
                and language_signs.only(language, heard.text) and language_signs.only(language, turn.own)
                and not own_words("te", " ".join(w for w in language_rule.content_words(turn.own) if w not in _NUMBERS)))

    def _pass_over(self) -> None:
        """Nothing in this turn: a run may go on after ONE of these."""
        if self._passed_over:
            self._clear()
        else:
            self._passed_over = True

    def stays(self) -> None:
        """The caller asked for the language the call already speaks (24 Dec 2026: "please speak in Telugu", while two late answers of the detector were about to move the call to English): what was heard before speaks no more."""
        self._clear()
        self._recent.clear()
        self._undecided = []
        self._late = self._put_off = None

    def switched(self) -> None:
        """The call changed its language (by this ear or by the rule): what was heard before speaks no more (24 Dec review: an old sign undid a right switch), and the ear listens again for a
        while so the caller can go back, at most RELISTENS times in a call."""
        self._clear()
        self._put_off = None
        self._undecided = []   # (heard under the old language: it must not speak for or against the new one)
        self._recent.clear()
        self._home_run = self._home_strong = 0
        self._now, self._late = _Turn(), None
        if self._relistens < RELISTENS:
            self._relistens += 1
            self._left = self._turns

    async def settle(self, wait_s: float) -> None:
        """After the call: a detector that is still at work may finish. Nothing is read or given up here; leftover() does that."""
        if self._tasks:
            await asyncio.wait(set(self._tasks), timeout=wait_s)

    async def leftover(self, wait_s: float = LEFTOVER_S) -> tuple[Late, ...]:
        """After the call: what the detector heard and nobody has read yet (a last "do not call me" said just before hanging up), with the call's own words of the turn. Also every refusal in joined words that could not be
        heard again by itself, as an unsure one; one that is still being heard again when the wait is over too."""
        await self.settle(wait_s)
        unsettled, self._unsettled = self._unsettled, []
        for turn, piece in self._at_work.values():
            if piece.refusal is not None:
                unsettled.append((turn, piece.refusal))
                piece.refusal = None
        return (*self._take(None)[1], *(Late(t.n or self.turns_over + 1, t.own, h) for t, h in unsettled))

    def wrote(self, n: int) -> bool:
        """After leftover(): did the detector write down anything of this turn of the call? (The last one may have ended with the call, before verdict() was asked.)"""
        return n in self._written or (n == self.turns_over + 1 and self._now.answered)

    async def close(self) -> None:
        tasks = list(self._tasks)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


class _Beside:
    """The call's own recogniser, unchanged, with a copy of each frame for the ear."""

    def __init__(self, own: StreamingStt, ear: LanguageEar) -> None:
        self._own, self._ear = own, ear

    def __getattr__(self, name: str) -> Any:
        return getattr(self._own, name)

    async def events(self, frames: AsyncIterator[bytes]) -> AsyncIterator[SttEvent]:
        piece: _Piece | None = None
        drop: Callable[[], None] = lambda: None  # noqa: E731
        if self._ear.listening:
            piece, drop = self._ear.start()

        over = False   # the caller has stopped: the detector is told at once, not when the call's own words are written

        async def copied() -> AsyncIterator[bytes]:
            async for frame in frames:
                if piece is not None and not over:
                    piece.put(frame)
                yield frame

        events = self._own.events(copied())
        try:
            async for ev in events:
                if piece is not None and ev.kind in ("speech_start", "partial"):
                    piece.speech()
                if piece is not None and ev.kind == "speech_end" and self._ear.decides and not over:
                    over = True
                    piece.end()
                if ev.kind == "final" and piece is not None:
                    if ev.text.strip():
                        if not over:
                            piece.end()   # at once, not when this connection has closed
                    else:
                        drop()
                    piece = None
                yield ev
        finally:
            if piece is not None and piece.spoke.is_set() and self._ear.gone():
                if not over:
                    piece.end()   # they hung up before the call's own recogniser had finished the words: they are a turn all the same (27 Dec 2026: a real call)
            elif piece is not None:
                drop()   # no words in this listening (a pause that was waited out)
            await events.aclose()  # type: ignore[attr-defined]
