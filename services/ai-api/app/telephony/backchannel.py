"""The assistant's small listening sounds while the caller talks ("hmm", "sarenandi", "achha", "okay"): sparse, short, never over the caller (owner and planner, 21 Nov 2026; reports/call-humanness-audit.md item 1).

Two pure parts, no network and no line:
  * `Planner`  decides WHEN, from the caller's voiced / quiet 20 ms frames: only after the caller has talked for MIN_TALK_MS, in a small pause (GAP_MS) of that same turn, at most one per MIN_SPACING_MS, never while we
               are speaking, never while a person has taken the call over, never when the live words look like a question. Pauses longer than TURN_END_MS end the caller's turn: the assistant's real answer is next.
  * `Clips`    keeps the few short clips (rendered once per call by the call's own voice, so the same voice and the same loudness) and hands them out in turn, never the same one twice in a row.
A clip is a few characters of speech, so its cost is a few paise a call, spent only on a real call (the opening-line rule of app/telephony/greeting_audio.py)."""

# ruff: noqa: E501

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

# (26 Dec 2026, the owner: "అవునండీ, సరేనండీ" all the time) a listening sound never says yes: the caller is telling something, nobody asked. That left two words in most languages.
# the words, per call language (drafts for a native read; short, spoken, no honorific that a tone could forbid)
WORDS: dict[str, tuple[str, ...]] = {
    "en": ("Hmm.", "Okay.", "I see."),
    "te": ("సరేనండీ.", "అలాగేనండీ."),   # (2 Dec 2026: full respectful words; a lone "ఆ." or "హా." was heard as a drawn-out "aaa", rude to an older person)
    "hi": ("हम्म.", "अच्छा."),
    "kn": ("ಹ್ಮ್.", "ಸರಿ."),
    "ta": ("ம்ம்.", "சரி."),
    "ml": ("ഉം.", "ശരി."),
    "mr": ("हम्म.", "बरं."),
}
FRAME_MS = 20
MIN_TALK_MS = 1500       # (was 2500: owner, 1 Dec 2026, heard none on real calls; people answer in short stretches) the caller has been talking this long (pauses up to GAP tolerance inside it do not break it)
GAP_MS = 320             # a pause this long, inside the turn, is the moment
TURN_END_MS = 1400       # a pause this long ends the turn: no sound, the answer is next
MIN_SPACING_MS = 20000   # at most one every 20 seconds of the caller's own talk, its small pauses included (26 Dec 2026; it was one every 5 seconds of the call)
QUESTION_MARKS = ("?", "？", "؟", "¿")


CASUAL_TE = ("ఆ.", "హా.", "సరే.")   # a business that chose the casual tone keeps the sounds a friend makes


def words_of(language: str, *, respectful: bool = True, title: str | None = None) -> tuple[str, ...]:
    if language == "te" and title and respectful:   # the business fixed the title for every caller: one of the two sounds carries it
        return (f"సరే {title}.", "అలాగేనండీ.")
    if language == "te" and not respectful:
        return CASUAL_TE
    return WORDS.get(language, WORDS["en"])


@dataclass
class Planner:
    """Fed every 20 ms frame of the caller's audio while we are NOT speaking; `feed` answers True when one listening sound may go now."""

    enabled: bool = True
    talk_ms: int = 0
    quiet_ms: int = 0
    since_last_ms: int = MIN_SPACING_MS   # the first one may come as soon as the caller has talked long enough
    fired_in_gap: bool = False

    def reset_turn(self) -> None:
        self.talk_ms = self.quiet_ms = 0
        self.fired_in_gap = False

    def feed(self, voiced: bool, *, speaking: bool, caller_text: str = "", taken_over: bool = False) -> bool:
        """One 20 ms frame. `speaking`: our own audio is playing (never a backchannel then, and the caller's run is not ours to read)."""
        if speaking or taken_over or not self.enabled:
            self.reset_turn()
            return False
        if voiced or self.talk_ms:   # only the caller's talk brings the next one nearer, not our replies and not the silence between turns
            self.since_last_ms = min(self.since_last_ms + FRAME_MS, 10 * MIN_SPACING_MS)
        if voiced:
            self.talk_ms += FRAME_MS
            self.quiet_ms = 0
            self.fired_in_gap = False
            return False
        self.quiet_ms += FRAME_MS
        if self.quiet_ms >= TURN_END_MS:
            self.reset_turn()
            return False
        if self.quiet_ms >= GAP_MS and not self.fired_in_gap and self.talk_ms >= MIN_TALK_MS and self.since_last_ms >= MIN_SPACING_MS:
            self.fired_in_gap = True   # one per pause, however long it lasts
            if caller_text.rstrip().endswith(QUESTION_MARKS):
                return False   # they are asking something: our answer is next, not a "hmm"
            self.since_last_ms = 0
            self.talk_ms = 0   # a new stretch of talking has to build up again
            return True
        return False


class Clips:
    """The call's few clips (24 kHz 16-bit mono PCM, what the voice speaks), handed out in turn; empty until `put` is called, and then `next()` is None while there are none (no clip, no sound: never a failed call)."""

    def __init__(self) -> None:
        self._clips: list[tuple[bytes, str]] = []
        self._at = 0
        self.last_word = ""   # what the clip handed out last says

    def put(self, pcm: bytes, word: str = "") -> None:
        if pcm and len(pcm) >= 640 and len(self._clips) < 6:
            self._clips.append((bytes(pcm), word))

    def __len__(self) -> int:
        return len(self._clips)

    def next(self) -> bytes | None:
        if not self._clips:
            return None
        clip, self.last_word = self._clips[self._at % len(self._clips)]
        self._at += 1
        return clip


async def render(clips: Clips, tts: Any, language: str, *, timeout_s: float = 8.0, respectful: bool = True, title: str | None = None) -> int:
    """Speak the few listening words once with the call's own voice (a SEPARATE voice object from the one that talks, so the two never share a turn) and keep the clips. Returns how many were kept; any failure keeps what there is (no clip, no sound)."""
    import asyncio
    import logging

    async def one(text: str) -> bytes:
        return b"".join([chunk async for chunk in tts.stream(text, language)])

    begin = getattr(tts, "begin_turn", None)
    try:
        if callable(begin):
            begin()
        for text in words_of(language, respectful=respectful, title=title):
            clips.put(await asyncio.wait_for(one(text), timeout_s), text)
    except Exception as exc:  # noqa: BLE001 - never a failed call because of a listening sound
        logging.getLogger("app.telephony.backchannel").info("backchannel_render_stopped %s", exc.__class__.__name__)
    logging.getLogger("app.telephony.backchannel").info("backchannel_ready clips=%d", len(clips))   # a call with 0 here had no listening sounds, and the log says so
    return len(clips)
