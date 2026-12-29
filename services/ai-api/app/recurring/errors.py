"""The recurring reminders' dedicated refusals (job: recurring reminders, 9 Dec 2026). They reuse the SQLSTATEs of the campaigns (SM801 not in a state that allows this, SM803 not ready with a CLOSED `detail` word the
database function chose itself). Each carries NO text from the data layer: the routes map it to a fixed sentence."""

# ruff: noqa: E501

from __future__ import annotations

from app.tenancy.repository import RepositoryError

# what can stand between a rule and its creation (recurring_reminder_save), one fixed sentence each
NOT_READY_TEXT: dict[str, str] = {
    "no_template": "A WhatsApp reminder needs an approved reminder template.",
    "template_not_approved": "The WhatsApp template has not been approved yet.",
    "template_language": "The template is in another language than the reminder.",
    "template_purpose": "The template is not a reminder template.",
    "text_not_template": "A WhatsApp template has no place for your own message: the words must be the approved template's words.",
    "bad_field": "The text uses a field that does not exist. Use only name, due_date, reference and business.",
    "amount_not_allowed": "A repeating reminder carries no amount. Use a payment or fee campaign for money.",
    "link_not_allowed": "The text may not hold a link.",
    "line_break": "The text must be one line.",
    "text_words": "The text has a money, promise or complaint word. A repeating reminder may not.",
    "step_in_quiet_hours": "A step is at a time inside this business's quiet hours.",
    "contact_missing_reference": "The text uses a reference, but someone on the list has none.",
}


class ReminderStateError(RepositoryError):
    """SM801: the reminder is not in a state that allows this."""


class ReminderNotReadyError(RepositoryError):
    """SM803: something stands in the way of making this reminder: detail names the first thing."""

    carries_detail = True
    detail: str | None = None
