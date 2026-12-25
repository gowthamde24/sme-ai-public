"""Act, do not rehearse (owner, 14 Nov 2026): when the owner clearly tells the assistant to send a message to, or call, ONE person they named, THAT instruction is the approval. There is no card to say yes to:
the plan is approved at once and carried out, and the reply says exactly what happened ("Sent", "Calling now", or the one plain reason it could not go and the next step).

What counts as clear (all of it, in code): the owner NAMED one person (the plan's `consent.owner_named`, one contact), a message has the owner's own words in it (`message_text`) or it is a call, and nothing is
bigger than one person. Anything else stays a card. The same safeguards run as for a card: strict consent (the owner naming them is the consent), the outbox policy and its first-message rules, the
WhatsApp test fence (a number outside it is refused by the adapter, never sent), the sandbox list for a real call, the per-day limit. A message that the outbox holds for approval is approved here too: the
owner's words ARE the approval, and it is handed to the channel at once; the outcome is read back from the outbox, never assumed."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import threading
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from app.assistant_work import card_words as cw
from app.outbox import night
from app.tasks import compose
from app.tasks.models import TaskOut
from app.turns import message_when

logger = logging.getLogger("app.turns.act")

SENT = {
    "en": "Sent to {name}: \"{text}\" ✓",
    "te": "{name} కి పంపాను: \"{text}\" ✓",
    "hi": "{name} को भेज दिया: \"{text}\" ✓",
    "kn": "{name} ಗೆ ಕಳುಹಿಸಿದೆ: \"{text}\" ✓",
}
ON_ITS_WAY = {
    "en": "On its way to {name}: \"{text}\". I will tell you when WhatsApp has taken it.",
    "te": "{name} కి వెళ్తోంది: \"{text}\". WhatsApp తీసుకున్నాక చెప్తాను.",
    "hi": "{name} को जा रहा है: \"{text}\"। WhatsApp के लेते ही बताऊँगी।",
    "kn": "{name} ಗೆ ಹೋಗುತ್ತಿದೆ: \"{text}\". WhatsApp ತೆಗೆದುಕೊಂಡ ಮೇಲೆ ಹೇಳುತ್ತೇನೆ.",
}
NOT_SENT = {
    "en": "I could not send it to {name}: WhatsApp can only reach the test numbers right now (until Meta's review is done). Shall I open it in your own WhatsApp instead?",
    "te": "{name} కి పంపలేకపోయాను: ఇప్పుడు WhatsApp టెస్ట్ నంబర్లకు మాత్రమే వెళ్తుంది (Meta రివ్యూ అయ్యే వరకు). బదులుగా మీ WhatsApp లో తెరవమంటారా?",
    "hi": "{name} को नहीं भेज पाई: अभी WhatsApp सिर्फ़ टेस्ट नंबरों तक पहुँचता है (Meta की समीक्षा पूरी होने तक)। क्या इसे आपके अपने WhatsApp में खोल दूँ?",
    "kn": "{name} ಗೆ ಕಳುಹಿಸಲಾಗಲಿಲ್ಲ: ಈಗ WhatsApp ಟೆಸ್ಟ್ ನಂಬರ್‌ಗಳಿಗೆ ಮಾತ್ರ ಹೋಗುತ್ತದೆ (Meta ರಿವ್ಯೂ ಆಗುವವರೆಗೆ). ಬದಲಿಗೆ ನಿಮ್ಮ WhatsApp ನಲ್ಲಿ ತೆರೆಯಲೇ?",
}
HELD = {
    "en": "I could not send it to {name} just now: the message is waiting in your Outbox ({why}). Say \"send it\" again after fixing that.",
    "te": "{name} కి ఇప్పుడు పంపలేకపోయాను: మెసేజ్ మీ Outbox లో ఉంది ({why}). అది సరిచేసాక మళ్ళీ \"పంపు\" అనండి.",
    "hi": "{name} को अभी नहीं भेज पाई: संदेश आपके Outbox में रुका है ({why})। ठीक करके फिर \"भेजो\" कहिए।",
    "kn": "{name} ಗೆ ಈಗ ಕಳುಹಿಸಲಾಗಲಿಲ್ಲ: ಸಂದೇಶ ನಿಮ್ಮ Outbox ನಲ್ಲಿದೆ ({why}). ಸರಿಪಡಿಸಿ ಮತ್ತೆ \"ಕಳುಹಿಸು\" ಎನ್ನಿ.",
}
CALLING = {
    "en": "Calling {name} now. I will tell you how it went.",
    "te": "{name} కి ఇప్పుడే కాల్ చేస్తున్నాను. ఎలా జరిగిందో చెప్తాను.",
    "hi": "{name} को अभी कॉल कर रही हूँ। कैसा रहा, बताऊँगी।",
    "kn": "{name} ಗೆ ಈಗಲೇ ಕಾಲ್ ಮಾಡುತ್ತಿದ್ದೇನೆ. ಹೇಗಾಯಿತು ಹೇಳುತ್ತೇನೆ.",
}
# a setup with no real calling: said in the chat itself, never "calling now"
PRETEND = {
    "en": "Test mode: a pretend call to {name}. Nobody is rung.",
    "te": "టెస్ట్ మోడ్: {name} కి నకిలీ కాల్. ఎవరికీ నిజంగా కాల్ వెళ్ళదు.",
    "hi": "टेस्ट मोड: {name} को नकली कॉल। किसी को सच में कॉल नहीं जाता।",
    "kn": "ಟೆಸ್ಟ್ ಮೋಡ್: {name} ಅವರಿಗೆ ನಕಲಿ ಕಾಲ್. ಯಾರಿಗೂ ನಿಜವಾಗಿ ಕಾಲ್ ಹೋಗುವುದಿಲ್ಲ.",
}
PRETEND_PLAN = {
    "en": "Test mode: the calls are pretend. Nobody is rung.", "te": "టెస్ట్ మోడ్: ఈ కాల్స్ నకిలీవి. ఎవరికీ నిజంగా కాల్ వెళ్ళదు.",
    "hi": "टेस्ट मोड: ये कॉल नकली हैं। किसी को सच में कॉल नहीं जाता।", "kn": "ಟೆಸ್ಟ್ ಮೋಡ್: ಈ ಕಾಲ್‌ಗಳು ನಕಲಿ. ಯಾರಿಗೂ ನಿಜವಾಗಿ ಕಾಲ್ ಹೋಗುವುದಿಲ್ಲ.",
}


UNDO_SECONDS = 30
MANUAL_HOLD = 86400   # a message for the owner's own WhatsApp waits (approved, so the web can open it) for a day; the worker would be refused by the test fence anyway
QUEUED = {
    "en": "Sending to {name} in {sec} seconds: \"{text}\". Tap Undo to stop it.",
    "te": "{name} కి {sec} సెకన్లలో పంపుతున్నాను: \"{text}\". ఆపాలంటే \"వెనక్కి తీసుకో\" నొక్కండి.",
    "hi": "{name} को {sec} सेकंड में भेज रही हूँ: \"{text}\"। रोकना हो तो \"वापस लें\" दबाइए।",
    "kn": "{name} ಗೆ {sec} ಸೆಕೆಂಡಿನಲ್ಲಿ ಕಳುಹಿಸುತ್ತಿದ್ದೇನೆ: \"{text}\". ನಿಲ್ಲಿಸಲು \"ಹಿಂತೆಗೆದುಕೊಳ್ಳಿ\" ಒತ್ತಿ.",
}
# by night (owner, 25 Dec 2026): the message waits for the end of the business's quiet hours, and the first answer says so with the real time. te / hi / kn are DRAFTS, not read by a native speaker.
# The button's name is the web's own word (apps/web/i18n/strings/app.json `bv.work.msg.undo`; tests/test_message_when.py fails when they differ).
NIGHT = {
    "en": "It is night in India, so this goes to {name} {when}: \"{text}\".",
    "te": "ఇండియాలో ఇప్పుడు రాత్రి, కాబట్టి ఇది {name} కి {when} వెళ్తుంది: \"{text}\".",
    "hi": "भारत में अभी रात है, इसलिए यह {name} को {when} जाएगा: \"{text}\"।",
    "kn": "ಭಾರತದಲ್ಲಿ ಈಗ ರಾತ್ರಿ, ಹಾಗಾಗಿ ಇದು {name} ಗೆ {when} ಹೋಗುತ್ತದೆ: \"{text}\".",
}
NIGHT_UNDO = {
    "en": "Tap Undo to stop it.",
    "te": "ఆపాలంటే \"వెనక్కి తీసుకో\" నొక్కండి.",
    "hi": "रोकना हो तो \"वापस लें\" दबाइए।",
    "kn": "ನಿಲ್ಲಿಸಲು \"ಹಿಂತೆಗೆದುಕೊಳ್ಳಿ\" ಒತ್ತಿ.",
}
# a message that cannot go at its time (owner's review, 25 Dec 2026): no time is told, only why and what helps. {why} is app/turns/message_when.py's sentence. DRAFTS like the ones above.
CANNOT = {
    "en": "This did not go to {name}: \"{text}\". {why}",
    "te": "ఇది {name} కి వెళ్ళలేదు: \"{text}\". {why}",
    "hi": "यह {name} को नहीं गया: \"{text}\"। {why}",
    "kn": "ಇದು {name} ಗೆ ಹೋಗಲಿಲ್ಲ: \"{text}\". {why}",
}
LAST_CHANCE = {   # it could go now, but not any more at the end of the grace window
    "en": "WhatsApp allows this message to {name} only for a few seconds more: \"{text}\". To send it, say \"send it now\".",
    "te": "{name} కి ఈ మెసేజ్ పంపడానికి WhatsApp ఇంకా కొన్ని సెకన్లే అనుమతిస్తుంది: \"{text}\". పంపాలంటే \"ఇప్పుడే పంపు\" అనండి.",
    "hi": "{name} को यह मैसेज WhatsApp बस कुछ सेकंड और भेजने देगा: \"{text}\"। भेजना हो तो \"अभी भेजो\" कहिए।",
    "kn": "{name} ಗೆ ಈ ಮೆಸೇಜ್ ಕಳುಹಿಸಲು ವಾಟ್ಸಾಪ್ ಇನ್ನು ಕೆಲವೇ ಸೆಕೆಂಡು ಬಿಡುತ್ತದೆ: \"{text}\". ಕಳುಹಿಸಲು \"ಈಗಲೇ ಕಳುಹಿಸು\" ಎನ್ನಿ.",
}
# a message to several people: true whether the messages still need an approval or not
NIGHT_MANY = {
    "en": "It is night in India: no message goes before {when}.",
    "te": "ఇండియాలో ఇప్పుడు రాత్రి: {when} ముందు ఏ మెసేజ్ వెళ్ళదు.",
    "hi": "भारत में अभी रात है: {when} से पहले कोई मैसेज नहीं जाएगा।",
    "kn": "ಭಾರತದಲ್ಲಿ ಈಗ ರಾತ್ರಿ: {when} ಮೊದಲು ಯಾವ ಮೆಸೇಜ್ ಹೋಗುವುದಿಲ್ಲ.",
}
BILLING_MANY = {
    "en": "Your plan does not allow messages now, so none will go. Open Billing to see why.",
    "te": "మీ ప్లాన్ ఇప్పుడు మెసేజ్‌లను అనుమతించడం లేదు, కాబట్టి ఏదీ వెళ్ళదు. ఎందుకో చూడడానికి బిల్లింగ్ తెరవండి.",
    "hi": "आपका प्लान अभी मैसेज की अनुमति नहीं देता, इसलिए कोई नहीं जाएगा। क्यों, यह बिलिंग खोलकर देखिए।",
    "kn": "ನಿಮ್ಮ ಪ್ಲಾನ್ ಈಗ ಮೆಸೇಜ್‌ಗಳನ್ನು ಅನುಮತಿಸುವುದಿಲ್ಲ, ಹಾಗಾಗಿ ಯಾವುದೂ ಹೋಗುವುದಿಲ್ಲ. ಯಾಕೆ ಎಂದು ನೋಡಲು ಬಿಲ್ಲಿಂಗ್ ತೆರೆಯಿರಿ.",
}


@dataclass
class Settled:
    """What the outbox says after the owner's words: never an assumption."""

    status: str
    undo_until: datetime | None = None
    goes_at: datetime | None = None      # the morning it waits for, only when it can go then
    stopped: str | None = None           # billing | template_required | window_closed: it cannot go at its time
    send_now: bool = False               # it still can go now
    window_now: bool = False             # the customer's 24 hours are open now and over at its time


