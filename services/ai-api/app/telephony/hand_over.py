"""An incoming caller who asks for a person is connected to the owner's own phone (CALL_HAND_OVER, off; 26 Dec 2026). The shop chooses it, types the number and sets the hours; without that, or outside the hours, it is as before:
the fixed "somebody will call you back", and a to-do.

What VoiceLink documents (reports/voicelink-docs/websocket-events.txt): the message `{"event":"transfer","target":"<mobile number>"}`. It documents no answer to it: not whether the phone rang, was busy or was picked up, nor when our
socket closes. So the to-do is ALWAYS kept, the caller is told that we try, and when our socket is still open after BACK_AFTER_S the assistant says it did not work. What the provider does send after the request is logged by
event name and time. After the request nothing of the caller's sound is listened to any more: it may already be a talk between two people."""

# ruff: noqa: E501

from __future__ import annotations

import re
import time
from collections.abc import Callable
from datetime import datetime
from typing import Any

from app.telephony.gate import IST

BACK_AFTER_S = 30.0
AGAIN_AFTER_S = 120.0   # a phone gets one caller in this time: a phone that forwards what it does not answer to the assistant would send the same caller round and round
INDIAN_MOBILE = re.compile(r"\+91[6-9][0-9]{9}")

# said before the transfer is requested, and only then (te, hi, kn: drafts, no native review yet)
TRYING = {
    "en": "One moment, I'm trying to connect you. If nobody picks up, we will call you back.",
    "te": "ఒక్క నిమిషం అండీ, మీ కాల్ కనెక్ట్ చేయడానికి ట్రై చేస్తున్నాం. ఎవరూ ఎత్తకపోతే, మేమే మీకు తిరిగి కాల్ చేస్తాం.",
    "hi": "एक मिनट जी, हम आपकी call connect करने की कोशिश कर रहे हैं। अगर किसी ने नहीं उठाया, तो हम आपको वापस call करेंगे।",
    "kn": "ಒಂದು ನಿಮಿಷ ರೀ, ನಿಮ್ಮ ಕಾಲ್ ಕನೆಕ್ಟ್ ಮಾಡೋಕೆ ಟ್ರೈ ಮಾಡ್ತಿದ್ದೀವಿ. ಯಾರೂ ಎತ್ತದಿದ್ದರೆ, ನಾವೇ ನಿಮಗೆ ಮತ್ತೆ ಕಾಲ್ ಮಾಡ್ತೀವಿ.",
}
# the same for a caller whose number is hidden: nobody could call back
TRYING_NO_NUMBER = {
    "en": "One moment, I'm trying to connect you. If nobody picks up, please call again later.",
    "te": "ఒక్క నిమిషం అండీ, మీ కాల్ కనెక్ట్ చేయడానికి ట్రై చేస్తున్నాం. ఎవరూ ఎత్తకపోతే, తర్వాత మళ్ళీ కాల్ చేయండి.",
    "hi": "एक मिनट जी, हम आपकी call connect करने की कोशिश कर रहे हैं। अगर किसी ने नहीं उठाया, तो बाद में फिर से call कीजिए।",
    "kn": "ಒಂದು ನಿಮಿಷ ರೀ, ನಿಮ್ಮ ಕಾಲ್ ಕನೆಕ್ಟ್ ಮಾಡೋಕೆ ಟ್ರೈ ಮಾಡ್ತಿದ್ದೀವಿ. ಯಾರೂ ಎತ್ತದಿದ್ದರೆ, ಆಮೇಲೆ ಮತ್ತೆ ಕಾಲ್ ಮಾಡಿ.",
}
NOT_CONNECTED = {
    "en": "Sorry, I could not connect you. We will call you back. Thank you.",
    "te": "సారీ అండీ, కాల్ కనెక్ట్ అవ్వలేదు. మేమే మీకు తిరిగి కాల్ చేస్తాం. Thank you.",
    "hi": "माफ़ कीजिए जी, call connect नहीं हो पाई। हम आपको वापस call करेंगे। Thank you.",
    "kn": "ಸಾರಿ ರೀ, ಕಾಲ್ ಕನೆಕ್ಟ್ ಆಗಲಿಲ್ಲ. ನಾವೇ ನಿಮಗೆ ಮತ್ತೆ ಕಾಲ್ ಮಾಡ್ತೀವಿ. Thank you.",
}
NOT_CONNECTED_NO_NUMBER = {
    "en": "Sorry, I could not connect you. Please call again later. Thank you.",
    "te": "సారీ అండీ, కాల్ కనెక్ట్ అవ్వలేదు. తర్వాత మళ్ళీ కాల్ చేయండి. Thank you.",
    "hi": "माफ़ कीजिए जी, call connect नहीं हो पाई। बाद में फिर से call कीजिए। Thank you.",
    "kn": "ಸಾರಿ ರೀ, ಕಾಲ್ ಕನೆಕ್ಟ್ ಆಗಲಿಲ್ಲ. ಆಮೇಲೆ ಮತ್ತೆ ಕಾಲ್ ಮಾಡಿ. Thank you.",
}


def _say(lines: dict[str, str], language: str) -> str:
    return lines.get(language, lines["en"])


def trying(language: str, *, no_number: bool) -> str:
    return _say(TRYING_NO_NUMBER if no_number else TRYING, language)


def not_connected(language: str, *, no_number: bool) -> str:
    return _say(NOT_CONNECTED_NO_NUMBER if no_number else NOT_CONNECTED, language)


class Recent:
    """The phones a caller was sent to in the last AGAIN_AFTER_S. By the phone, not by the line that was called: a shop with two numbers may have its phone forward to the other one. The API runs as one instance, so this process
    is enough (as in closed_line.py). Used from the event loop only; a number is forgotten after that time and never logged."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock, self._at = clock, dict[str, float]()

    def take(self, phone: str) -> bool:
        now = self._clock()
        self._at = {p: at for p, at in self._at.items() if now - at < AGAIN_AFTER_S}
        if phone in self._at:
            return False
        self._at[phone] = now
        return True


RECENT = Recent()


def target(setting: Any, now: datetime, *, caller: str | None, line: str | None) -> str | None:
    """The phone to connect this caller to now, or None: the call back as before. `setting` is the shop's own row; a number from anywhere else (the caller, the model) never gets here."""
    if not isinstance(setting, dict) or setting.get("enabled") is not True:
        return None
    number, days, start, end = (setting.get(k) for k in ("phone", "days", "from_minute", "to_minute"))
    if not isinstance(number, str) or not INDIAN_MOBILE.fullmatch(number) or number in (caller, line):
        return None
    if not isinstance(days, list) or not isinstance(start, int) or not isinstance(end, int):
        return None
    local = now.astimezone(IST)
    return number if local.isoweekday() in days and start <= local.hour * 60 + local.minute < end else None
