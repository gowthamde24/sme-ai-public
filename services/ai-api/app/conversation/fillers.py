"""Natural fillers while the model is still thinking (job natural-voice): when no reply audio is ready 600 ms after the caller finished, the assistant says a short "హా…" or "ఒక్క నిమిషం అండీ" in the SAME
voice, from a set rendered BEFORE the call (so it costs no latency and no characters during it). Never a beep. At most one filler per turn, and not the same one twice in a row.

Hindi, Kannada, Tamil and Malayalam lines are drafts for a native reader; the Telugu ones follow native-lines/te.md ("ఒక్క నిమిషం అండీ, check చేసి చెప్తాను" is the approved wording)."""

# ruff: noqa: E501

from __future__ import annotations

import json
import random
from collections.abc import Awaitable, Callable
from pathlib import Path

from app.conversation.turntaking import told_not_to
from app.voice import loudness

FILLER_AFTER_MS = 600

FILLERS: dict[str, tuple[str, ...]] = {
    "te": ("హా…", "ఒక్క నిమిషం అండీ"),
    "hi": ("हाँ जी…", "एक मिनट जी"),
    "kn": ("ಹೌದು…", "ಒಂದು ನಿಮಿಷ"),
    "ta": ("ஆமாங்க…", "ஒரு நிமிஷங்க"),
    "ml": ("ഹാ…", "ഒരു മിനിറ്റ്"),
    "mr": ("हं…", "एक मिनिट"),
    "en": ("Hmm…", "One moment"),
}

# The browser voice (job DV follow-up): 3 to 4 short lines per language, rendered ONCE per catalogue voice by scripts/voice_filler_bank.py into data/fillers/ and played when Ask is still checking after
# 700 ms. The Telugu first line is the approved wording of native-lines/te.md; the others are drafts for a native reader, like every non-Telugu line here.
BANK_LINES: dict[str, tuple[str, ...]] = {
    "en": ("One moment, let me check.", "Sure, let me look that up.", "Hmm, one second.", "Just a moment."),
    "te": ("ఒక్క నిమిషం అండీ, check చేసి చెప్తాను.", "హా అండీ, ఒక్క నిమిషం.", "ఒక్క క్షణం అండీ, చూస్తాను."),
    "hi": ("एक मिनट जी, मैं चेक करती हूँ।", "जी, एक सेकंड।", "हाँ जी, अभी देखती हूँ।"),
    "kn": ("ಒಂದು ನಿಮಿಷ, ನೋಡ್ತೀನಿ.", "ಹೂಂ, ಸ್ವಲ್ಪ ಇರಿ.", "ಒಂದು ಸೆಕೆಂಡ್, check ಮಾಡ್ತೀನಿ."),
    "ta": ("ஒரு நிமிடம், பார்த்து சொல்கிறேன்.", "சரி, ஒரு நொடி.", "கொஞ்சம் இருங்கள், check செய்கிறேன்."),
    "ml": ("ഒരു നിമിഷം, നോക്കി പറയാം.", "ശരി, ഒരു സെക്കൻഡ്.", "ഒന്ന് നോക്കട്ടെ, check ചെയ്യാം."),
    "mr": ("एक मिनिट, मी check करते.", "हो, एक सेकंद.", "हं, आत्ता बघते."),   # job M1 drafts; no Marathi voice yet, so nothing is rendered
}
# Hindi and Marathi verbs carry the speaker's gender: a man's voice says "karta" / "karto", a woman's "karti" / "karte" (the other languages' lines are the same for both)
MALE_BANK_LINES: dict[str, tuple[str, ...]] = {
    "hi": ("एक मिनट जी, मैं चेक करता हूँ।", "जी, एक सेकंड।", "हाँ जी, अभी देखता हूँ।"),
    "mr": ("एक मिनिट, मी check करतो.", "हो, एक सेकंद.", "हं, आत्ता बघतो."),
}


def bank_lines(language: str, gender: str = "female") -> tuple[str, ...]:
    """The filler lines of a voice of this language and gender."""
    return MALE_BANK_LINES.get(language, BANK_LINES[language]) if gender == "male" else BANK_LINES[language]
BANK_DIR = Path(__file__).parent / "data" / "fillers"
BANK_INDEX = BANK_DIR / "index.json"
# the default of BROWSER_VOICE_FILLER_AFTER_MS, for the live talk, for EVERY situation group (31 Oct 2026: a filler only when the wait is real; 15 Nov: 800; owner, 14 Dec 2026: 1000, "when the answer is one second
# late"). browser_voice/limits.py and the setting in config.py carry the same number (tests/test_or_fillers.py keeps the three equal). The phone has its own (call_session.CALL_FILLER_AFTER_MS) and is not changed.
BROWSER_FILLER_AFTER_MS = 1000

