"""Natural fillers while the model is still thinking (job natural-voice): when no reply audio is ready 600 ms after the caller finished, the assistant says a short "హా…" or "ఒక్క నిమిషం అండీ" in the SAME
voice, from a set rendered BEFORE the call (so it costs no latency and no characters during it). Never a beep. At most one filler per turn, and not the same one twice in a row.

Hindi, Kannada, Tamil and Malayalam lines are drafts for a native reader; the Telugu ones follow native-lines/te.md ("ఒక్క నిమిషం అండీ, check చేసి చెప్తాను" is the approved wording)."""

# ruff: noqa: E501

from __future__ import annotations

import json
import random
from collections.abc import Awaitable, Callable
from pathlib import Path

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
BROWSER_FILLER_AFTER_MS = 800   # the default of BROWSER_VOICE_FILLER_AFTER_MS (31 Oct 2026: a filler only when the wait is real; 15 Nov: 800, so a slow data turn is audible in under 1.5 s)


class FillerBank:
    """Pre-rendered filler audio per (language, voice)."""

    def __init__(self, seed: int | None = None) -> None:
        self._audio: dict[tuple[str, str], dict[str, bytes]] = {}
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

    def pick(self, language: str, voice: str, allow: Callable[[str], bool] | None = None) -> tuple[str, bytes] | None:
        """A filler to say now (never the one said last), or None when none was prepared. `allow`: which of the prepared lines may be said."""
        bank = self._audio.get((language, voice))
        if not bank:
            return None
        lines = [t for t in bank if allow is None or allow(t)]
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
        return bank
