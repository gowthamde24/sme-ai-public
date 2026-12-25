"""May the shop send the details of the visit on WhatsApp? One question on the call (VISIT_CONFIRM_WHATSAPP, 25 Dec 2026; docs/contracts/appointments.md "The confirmation on WhatsApp").

Asked only AFTER a visit time was agreed, once, in the caller's language, and only when the database says that a message could really go to THIS caller (WhatsApp connected, automatic sending on, the business's setting on, an
approved first message, a mobile number, no stop) and that there is something to ask: a caller who has written to the business on WhatsApp is never asked, their message simply comes. The visit is booked after the call, so
the call never says that a message was sent. What the caller answered is read here by code from the call's own lines: a plain yes is their permission (captured.whatsapp = "agreed"); another number is a to-do for
the business and nothing is sent. Without the switch nothing of this exists: the instructions and the record are those of before."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import logging
import re
import uuid
from collections.abc import Callable, Sequence
from typing import Any

from app.telephony import photo_claims, triggers

log = logging.getLogger("app.telephony.visit_message")

OTHER_NUMBER = "other_number"

ASK = {
    "en": "Shall we send you the visit details on WhatsApp?",
    "te": "మీ విజిట్ డీటెయిల్స్ WhatsApp లో పంపమంటారా?",
    "hi": "क्या विज़िट की डिटेल्स आपको WhatsApp पर भेज दें?",
    "kn": "ನಿಮ್ಮ ವಿಸಿಟ್ ಡೀಟೇಲ್ಸ್ ಅನ್ನು WhatsApp ನಲ್ಲಿ ಕಳಿಸಲಾ?",
}
YES = {
    "en": "Then the details come there once the visit is confirmed.",
    "te": "అయితే విజిట్ కన్ఫర్మ్ అయ్యాక డీటెయిల్స్ అక్కడే వస్తాయి.",
    "hi": "तो विज़िट कन्फ़र्म होने पर डिटेल्स वहीं आ जाएँगी।",
    "kn": "ಹಾಗಾದ್ರೆ ವಿಸಿಟ್ ಕನ್ಫರ್ಮ್ ಆದ ಮೇಲೆ ಡೀಟೇಲ್ಸ್ ಅಲ್ಲೇ ಬರುತ್ತೆ.",
}
OTHER = {
    "en": "The team will see that you want it on another number.",
    "te": "మీకు వేరే నంబర్‌కి కావాలని టీమ్‌కి తెలుస్తుంది.",
    "hi": "टीम को पता चल जाएगा कि आपको दूसरे नंबर पर चाहिए।",
    "kn": "ನಿಮಗೆ ಬೇರೆ ನಂಬರ್‌ಗೆ ಬೇಕು ಅಂತ ಟೀಮ್‌ಗೆ ಗೊತ್ತಾಗುತ್ತೆ.",
}

_WHATSAPP = re.compile(r"whats\s*app|వాట్సాప్|వాట్సప్|వాట్సాప|व्हाट्स\s*ए?ऐ?प|वॉट्स\s*ए?ऐ?प|वाट्स\s*ए?ऐ?प|ವಾಟ್ಸ್?‌?\s*[ಆಾ]?ಪ್", re.IGNORECASE)
_OTHER_NUMBER = re.compile(
    r"\b(?:another|other|different|new|second|husband'?s?|wife'?s?|son'?s?|daughter'?s?|brother'?s?|sister'?s?)\s+(?:mobile\s+|phone\s+|whats\s*app\s+)?(?:number|phone|mobile)\b|\bnot\s+(?:this|on\s+this)\s+(?:number|one)\b"
    r"|(?:వేరే|ఇంకో|మరో|వేరొక|ఇంకొక)\s*(?:ఫోన్\s*|వాట్సాప్\s*)?(?:నంబర్|నెంబర్|number)|ఈ\s*(?:నంబర్|నెంబర్|number)\S*\s*(?:కాదు|వద్దు)"
    r"|(?:दूसरे|दूसरा|अलग|और\s+एक)\s*(?:फ़ोन\s*|फोन\s*|मोबाइल\s*)?(?:नंबर|नम्बर|number)|इस\s*(?:नंबर|नम्बर|number)\s*पर\s*(?:नहीं|मत)"
    r"|(?:ಬೇರೆ|ಇನ್ನೊಂದು|ಮತ್ತೊಂದು)\s*(?:ಫೋನ್\s*)?(?:ನಂಬರ್|number)|ಈ\s*(?:ನಂಬರ್|number)\S*\s*(?:ಅಲ್ಲ|ಬೇಡ)",
    re.IGNORECASE,
)
_DIGITS = re.compile(r"(?:\d[\s\-]?){6,}")


def rule(language: str) -> str:
    words = language if language in ASK else "en"
    said = "" if language in ASK else " in the caller's language"
    return (
        "THE DETAILS ON WHATSAPP. Only AFTER the caller agreed to one free visit day and time, and only once in the call, ask"
        f'{said}: "{ASK[words]}" Never ask it before that, never when they are upset or in a hurry, and never again. '
        f'If they say yes, say once: "{YES[words]}" Never say that a message was sent, is coming now, or when it comes. If they say no, go on without it. '
        f'If they want it on another number, do not take the number: say "{OTHER[words]}" and promise nothing about it.'
    )


def answer(transcript: Sequence[dict[str, Any]]) -> str | None:
    """What the caller said to that question: "agreed", "other_number", or None (never asked, no, or not a plain yes)."""
    found: str | None = None
    asked = False
    for line in transcript:
        text = str(line.get("text") or "")
        if line.get("who") == "assistant":
            if "?" in text:   # another question of ours in between takes the yes away from this one
                asked = _WHATSAPP.search(text) is not None and not photo_claims.names_photos(text)   # ("shall I send photos on WhatsApp?" is the other question, call_samples.py)
            continue
        if line.get("who") != "caller" or not asked or not text.strip():
            continue
        if _OTHER_NUMBER.search(text) or _DIGITS.search(text):
            found = OTHER_NUMBER
        elif triggers.bare_yes(text):
            found = "agreed" if found != OTHER_NUMBER else found
        asked = False
    return found


class VisitMessage:
    """One call. `store.visit_confirmation_ask` is the phone server's database door (InboundStore)."""

    def __init__(self, store: Any, tenant_id: uuid.UUID, phone: str, keys: Callable[[str], tuple[dict[str, Any], dict[str, Any]] | None]) -> None:
        self._store, self._tenant, self._phone, self._keys = store, tenant_id, phone, keys
        self.ask = False   # the question may be asked, and that is known
        self._reading: asyncio.Future[None] | None = None

    def wrap(self, system_for: Callable[[str], str]) -> Callable[[str], str]:
        return lambda language: system_for(language) + ("\n\n" + rule(language) if self.ask else "")

    def begin(self, refresh: Callable[[], None]) -> None:
        """Asks the database beside the greeting: no word waits for it. When the answer is yes the instructions are made again (`refresh`)."""
        self._reading = asyncio.ensure_future(self._read(refresh))

    async def _read(self, refresh: Callable[[], None]) -> None:
        try:
            made = self._keys(self._phone)
            if made is None:
                return
            got = await asyncio.to_thread(self._store.visit_confirmation_ask, self._tenant, self._phone, made[0], made[1])
            self.ask = got.get("ask") is True
            log.info("visit_message ask=%s why=%s", "yes" if self.ask else "no", re.sub(r"[^a-z_]", "", str(got.get("reason") or ""))[:40])
            if self.ask:
                refresh()
        except Exception as exc:  # noqa: BLE001 - not readable (an older database too): the call is as before; only the class is logged, never the number
            log.warning("visit_message not_read why=%s", exc.__class__.__name__)

    async def loaded(self) -> None:
        if self._reading is not None:
            await self._reading

    def close(self) -> None:
        if self._reading is not None and not self._reading.done():
            self._reading.cancel()

    def note(self, captured: dict[str, Any], transcript: Sequence[dict[str, Any]], do_not_call: bool) -> dict[str, Any]:
        """The caller's answer in the call's record; another number is also a to-do."""
        if not self.ask or do_not_call:
            return captured
        said = answer(transcript)
        if said is None:
            return captured
        out = {**captured, "whatsapp": said}
        if said == OTHER_NUMBER:
            out["follow_up"] = captured.get("follow_up") or "question"
        return out
