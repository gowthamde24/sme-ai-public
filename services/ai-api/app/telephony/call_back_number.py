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
  and only for a business that chose it): a caller who asks for photos becomes a contact and a lead, because the message needs one (call_samples.py, migration 20261231998826)."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable, Mapping
from typing import Any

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


class NumberKeeper:
    """Keeps or removes the number of ONE call. `number` is None when the call hid it. `keys` makes the keyed one-way scramble of the number (the do-not-call list's own), only so a row can say that the number is on
    that list; the number itself is never logged."""

    def __init__(self, store: Any, tenant_id: uuid.UUID, number: str | None, keys: Callable[[str], dict[str, Any] | None] | None = None) -> None:
        self._store, self._tenant, self._number, self._keys = store, tenant_id, number, keys

    @property
    def known(self) -> bool:
        return self._number is not None

    def keep(self, call_id: uuid.UUID) -> bool:
        if self._number is None:
            log.info("call_back_number kept=no why=hidden")
            return False
        try:
            kept = bool(self._store.keep_call_back_number(self._tenant, call_id, self._number, self._keys(self._number) if self._keys is not None else None))
        except Exception as exc:  # noqa: BLE001 - never breaks the call; only the class is logged
            log.error("call_back_number kept=no why=%s", exc.__class__.__name__)
            return False
        log.info("call_back_number kept=%s", "yes" if kept else "no")
        return kept

    def clear(self, call_id: uuid.UUID) -> None:
        try:
            self._store.clear_call_back_number(self._tenant, call_id)
        except Exception as exc:  # noqa: BLE001
            log.error("call_back_number clear_failed why=%s", exc.__class__.__name__)