@dataclass
class Acted:
    sentence: str
    status: str   # sent | queued | on_its_way | not_sent | held | calling | manual
    card: dict[str, Any] | None = None   # the work card `message` (docs/contracts/conversation.md)
    message_id: uuid.UUID | None = None


def eligible(task: TaskOut) -> bool:
    """One person the owner named, and either a call or a message with the owner's own words."""
    plan = task.plan
    if task.status != "planned" or plan is None or plan.contacts_total != 1 or plan.consent is None or not plan.consent.owner_named:
        return False
    if plan.audience is None or plan.audience.kind != "one" or plan.needs_second_confirm:
        return False
    if plan.channel == "call":
        return task.template == "custom" and not plan.questions   # a plain "call Ravi" acts at once; "ask Ravi if he wants a visit" (questions to find out) is a call PLAN the owner sees first (owner, 14 Nov 2026)
    return plan.channel == "whatsapp" and bool(plan.message_text)


def _line(table: dict[str, str], language: str, **kw: Any) -> str:
    return table.get(language, table["en"]).format(**kw)


def _first_name(task: TaskOut) -> str:
    sample = task.plan.contacts_sample if task.plan is not None else []
    return (sample[0].name or "").strip() if sample and sample[0].name else "them"


def _card(message_id: uuid.UUID | None, name: str, text: str, state: str, *, undo_until: datetime | None = None, manual_reason: str | None = None, goes_at: datetime | None = None, hold_reason: str | None = None) -> dict[str, Any]:
    """The `message` work card: who it is for (a name, never a number), the words, where it stands, how long Undo lasts. The number lives only in the web's own redirect."""
    return {"kind": "message", "id": str(message_id or uuid.uuid4()), "message_id": str(message_id) if message_id else None, "recipient": {"name": name}, "text": text, "state": state,
            "undo": {"until": undo_until.isoformat().replace("+00:00", "Z")} if undo_until else None, "manual_reason": manual_reason, "delivery": None,
            "hold_reason": hold_reason or ("quiet_hours" if goes_at is not None else None),
            "goes_at": night.iso(goes_at)}   # by night: when it goes (Undo works until then; `undo.until` stays the 30 seconds the older web counts down)


