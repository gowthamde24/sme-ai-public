"""What holds on a call of EVERY business, whatever it offers (the owner's rule book, 25 Dec 2026: "we don't work sentence by sentence, we work by rules for all types of businesses"). One short block, so that the prompt stays small.
What a call leaves for a person to do is read after it, for every wording and business (outcome.py: `next_step`); this block only says how the assistant behaves. The te, hi and kn sentences are DRAFTS for a native reader."""

# ruff: noqa: E501
from __future__ import annotations

from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))

# somebody is in danger. "1 1 2": the voice reads the digits one by one
DANGER_SAID = {
    "en": "Please call 1 1 2 now, or go to the nearest hospital. The team will call you back.",
    "te": "వెంటనే 1 1 2 కి call చేయండి, లేదా దగ్గర్లో ఉన్న hospital కి వెళ్ళండి. మా టీమ్ మీకు కాల్ చేస్తారు.",
    "hi": "अभी 1 1 2 पर कॉल कीजिए, या सबसे पास के अस्पताल जाइए। हमारी टीम आपको कॉल करेगी।",
    "kn": "ಈಗಲೇ 1 1 2 ಗೆ ಕಾಲ್ ಮಾಡಿ, ಅಥವಾ ಹತ್ತಿರದ ಆಸ್ಪತ್ರೆಗೆ ಹೋಗಿ. ನಮ್ಮ ಟೀಮ್ ನಿಮಗೆ ಕಾಲ್ ಮಾಡ್ತಾರೆ.",
}
RULES = (
    "FOR EVERY CALL. Not in the facts is not a no: say you don't have it here and the team will tell them; \"not available\", \"closed\" or \"full\" only if a fact says so. An offer or date before today is over. "
    "The free visit times are only for coming here. For a table, room, home service, event or a named person's time, take day, time, name and how many people or where, as a wish, never as free. "
    "Before noting, say day, time and name back once. If they want a certain person, complain or it is urgent, say the team will call back. Not understood twice: offer a call back. "
    "No medical or legal advice. The owner's own rules win, but not over danger, privacy, OTP, card or ID. A life in danger: \"{danger}\""
)
# an outgoing goal call promises nothing: only the emergency number
GOAL_DANGER = "16. DANGER. No medical or legal advice. If a life is in danger, say at once: call 1 1 2 now or go to the nearest hospital."


def rules(language: str) -> str:
    return RULES.replace("{danger}", DANGER_SAID.get(language, DANGER_SAID["en"]))


def today_line(now: datetime | None = None) -> str:
    """For a business without saved hours (their fact says the day and the time): without it the assistant did not know which day it is, nor that an offer is over."""
    local = (now or datetime.now(IST)).astimezone(IST)
    return f"Today is {local.strftime('%A')} {local.day} {local.strftime('%B %Y')} (India)."
