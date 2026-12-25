"""One polite sentence for a caller whose call we do not take because the business paused its assistant (or its number is not active yet, or its balance is used up) (26 Dec 2026). Until then the caller heard silence and the
line dropped. Spoken live by the business's own call voice, with its name and without a reason; nobody is listened to, nothing is promised, no call row is written, so nothing is charged to the business.

It must never take the place of a real call or run up money: only a few of these at once, only while there is room beside the live calls, and only so many a minute and a day for one number (the voice's allowance is shared by all businesses). Above that, and whenever the voice does not
start in time, the call is ended without a word, as before."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from collections.abc import AsyncGenerator, AsyncIterator, Callable
from contextlib import aclosing, suppress
from typing import Any

from app.voice.budget import Hold

log = logging.getLogger("app.telephony.closed_line")
REASONS = frozenset({"inbound_off", "workspace_paused", "billing_blocked"})
SAID = {
    "en": "Hello, this is {shop}. We can't take your call right now. Please call again later.",
    "te": "నమస్తే అండీ, ఇది {shop}. ఇప్పుడు మీ కాల్ తీసుకోలేకపోతున్నాం. తర్వాత మళ్ళీ కాల్ చేయండి.",   # draft, no native review yet
    "hi": "नमस्ते जी, यह {shop} है। अभी हम आपका call नहीं ले पा रहे हैं। कृपया बाद में फिर से call कीजिए।",   # draft
    "kn": "ನಮಸ್ಕಾರ ರೀ, ಇದು {shop}. ಈಗ ನಿಮ್ಮ ಕಾಲ್ ತೆಗೆದುಕೊಳ್ಳೋಕೆ ಆಗ್ತಿಲ್ಲ. ದಯವಿಟ್ಟು ಆಮೇಲೆ ಮತ್ತೆ ಕಾಲ್ ಮಾಡಿ.",   # draft
}
AT_ONCE = 2            # such sentences at the same time, over all businesses
PER_MINUTE = 6         # and for one of our numbers
PER_DAY = 200          # and for one of our numbers in 24 hours, so that nobody can use up the shared voice allowance by calling a paused shop
DAY_S = 86_400.0
VOICE_WAIT_S = 4.0     # the voice has this long to start, and to go on
WHOLE_S = 20.0


def sentence(language: str, shop: str) -> str:
    return SAID.get(language, SAID["en"]).format(shop=shop)


class Cap:
    """The API runs as one instance, so a count in this process is enough. Used from the event loop only."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock, self._at, self._now = clock, dict[str, deque[float]](), 0
        self._day: dict[str, tuple[float, int]] = {}   # number: when its 24 hours began, sentences since

    def take(self, line: str, live: int, limit: int) -> bool:
        """`live` calls are on, `limit` is the most there may be: one place always stays free for a real call."""
        now = self._clock()
        for key in [k for k, times in self._at.items() if now - times[-1] >= 60.0]:
            del self._at[key]
        for key in [k for k, (began, _) in self._day.items() if now - began >= DAY_S]:
            del self._day[key]
        times = self._at.get(line, deque())
        while times and now - times[0] >= 60.0:
            times.popleft()
        began, said = self._day.get(line, (now, 0))
        if self._now >= AT_ONCE or live + self._now + 1 >= limit or len(times) >= PER_MINUTE or said >= PER_DAY:
            return False
        times.append(now)
        self._at[line] = times
        self._day[line] = (began, said + 1)
        self._now += 1
        return True

    def give_back(self) -> None:
        self._now -= 1


CAP = Cap()


async def _pieces(audio: AsyncIterator[bytes]) -> AsyncGenerator[bytes]:
    try:
        while True:
            try:
                pcm = await asyncio.wait_for(anext(audio), VOICE_WAIT_S)
            except StopAsyncIteration:
                return
            yield pcm
    finally:
        with suppress(Exception):
            await audio.aclose()   # type: ignore[attr-defined]


async def say(line: Any, tts: Any, text: str, language: str, budget: Any) -> bool:
    """Speaks it. True when something was heard; a voice that does not start, stops or has no allowance is False, never an error."""
    hold: Hold | None = None
    heard = False
    try:
        async with asyncio.timeout(WHOLE_S):
            if budget is not None:   # our own cap on the voice's characters: the same one as a call's, for this one sentence
                got: Hold = await asyncio.wait_for(asyncio.to_thread(budget.reserve, 2 * len(text), "call"), VOICE_WAIT_S)
                hold = got
                getattr(tts, "set_primary_budget", lambda _: None)(got.granted)
            async with aclosing(_pieces(aiter(tts.stream(text, language)))) as pieces:
                async for pcm in pieces:
                    if line.end_how is not None:   # the caller hung up
                        break
                    await line.send_bytes(pcm)
                    heard = True
    except Exception as exc:  # noqa: BLE001 - only the class is logged
        log.warning("closed_line voice_failed %s", exc.__class__.__name__)
    if hold is not None:
        with suppress(Exception):
            await asyncio.to_thread(budget.release, hold, int(getattr(tts, "primary_chars", 0) or 0))
    return heard