# 14 Dec 2026 (owner): the live talk's filler is chosen by the situation, not one fixed "one moment". The situation is read from what the owner SAID, because the filler plays before the answer exists (a line
# that says something is done, or sorry, cannot be chosen before it is true). Three groups: ACK (a request to do something: "సరే అండీ"), LOOK (a question that needs a look: "చూస్తాను"), and the lines every
# voice already had (no group: the neutral "one moment"; the phone uses only those). A few variants each, and the bank never says the same line twice in a row. Telugu, Hindi, Kannada and English first; the
# other languages keep their old lines. No line addresses the owner by gender (the Hindi lines are the neutral "-te hain" forms, the same for a man's and a woman's voice; app/agents/register/address.py).
# The Telugu lines are spoken Telugu with English business words, in the owner's own style; the others are drafts for a native reader.
ACK = "ack"
LOOK = "look"
GROUP_LINES: dict[str, dict[str, tuple[str, ...]]] = {
    "en": {ACK: ("Sure.", "Okay, on it.", "Alright."), LOOK: ("Let me check.", "Let me have a look.", "One moment, checking.")},
    "te": {ACK: ("సరే అండీ.", "అలాగే అండీ.", "సరేనండీ, చేస్తాను."), LOOK: ("చూస్తాను అండీ.", "ఒక్క నిమిషం అండీ, చూస్తాను.", "చూసి చెప్తాను అండీ.")},
    "hi": {ACK: ("ठीक है जी।", "जी, ज़रूर।", "जी, बिल्कुल।"), LOOK: ("एक मिनट जी, देखते हैं।", "ज़रा देखते हैं जी।", "एक सेकंड, चेक करते हैं।")},
    "kn": {ACK: ("ಸರಿ.", "ಆಯ್ತು.", "ಆಯ್ತು, ಮಾಡ್ತೀನಿ."), LOOK: ("ನೋಡ್ತೀನಿ.", "ಒಂದು ನಿಮಿಷ, ನೋಡ್ತೀನಿ.", "ಸ್ವಲ್ಪ ಇರಿ, ನೋಡ್ತೀನಿ.")},
}
# what the owner said -> the group. An action word wins over a question (so "can you book the visit?" is a request); no match is the neutral line.
_ACK_WORDS = (
    r"\b(book|send|call|add|create|make|change|set|cancel|remind|schedule|reschedule|message|forward|share|save|delete|remove|update|mark|fix|arrange|confirm|draft|write)\b",
    "చేయండి", "చెయ్యండి", "చేయి", "చెయ్యి", "పంపండి", "పంపు", "బుక్", "యాడ్", "కాల్", "చేర్చండి", "మార్చండి", "రాయండి", "వెయ్యండి", "పెట్టండి", "చెప్పండి",
    "करो", "कीजिए", "करें", "भेजो", "भेजें", "बुक", "जोड़", "बदल", "लिखो", "कॉल करो", "बना",
    "ಮಾಡಿ", "ಕಳುಹಿಸಿ", "ಬುಕ್", "ಸೇರಿಸಿ", "ಬದಲಿಸಿ", "ಬರೆಯಿರಿ", "ಹಾಕಿ",
)
_LOOK_WORDS = (
    r"\b(how (?:many|much|long|far|soon)|what|which|who|when|where|show|tell|check|list|status|find|look)\b",
    "ఎంత", "ఎన్ని", "ఏమి", "ఏంటి", "ఎవరు", "ఎప్పుడు", "ఎక్కడ", "చూపించ", "చెప్పు", "ఉందా", "ఉన్నాయా", "ఏది",
    "कितने", "कितना", "क्या", "कौन", "कब", "कहाँ", "दिखाओ", "बताओ", "बताइए", "है?",
    "ಎಷ್ಟು", "ಏನು", "ಯಾರು", "ಯಾವಾಗ", "ಎಲ್ಲಿ", "ತೋರಿಸಿ", "ಹೇಳಿ", "ಇದೆಯಾ",
)


def _has(text: str, words: tuple[str, ...]) -> bool:
    import re

    low = text.lower()
    return any((re.search(w, low) if w.startswith("\\b") else w in low) for w in words)


