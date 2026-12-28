"""The caller's number, kept ONLY when an incoming call raised a to-do somebody has to call back (1 Dec 2026; docs/contracts/caller-number.md; the owner said yes to reports/proposal-caller-number.md).

Until now an incoming call kept the last three digits of the number and nothing else, so "the team will call you back" opened an item with no number to call. Now the full number goes into a table of its own
(migration 20261231995200) at the moment a to-do is raised, and nowhere else: not on the call, not in a log, not in a webhook, not in what a model reads. This file is the only place in the application that
holds the number while a call is on; it is passed in as a value that is never printed (CallPlan keeps it out of its repr).

* A to-do is: the caller asked for a person (a key press or words), a follow-up the assistant promised ("the team will call you / confirm / find out and tell you"), a visit time the caller agreed to, or a visit
  the caller asked for in their own words (a day or a time said as free text; 22 Dec 2026).
* Not kept: a call that raised nothing; a caller who said "do not call me again" (anything kept during the call is removed); a call whose number was hidden by a forward or not shown (nothing to keep: the assistant
  then promises no call-back and says "call us again or send a WhatsApp message").
* Never matched to a contact, never a lead, by itself: an incoming call is not permission to market. The one exception (22 Dec 2026, migration 20261231998690): a person's own press of "Book this visit" on
  the call makes (or finds) the contact and the lead and saves the visit; nothing is automatic, nothing is sent to the caller, no consent is recorded. A second one since 25 Dec 2026 (CALL_SAMPLES, off by default,
  and only for a business that chose it): a caller who asks for photos becomes a contact and a lead, because the message needs one (call_samples.py, migration 20261231998826).
* HUNG_UP_CALL_BACK (25 Dec 2026, off by default, migration 20261231998838): a caller who hung up before they were helped, or whom we could not take, is kept too, so that a PERSON of the business can call back:
  7 days or until done, one entry per number, gone by itself when the same number calls again and is helped. Never a number that is on the do-not-call list or marked "Not a customer". Nothing here dials."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Literal

log = logging.getLogger("app.telephony.call_back_number")

# What is said when there is NO number to call back (a hidden or withheld number): drafts, no native speaker has read the lines other than English.
NO_NUMBER_HANDOVER = {
    "en": "Sorry, I can't see your number on this call. Please call us again, or send us a WhatsApp message. Thank you!",
    "te": "సారీ అండీ, ఈ call లో మీ number నాకు కనిపించడం లేదు. మళ్ళీ call చేయండి, లేదా WhatsApp లో message పెట్టండి. Thank you!",
    "hi": "माफ़ कीजिए, इस कॉल पर मुझे आपका नंबर नहीं दिख रहा। कृपया दोबारा कॉल करें, या WhatsApp पर message भेजें। Thank you!",
    "kn": "ಕ್ಷಮಿಸಿ, ಈ ಕಾಲ್ ನಲ್ಲಿ ನಿಮ್ಮ ನಂಬರ್ ನನಗೆ ಕಾಣ್ತಿಲ್ಲ. ಮತ್ತೆ ಕಾಲ್ ಮಾಡಿ, ಅಥವಾ WhatsApp ನಲ್ಲಿ message ಕಳಿಸಿ. Thank you!",
    "ta": "மன்னிக்கவும், இந்த கால்ல உங்க நம்பர் எனக்கு தெரியலை. மறுபடி கால் பண்ணுங்க, இல்ல WhatsApp ல message அனுப்புங்க. Thank you!",
    "ml": "ക്ഷമിക്കണം, ഈ കോളിൽ നിങ്ങളുടെ നമ്പർ എനിക്ക് കാണുന്നില്ല. വീണ്ടും വിളിക്കൂ, അല്ലെങ്കിൽ WhatsApp ൽ message അയക്കൂ. Thank you!",
    "mr": "माफ करा, या कॉलवर मला तुमचा नंबर दिसत नाही. कृपया पुन्हा कॉल करा, किंवा WhatsApp वर message पाठवा. Thank you!",
}
# the instruction the model gets on such a call (English: the model reads English instructions best)
NO_NUMBER_RULE = (
    "YOU DO NOT HAVE THIS CALLER'S NUMBER (it is hidden or not shown). So nobody can call them back: never say that anyone will call, call back, confirm by phone, or find out and tell them, also not about a visit on a later date. "
    "If you cannot help with something, say plainly that you do not have it here, and that they can call again or send a WhatsApp message."
)


def owes_a_call_back(captured: Mapping[str, Any] | None, *, handover: bool, do_not_call: bool) -> bool:
    """Did the call raise a to-do that somebody has to call back: asked for a person, a follow-up promised or asked for, or a visit time agreed to."""
    if do_not_call:
        return False
    data = captured or {}
    return bool(handover or data.get("follow_up") in ("asked_to_be_called", "question") or data.get("visit_at") or visit_asked_in_words(data))


def visit_asked_in_words(captured: Mapping[str, Any] | None) -> bool:
    """The caller asked for a visit in their own words (captured `visit_day` or `visit_time`, free text) without a clear time: a person books it later (POST /calls/{id}/book-visit), so the number is kept too
    (22 Dec 2026)."""
    data = captured or {}
    return any(isinstance(data.get(k), str) and data.get(k, "").strip() for k in ("visit_day", "visit_time"))


EARLY_S = 10.0   # a caller who hangs up within this many seconds was not helped, whatever was said


def was_helped(transcript: Sequence[Mapping[str, Any]]) -> bool:
    """Did anybody (the assistant, or a person who took the call over) answer something the caller said?"""
    heard = False
    for line in transcript:
        if not str(line.get("text") or "").strip():
            continue
        if line.get("who") == "caller":
            heard = True
        elif heard:
            return True
    return False


def not_helped(end_reason: str | None, transcript: Sequence[Mapping[str, Any]], seconds: float) -> Literal["hung_up", "not_through"] | None:
    """Why this answered incoming call left the caller without help: they hung up within EARLY_S or before anything they said was answered, or the call broke on our side before that. None: not such a call."""
    if end_reason == "caller_hung_up" and (seconds < EARLY_S or not was_helped(transcript)):
        return "hung_up"
    if end_reason == "error" and not was_helped(transcript):
        return "not_through"
    return None


class NumberKeeper:
    """Keeps or removes the number of ONE call. `number` is None when the call hid it. `keys` makes the keyed one-way scramble of the number (the do-not-call list's own), only so a row can say that the number is on
    that list; the number itself is never logged."""

    def __init__(self, store: Any, tenant_id: uuid.UUID, number: str | None, keys: Callable[[str], dict[str, Any] | None] | None = None, *, hung_up_keys: Callable[[str], tuple[dict[str, Any], dict[str, Any]] | None] | None = None,
                 history_match: bool = False) -> None:
        self._store, self._tenant, self._number, self._keys = store, tenant_id, number, keys
        self._hung_up_keys = hung_up_keys   # HUNG_UP_CALL_BACK: the keys (and the older ones) the do-not-call list is asked with; None = the switch is off

        self._history_match = history_match   # CALL_HISTORY_MATCH

    @property
    def hung_up_on(self) -> bool:
        return self._hung_up_keys is not None

    @property
    def known(self) -> bool:
        return self._number is not None

    def keep(self, call_id: uuid.UUID) -> bool:
        if self._number is None:
            log.info("call_back_number kept=no why=hidden")
            return False
        for last in (False, True):   # once more when it fails: without the number a call back is lost, and "did they ask not to be called?" holds no call back
            try:
                kept = bool(self._store.keep_call_back_number(self._tenant, call_id, self._number, self._keys(self._number) if self._keys is not None else None))
                break
            except Exception as exc:  # noqa: BLE001 - never breaks the call; only the class is logged
                log.log(logging.ERROR if last else logging.WARNING, "call_back_number kept=no why=%s", exc.__class__.__name__)
                if last:
                    return False
        log.info("call_back_number kept=%s", "yes" if kept else "no")
        return kept

    def keep_not_helped(self, call_id: uuid.UUID, why: str, seconds: float = 0.0) -> bool:
        """The number of a caller nobody could help, for a person to call back (7 days). A number whose keys cannot be made is not kept: the do-not-call list could not be asked."""
        if self._number is None or self._hung_up_keys is None:
            return False
        try:
            made = self._hung_up_keys(self._number)
            kept = made is not None and bool(self._store.keep_hung_up(self._tenant, call_id, self._number, made[0], made[1], why, max(0, round(seconds))))
        except Exception as exc:  # noqa: BLE001 - never breaks the call; only the class is logged
            log.error("hung_up kept=no why=%s", exc.__class__.__name__)
            return False
        log.info("hung_up kept=%s", "yes" if kept else "no")
        return kept

    def helped(self) -> None:
        """This number called and was helped: an entry of an earlier call they hung up on is closed."""
        if self._number is None or self._hung_up_keys is None:
            return
        try:
            self._store.close_hung_up(self._tenant, self._number)
        except Exception as exc:  # noqa: BLE001
            log.error("hung_up close_failed why=%s", exc.__class__.__name__)

    def keep_missed(self, call_id: uuid.UUID) -> bool:
        """A call refused because every line was busy (refused_calls.py): with HUNG_UP_CALL_BACK it is an entry in "Needs you"; without it the number is kept as before."""
        return self.keep_not_helped(call_id, "not_through") if self.hung_up_on else self.keep(call_id)

    def match(self, call_id: uuid.UUID) -> None:
        """CALL_HISTORY_MATCH: the call goes into the history of the one saved contact with this number. The number is only compared; nothing of it is stored."""
        if self._number is None or not self._history_match:
            return
        try:
            tied = bool(self._store.match_person(self._tenant, call_id, self._number))
        except Exception as exc:  # noqa: BLE001 - never breaks the call; only the class is logged
            log.error("call_history matched=no why=%s", exc.__class__.__name__)
            return
        log.info("call_history matched=%s", "yes" if tied else "no")

    def clear(self, call_id: uuid.UUID) -> None:
        try:
            self._store.clear_call_back_number(self._tenant, call_id)
        except Exception as exc:  # noqa: BLE001
            log.error("call_back_number clear_failed why=%s", exc.__class__.__name__)