def carry_out(runtime: Any, ctx: Any, task: TaskOut, language: str, approve: Any) -> Acted:
    """Approve the plan (`approve(task_id, schedule)` is the turn's own yes: the same code as the card's button) and carry it out. A message is run here and read back; a call runs in the background."""
    plan = task.plan
    assert plan is not None   # noqa: S101
    name = _first_name(task)
    token, tenant = ctx.principal.token, ctx.tenant.id
    if plan.channel == "call":
        approve(task.id, lambda fn, *a: threading.Thread(target=fn, args=a, daemon=True).start())
        pretend = getattr(runtime.tasks, "pretend_call", None)
        return Acted(_line(PRETEND if pretend is not None and pretend(task) else CALLING, language, name=name), "calling")
    text = (plan.message_text or "")[:300]
    people = runtime.tasks.contacts(token, tenant, task.id, None, 5, None).contacts
    contact = people[0] if people else None
    if contact is None:
        return Acted(_line(HELD, language, name=name, why=cw.say("nobody", language)), "held", _card(None, name, text, "failed"))
    adapter = getattr(runtime, "outbox_adapter", None)
    reach = getattr(adapter, "may_reach_last4", None)
    fenced = reach is not None and bool(contact.phone_last4) and not reach(contact.phone_last4)   # the test fence: nothing would leave
    approve(task.id, lambda fn, *a: fn(*a))   # a message is a quick submit to the outbox: run it now
    message_id = compose.message_id(task.id, contact.contact_id, "task")
    done = _settle(runtime, token, tenant, message_id, MANUAL_HOLD if fenced else UNDO_SECONDS)
    status, until, goes_at = done.status, done.undo_until, done.goes_at
    if fenced:   # approved and held (the system sends nothing): the web opens it in the owner's own WhatsApp ("Open in WhatsApp", then "I sent it")
        ready = status == "queued"
        return Acted(_line(NOT_SENT, language, name=name), "manual", _card(message_id if ready else None, name, text, "manual", manual_reason="test_recipient_only"), message_id if ready else None)
    if status == "sent":
        return Acted(_line(SENT, language, name=name, text=text), "sent", _card(message_id, name, text, "sent"), message_id)
    if done.stopped is not None:
        held = "window_closed" if done.stopped in night.WINDOW else None
        if done.send_now and status == "queued":
            return Acted(_line(LAST_CHANCE, language, name=name, text=text), "queued", _card(message_id, name, text, "queued", undo_until=until, hold_reason=held), message_id)
        why = message_when.why("closes_by_morning" if done.window_now else done.stopped, language)
        return Acted(_line(CANNOT, language, name=name, text=text, why=why), "queued" if status == "queued" else "not_sent", _card(message_id, name, text, "queued" if status == "queued" else "failed", hold_reason=held), message_id)
    if status == "queued":
        if goes_at is not None:
            sentence = _line(NIGHT, language, name=name, text=text, when=night.said(goes_at, language)) + (f" {_line(NIGHT_UNDO, language)}" if until else "")
        else:
            sentence = _line(QUEUED, language, name=name, text=text, sec=UNDO_SECONDS) if until else _line(ON_ITS_WAY, language, name=name, text=text)
        return Acted(sentence, "queued", _card(message_id, name, text, "queued", undo_until=until, goes_at=goes_at), message_id)
    if status in ("failed", "rejected"):
        return Acted(_line(NOT_SENT, language, name=name), "not_sent", _card(message_id, name, text, "manual", manual_reason="test_recipient_only"), message_id)
    return Acted(_line(HELD, language, name=name, why=cw.say("not_accepted", language)), "held", _card(message_id, name, text, "failed"), message_id)