_SMALL_TALK = ("how are you", "how r u", "ఎలా ఉన్నారు", "బాగున్నారా", "कैसे हैं", "कैसी हैं", "कैसा है", "ಹೇಗಿದ್ದೀರಿ", "ಚೆನ್ನಾಗಿದ್ದೀರಾ")
_ASKS = (
    r"\b(how (?:many|much|long|far|soon)|what|which|who|when|where)\b",
    "ఎంత", "ఎన్ని", "ఏమి", "ఏంటి", "ఎవరు", "ఎప్పుడు", "ఎక్కడ", "ఏది",
    "कितने", "कितना", "क्या", "कौन", "कब", "कहाँ",
    "ಎಷ್ಟು", "ಏನು", "ಯಾರು", "ಯಾವಾಗ", "ಎಲ್ಲಿ",
)


def situation(said: str) -> str | None:
    """The filler group for what the owner just said: ACK (a request to do something), LOOK (a question), or None (the neutral line). Pure words, no model call. Small talk ("how are you") is None; a question
    that asks for a fact ("who called yesterday?") is LOOK even when it names an action ("who called"); otherwise an action word makes it a request, and a bare question or "show/tell/check" a look."""
    if _has(said, _SMALL_TALK):
        return None
    asks = said.rstrip().endswith(("?", "？")) and _has(said, _ASKS)
    if asks:
        return LOOK
    if _has(said, _ACK_WORDS[1:] if told_not_to(said) else _ACK_WORDS):   # ("call मत करना" asks for nothing to be done)
        return ACK
    if said.rstrip().endswith(("?", "？")) or _has(said, _LOOK_WORDS):
        return LOOK
    return None


def group_lines(language: str, group: str) -> tuple[str, ...]:
    """The lines of a situation group in a language; empty for a language that has none (it keeps its old lines)."""
    return GROUP_LINES.get(language, {}).get(group, ())


class FillerBank:
    """Pre-rendered filler audio per (language, voice)."""

    def __init__(self, seed: int | None = None) -> None:
        self._audio: dict[tuple[str, str], dict[str, bytes]] = {}
        self._groups: dict[tuple[str, str], dict[str, str]] = {}   # line -> its situation group; a line that is not here belongs to no group (the neutral lines, and everything the phone says)
        self._last: dict[tuple[str, str], str] = {}
        self._rng = random.Random(seed)  # noqa: S311  (which filler to say is not a secret)

    async def prepare(self, language: str, voice: str, render: Callable[[str], Awaitable[bytes]]) -> int:
        """Render the set once (before the call); returns how many characters were spoken, for the usage log."""
        done: dict[str, bytes] = {}
        chars = 0
        for text in FILLERS.get(language, FILLERS["en"]):
            done[text] = loudness.normalise_clip(await render(text))
            chars += len(text)
        self._audio[(language, voice)] = done
        return chars

    def pick(self, language: str, voice: str, allow: Callable[[str], bool] | None = None, group: str | None = None) -> tuple[str, bytes] | None:
        """A filler to say now (never the one said last), or None when none was prepared. `allow`: which of the prepared lines may be said. `group`: the situation (live talk only): the lines of that group when the
        voice has any, else the neutral ones. Without a group (the phone) only the neutral lines are ever said, so the lines added for the live talk change nothing on a call."""
        bank = self._audio.get((language, voice))
        if not bank:
            return None
        tagged = self._groups.get((language, voice), {})
        lines = [t for t in bank if (allow is None or allow(t)) and tagged.get(t) == group]
        if not lines and group is not None:
            lines = [t for t in bank if (allow is None or allow(t)) and t not in tagged]   # this voice has no line for the situation yet: the neutral ones
        if not lines:
            return None
        last = self._last.get((language, voice))
        options = [t for t in lines if t != last] or lines
        choice = self._rng.choice(options)
        self._last[(language, voice)] = choice
        return choice, bank[choice]

    @classmethod
    def from_disk(cls, directory: Path = BANK_DIR, seed: int | None = None) -> FillerBank:
        """The bank rendered by scripts/voice_filler_bank.py: index.json maps a catalogue voice id to its language and lines, each line to a raw 16-bit 24 kHz mono PCM file. A missing folder is an empty bank (no filler is said)."""
        bank = cls(seed)
        index = directory / "index.json"
        if not index.is_file():
            return bank
        data = json.loads(index.read_text(encoding="utf-8"))
        for voice_id, entry in data.items():
            # a stored clip does not pass the levelling of live speech: it gets the same level here (30 Nov 2026: one voice's fillers were about 16 dB quieter than another's)
            audio = {line["text"]: loudness.normalise_clip((directory / line["file"]).read_bytes()) for line in entry["lines"] if (directory / line["file"]).is_file()}
            if audio:
                bank._audio[(entry["language"], voice_id)] = audio
                tagged = {line["text"]: line["group"] for line in entry["lines"] if line.get("group") and line["text"] in audio}
                if tagged:
                    bank._groups[(entry["language"], voice_id)] = tagged
        return bank