def _settle(runtime: Any, token: str, tenant: uuid.UUID, message_id: uuid.UUID, hold: int = UNDO_SECONDS) -> Settled:
    """The message's state in the outbox after the owner's words approved it: a message the policy held for approval is approved by those words (no second factor; migration 20261231840000), queued for the
    short grace window of Undo (by night until the quiet hours end: migration 20261231998825), and sent by the worker when it ends. The answer is what the outbox says, never an assumption.
    A message that is sure to fail at its time comes back closed (or with `send_now` while it still can go), one stopped for billing waits without a time."""
    outbox = getattr(runtime, "outbox", None)
    if outbox is None:
        return Settled("")
    try:
        row = outbox.get_message(token, tenant, message_id) or {}
        status = str(row.get("status") or "")
        if status == "needs_approval":
            done = outbox.approve_said(token, tenant, message_id, hold)
            status = str(done.get("status") or "queued")
            stopped = str(done["stopped"]) if done.get("stopped") else None
            at = night.goes_at(status, done.get("scheduled_for")) if hold == UNDO_SECONDS and stopped is None else None
            return Settled(status, datetime.now(UTC) + timedelta(seconds=hold) if status == "queued" else None, at, stopped, done.get("send_now") is True, done.get("window_now") is True)
        stopped = outbox.outlook(token, tenant, [message_id]).get(str(message_id)) if status == "queued" else None
        return Settled(status, None, night.goes_at(status, row.get("scheduled_for")) if stopped is None else None, stopped)
    except Exception as exc:   # the class only: the person hears the plain reason, the log holds the class
        logger.warning("act: the message could not be settled: %s", exc.__class__.__name__)
        return Settled("held")


def night_line(runtime: Any, token: str, tenant: uuid.UUID, language: str) -> str | None:
    """For messages to several people: "no message goes before tomorrow at 9:00", that the plan lets none go, or None by day (and when it cannot be read: nothing is claimed then)."""
    outbox = getattr(runtime, "outbox", None)
    if outbox is None:
        return None
    try:
        now = outbox.quiet_until(token, tenant)
        if now.get("stopped") == "billing":
            return _line(BILLING_MANY, language)   # no time is told
        until = night.goes_at("queued", now.get("goes_at"))
    except Exception as exc:
        logger.warning("act: the quiet hours could not be read: %s", exc.__class__.__name__)
        return None
    return _line(NIGHT_MANY, language, when=night.said(until, language)) if until is not None else None
