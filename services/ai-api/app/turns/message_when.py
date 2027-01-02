"""What became of my message? (owner, 25 Dec 2026: "when will that message reaches him?" was answered "I have not looked anything up".) "When will it go", "did it go", "was it delivered", "has he read it", with or without a name, and
"send it now", in English, Telugu, Hindi and Kannada: decided on the words alone, answered from the message's own state, no model call.

CLOSED on purpose, like app/turns/support.py: a question word, a word for going / arriving / reading, and nothing else than small harmless words. ONE thing may be unknown: the person's name, and it must be the name on a recent
message. "Has the parcel reached Ravi?", "when will he come?", "did she send the money?" are therefore not this, and the turn goes on as before. Without the word "message" ("did it go?") it is this only when a message was
sent in the last replies of this conversation: a delivery or a payment can also "go".

The te / hi / kn sentences and word lists are DRAFTS: no native speaker has read them."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from app.assistant.language import Language
from app.outbox import night
from app.tasks import names
from app.turns.intent import normalise

logger = logging.getLogger("app.turns.message_when")

RECENT = 40          # the newest messages of the business that are looked at
NEWEST_DAYS = 3      # "did the message go?" with no message in the talk: the newest one, when it is this young
REPLIES_BACK = 3     # "it" is the message of one of the last three answers
QUOTED = 300         # an answer quotes at most so many letters of a message


def _set(words: str) -> frozenset[str]:
    return frozenset(normalise(words).split())


# the thing asked about
_MESSAGE = _set("message messages msg whatsapp text మెసేజ్ మెసేజి మెసేజు సందేశం వాట్సాప్ मैसेज मेसेज संदेश सन्देश व्हाट्सएप ಮೆಸೇಜ್ ಸಂದೇಶ ವಾಟ್ಸಾಪ್ ವಾಟ್ಸಪ್")
_IT = _set("it that this అది ఇది ఆ ఈ वह वो यह ये ಅದು ಇದು ಆ ಈ")
# it goes, arrives or is read
_GOES_EN = _set("reach reaches reached go goes going gone went sent send delivered deliver arrive arrives arrived get gets got receive receives received read reads seen see leave left")
_GOES_TE = _set(
    "వెళ్తుంది వెళుతుంది వెళ్తుందా వెళుతుందా వెళ్ళింది వెళ్లింది వెళ్ళిందా వెళ్లిందా వెళ్ళలేదా వెళ్లలేదా వెళ్ళాలి పోతుంది పోయిందా చేరుతుంది చేరుతుందా చేరింది చేరిందా చేరలేదా అందుతుంది అందుతుందా అందింది అందిందా అందలేదా "
    "పంపావా పంపారా పంపించావా పంపించారా పంపిందా డెలివర్ డెలివరీ చూశారా చూసారా చూశాడా చూసాడా చూసిందా చదివారా చదివాడా చదివిందా"
)
_GOES_HI = _set("पहुँचेगा पहुंचेगा पहुँचा पहुंचा पहुँच पहुंच जाएगा जायेगा गया मिला मिलेगा मिल भेजा भेज पढ़ा पढ़ देखा देख डिलीवर डिलिवर")
_GOES_KN = _set(
    "ಹೋಗುತ್ತದೆ ಹೋಗುತ್ತೆ ಹೋಗುತ್ತಾ ಹೋಯಿತಾ ಹೋಯ್ತಾ ಹೋಗಿದೆಯಾ ಹೋಗಿದ್ಯಾ ತಲುಪುತ್ತದೆ ತಲುಪುತ್ತೆ ತಲುಪಿತಾ ತಲುಪಿದೆಯಾ ತಲುಪಿದ್ಯಾ ಸಿಗುತ್ತದೆ ಸಿಗುತ್ತೆ ಸಿಕ್ಕಿತಾ ಸಿಕ್ತಾ ಕಳುಹಿಸಿದ್ದೀರಾ ಕಳುಹಿಸಿದೆಯಾ ಕಳಿಸಿದ್ದೀರಾ ಕಳಿಸಿದ್ರಾ ಕಳಿಸಿದ್ಯಾ "
    "ಓದಿದರಾ ಓದಿದ್ದಾರಾ ಓದಿದ್ರಾ ಓದಿದನಾ ಓದಿದಳಾ ನೋಡಿದರಾ ನೋಡಿದ್ದಾರಾ ನೋಡಿದ್ರಾ ಡೆಲಿವರ್ ಡೆಲಿವರಿ"
)
_GOES = _GOES_EN | _GOES_TE | _GOES_HI | _GOES_KN
_ASKS_ITSELF = frozenset(w for w in _GOES_TE if w.endswith("ా")) | frozenset(w for w in _GOES_KN if w.endswith("ಾ"))   # the question is in the ending: "వెళ్ళిందా", "ಹೋಯ್ತಾ"
_QUESTION_START = re.compile(r"^(?:(?:and|so|but|ok|okay|hey|hi|please|then|now|tell me|do you know|any idea) )*(?:when|what time|how long|by when|did|has|have|was|is|will|does|do you know (?:if|when|whether))\b")
_QUESTION_WORDS = _set("ఎప్పుడు ఎప్పటికి ఎన్నింటికి कब क्या ಯಾವಾಗ ಎಷ್ಟೊತ್ತಿಗೆ")
_SMALL = _set(
    "when what time how long by will would does do did has have had is was are be been the my our your you to for yet already now still really and so then but ok okay hey hi please tell me know if whether just last any idea i "
    "him her them he she they his their who one tomorrow today tonight morning night until at in on phone not "
    "నా నేను మన మీరు నువ్వు అతనికి అతనిని అతను ఆమెకి ఆమెకు ఆమె వాళ్ళకి వాళ్లకి వాళ్ళకు వాళ్ళు వాళ్లు వారికి వారు ఆయనకి ఆయనకు ఆయన తనకి తను కి కు ఎప్పుడు ఎప్పటికి ఎన్నింటికి ఇంకా ఇప్పుడు ఇప్పటికే ఈరోజు రోజు రేపు ఉదయం అయిందా అయ్యిందా అయింది అవుతుంది "
    "చెప్పండి చెప్పు సరే ఇచ్చిన పంపిన చివరి "
    "मेरा मेरी मैंने मैं आपने आप उसे उसको उसने उस उन्हें उनको उन्होंने उन तक को ने कब क्या अभी अब है हैं था थी हो हुआ होगा रहा नहीं आज कल सुबह बताओ बताइए लिया दिया चुका ठीक आखिरी पास के के_पास "
    "ನನ್ನ ನಾನು ನೀವು ನೀನು ಅವನಿಗೆ ಅವನು ಅವಳಿಗೆ ಅವಳು ಅವರಿಗೆ ಅವರು ಗೆ ಯಾವಾಗ ಎಷ್ಟೊತ್ತಿಗೆ ಇನ್ನೂ ಈಗ ಈಗಾಗಲೇ ಇಂದು ಇವತ್ತು ನಾಳೆ ಬೆಳಿಗ್ಗೆ ಆಯಿತಾ ಆಯ್ತಾ ಆಗಿದೆಯಾ ಆಗುತ್ತೆ ಹೇಳಿ ಸರಿ ಕಳುಹಿಸಿದ ಕೊನೆಯ"
) | _set("reach's it's that's")
# about what THEY send, or what we should do: not a question about our message
_NOT_OURS = re.compile(r"\b(?:he|she|they|who) (?:send|sent|text|message|messages|go|goes|going|gone|went|leave|left|arrive|arrived|reach|reached)\b|\b(?:i|we) (?:get|got|receive|received|read|see|go|reach|leave)\b|\b(?:get|got|receive|received|gets|receives) (?:the |a |any |his |her |their )?(?:message|text|msg)s? from\b")
_THEIRS = re.compile(r"\b(?:did|has|have|will|does|is|was) (?!(?:i|we|you|it|that|this|the|my|our|your|message|msg)\b)\w+(?: \w+)? (?:send|sent|text|message|go|gone|going|leave|left|arrive|arrived)\b")   # "did Asha send a message?"
_THEY_SENT_HI = re.compile(r"(?:उसने|उन्होंने|(?<!\S)ने) .*भेज")
_SENT_ENDINGS = _set("పంపారా పంపించారా పంపిందా ಕಳುಹಿಸಿದ್ದೀರಾ ಕಳಿಸಿದ್ದೀರಾ ಕಳಿಸಿದ್ರಾ ಕಳಿಸಿದ್ಯಾ")   # "did you send" and "did they send" are one word: a person must then stand in "to ..."
_WHO = _set("ఆయన ఆమె అతను తను వాళ్ళు వాళ్లు వారు ಅವರು ಅವನು ಅವಳು")
_TO = ("కి", "కు", "ಗೆ")
_CUT = re.compile(r"[\s,;:.!?()\"“”‘।/…-]+")

_SEND_NOW = re.compile(
    r"^(?:(?:ok|okay|yes|no|please|just|don'?t wait) )*send (?:(?:it|that|this|the message|that message|this message|message) )?(?:right now|now|immediately|at once|right away|straight away)(?: please)?$"
    r"|^(?:సరే )?(?:(?:అది|దాన్ని|దానిని|మెసేజ్|ఆ మెసేజ్) )?(?:ఇప్పుడే|వెంటనే|ఇప్పుడు) (?:పంపు|పంపండి|పంపించు|పంపించండి|పంపేయ్|పంపేయి|పంపేయండి)$"
    r"|^(?:ठीक है )?(?:(?:इसे|उसे|मैसेज|वह मैसेज|यह मैसेज) )?(?:अभी|तुरंत|अभी के अभी) (?:भेजो|भेज दो|भेजिए|भेज दीजिए|भेज दें|भेजें)$"
    r"|^(?:ಸರಿ )?(?:(?:ಅದನ್ನು|ಅದನ್ನ|ಮೆಸೇಜ್|ಆ ಮೆಸೇಜ್) )?(?:ಈಗಲೇ|ಈಗ|ತಕ್ಷಣ) (?:ಕಳುಹಿಸು|ಕಳುಹಿಸಿ|ಕಳಿಸು|ಕಳಿಸಿ|ಕಳುಹಿಸಿಬಿಡಿ|ಕಳಿಸಿಬಿಡಿ)$"
)


@dataclass(frozen=True)
class Asked:
    message_named: bool   # the word "message" was said: any recent message may be meant
    name: str             # the words that may be a person's name ("" when none)


def _words(text: str) -> list[str]:
    return [w for w in _CUT.split(normalise(text or "").replace("’", "'")) if w]


def asked(text: str) -> Asked | None:
    """Is this a question about where a message of ours is? None as soon as it can be something else."""
    said = _words(text)
    if not 2 <= len(said) <= 14:
        return None
    plain = " ".join(said)
    if not any(w in _GOES for w in said):
        return None
    if not (_QUESTION_START.match(plain) or any(w in _QUESTION_WORDS for w in said) or any(w in _ASKS_ITSELF for w in said)):
        return None
    if _NOT_OURS.search(plain) or _THEIRS.search(plain) or _THEY_SENT_HI.search(plain):
        return None
    unknown = [w for w in said if w not in _GOES and w not in _MESSAGE and w not in _IT and w not in _SMALL and w not in _QUESTION_WORDS]
    named = any(w in _MESSAGE for w in said)
    if len(unknown) > 3 or not (named or any(w in _IT for w in said) or any(w in _ASKS_ITSELF for w in said)):
        return None   # "did Ravi go?" is about the person
    if any(w in _SENT_ENDINGS for w in said) and (any(w in _WHO for w in said) or (unknown and not unknown[-1].endswith(_TO) and not any(w in _TO for w in said))):
        return None
    return Asked(named, " ".join(unknown))


def is_message_question(text: str) -> bool:
    """For the two doors that must decide before anything is read (the light run, Live talk): the question without a name, about a message. A name can only be checked against the messages (`answer`)."""
    q = asked(text)
    return q is not None and not q.name


def wants_send_now(text: str) -> bool:
    return bool(_SEND_NOW.match(" ".join(_words(text))))


# ------------------------------------------------------------------------------------------------ which message
def _name_of(row: dict[str, Any]) -> str:
    contact = row.get("contact")
    return str(contact.get("full_name") or "").strip() if isinstance(contact, dict) else ""


def _tight(text: Any) -> str:
    return "".join(str(text or "").split())


def _quotes(row: dict[str, Any]) -> tuple[str, ...]:
    """How an answer quotes this message: the whole text (cut at 300 letters, app/turns/act.py), without the line the outbox added at the end, or with it when nothing was added."""
    body = str(row.get("body") or "")
    return tuple(f'"{q}"' for q in {_tight(body[:QUOTED]), _tight(body.rpartition("\n\n")[0][:QUOTED])} if q)


def _of_this_talk(rows: list[dict[str, Any]], history: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The message the newest announcing answer is about ("Sending to Asha ...: "How are you?""): the WHOLE quoted text and the contact's name are in that answer. Two people it could be: None, never a guess (the review of
    25 Dec 2026: the same first words went to two customers)."""
    replies = [_tight(h.get("body")) for h in history if h.get("role") != "user"][-REPLIES_BACK:]
    for reply in reversed(replies):
        said = [(len(_tight(_name_of(r))), r) for r in rows if _name_of(r) and _tight(_name_of(r)) in reply and any(q in reply for q in _quotes(r))]
        if said:
            longest = max(n for n, _ in said)   # "Ravi Kumar" also holds "Ravi"
            meant = [r for n, r in said if n == longest]
            return meant[0] if len({str(r.get("contact_id")) for r in meant}) == 1 else None
    return None


def find(rows: list[dict[str, Any]], history: list[dict[str, Any]], q: Asked) -> dict[str, Any] | None:
    """The message meant. "It" is only a message the last answers announced; the word "message" may also mean the newest one, or the newest to the person named."""
    here = _of_this_talk(rows, history)
    if q.name:
        if here is not None and names.matches(q.name, _name_of(here)):
            return here
        theirs = [r for r in rows if names.matches(q.name, _name_of(r))] if q.message_named else []
        return theirs[0] if theirs and names.the_one(q.name, sorted({_name_of(r) for r in theirs})) is not None else None
    if here is not None or not q.message_named:
        return here
    since = datetime.now(UTC) - timedelta(days=NEWEST_DAYS)
    return next((r for r in rows if _when(r.get("created_at")) >= since), None)


def _when(value: Any) -> datetime:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return datetime.min.replace(tzinfo=UTC)


# ------------------------------------------------------------------------------------------------ the answer
WORDS: dict[str, dict[str, str]] = {
    "en": {
        "morning": "It has not gone yet. It is night in India, so it goes to {name} {when}.",
        "soon": "It goes to {name} in a few seconds.",
        "going": "It is on its way to {name}. WhatsApp has not confirmed it yet.",
        "approval": "It has not gone to {name} yet. It waits for your approval: open Approvals and approve it.",
        "sent": "It went to {name} {when}. WhatsApp has not told me yet that it arrived.",
        "delivered": "It reached {name} {when}. WhatsApp has not told me that they read it.",
        "read": "{name} read it {when}.",
        "stopped": "It did not go to {name}: it was stopped before it left.",
        "failed": "It did not reach {name}. {why}",
        "waits": "It has not gone to {name}. {why}",
        "own_phone": "I did not send it to {name}. It waits for you to send it from your own WhatsApp.",
        "none": "I find no message sent from here in the last days. Tell me who it was for and I will look.",
    },
    "te": {
        "morning": "ఇంకా వెళ్ళలేదు. ఇండియాలో ఇప్పుడు రాత్రి, కాబట్టి {name} కి {when} వెళ్తుంది.",
        "soon": "కొన్ని సెకన్లలో {name} కి వెళ్తుంది.",
        "going": "{name} కి వెళ్తోంది. WhatsApp ఇంకా నిర్ధారించలేదు.",
        "approval": "ఇంకా {name} కి వెళ్ళలేదు. మీ అనుమతి కోసం ఆగింది: అనుమతుల పేజీ తెరిచి ఆమోదించండి.",
        "sent": "{name} కి {when} పంపాను. చేరిందని WhatsApp ఇంకా చెప్పలేదు.",
        "delivered": "{name} కి {when} చేరింది. చదివారని WhatsApp ఇంకా చెప్పలేదు.",
        "read": "{name} {when} చదివారు.",
        "stopped": "{name} కి వెళ్ళలేదు: వెళ్ళే ముందే ఆపేశారు.",
        "failed": "{name} కి చేరలేదు. {why}",
        "waits": "{name} కి వెళ్ళలేదు. {why}",
        "own_phone": "{name} కి నేను పంపలేదు. మీ సొంత WhatsApp నుంచి మీరు పంపడం కోసం ఆగింది.",
        "none": "ఈ మధ్య ఇక్కడి నుంచి వెళ్ళిన మెసేజ్ ఏదీ కనిపించలేదు. ఎవరికి పంపారో చెప్పండి, చూస్తాను.",
    },
    "hi": {
        "morning": "अभी नहीं गया है। भारत में अभी रात है, इसलिए {name} को {when} जाएगा।",
        "soon": "कुछ सेकंड में {name} को चला जाएगा।",
        "going": "{name} को जा रहा है। WhatsApp ने अभी पुष्टि नहीं की है।",
        "approval": "अभी {name} को नहीं गया है। आपकी मंज़ूरी का इंतज़ार है: मंज़ूरी वाला पेज खोलकर मंज़ूर कीजिए।",
        "sent": "{name} को {when} भेजा गया। पहुँचने की ख़बर WhatsApp ने अभी नहीं दी है।",
        "delivered": "{name} को {when} पहुँच गया। पढ़ने की ख़बर WhatsApp ने अभी नहीं दी है।",
        "read": "{name} ने {when} पढ़ लिया।",
        "stopped": "{name} को नहीं गया: जाने से पहले रोक दिया गया।",
        "failed": "{name} तक नहीं पहुँचा। {why}",
        "waits": "{name} को नहीं गया है। {why}",
        "own_phone": "{name} को मैंने नहीं भेजा। यह आपके अपने WhatsApp से भेजे जाने का इंतज़ार कर रहा है।",
        "none": "पिछले दिनों यहाँ से भेजा कोई मैसेज नहीं मिला। बताइए किसके लिए था, मैं देखती हूँ।",
    },
    "kn": {
        "morning": "ಇನ್ನೂ ಹೋಗಿಲ್ಲ. ಭಾರತದಲ್ಲಿ ಈಗ ರಾತ್ರಿ, ಹಾಗಾಗಿ {name} ಗೆ {when} ಹೋಗುತ್ತದೆ.",
        "soon": "ಕೆಲವೇ ಸೆಕೆಂಡಿನಲ್ಲಿ {name} ಗೆ ಹೋಗುತ್ತದೆ.",
        "going": "{name} ಗೆ ಹೋಗುತ್ತಿದೆ. ವಾಟ್ಸಾಪ್ ಇನ್ನೂ ಖಚಿತಪಡಿಸಿಲ್ಲ.",
        "approval": "ಇನ್ನೂ {name} ಗೆ ಹೋಗಿಲ್ಲ. ನಿಮ್ಮ ಅನುಮೋದನೆಗಾಗಿ ಕಾಯುತ್ತಿದೆ: ಅನುಮೋದನೆಗಳ ಪುಟ ತೆರೆದು ಅನುಮೋದಿಸಿ.",
        "sent": "{name} ಗೆ {when} ಕಳುಹಿಸಿದೆ. ತಲುಪಿದೆ ಎಂದು ವಾಟ್ಸಾಪ್ ಇನ್ನೂ ಹೇಳಿಲ್ಲ.",
        "delivered": "{name} ಗೆ {when} ತಲುಪಿದೆ. ಓದಿದ್ದಾರೆ ಎಂದು ವಾಟ್ಸಾಪ್ ಇನ್ನೂ ಹೇಳಿಲ್ಲ.",
        "read": "{name} {when} ಓದಿದ್ದಾರೆ.",
        "stopped": "{name} ಗೆ ಹೋಗಲಿಲ್ಲ: ಹೋಗುವ ಮೊದಲೇ ನಿಲ್ಲಿಸಲಾಗಿದೆ.",
        "failed": "{name} ಗೆ ತಲುಪಲಿಲ್ಲ. {why}",
        "waits": "{name} ಗೆ ಹೋಗಿಲ್ಲ. {why}",
        "own_phone": "{name} ಗೆ ನಾನು ಕಳುಹಿಸಿಲ್ಲ. ನಿಮ್ಮ ಸ್ವಂತ ವಾಟ್ಸಾಪ್‌ನಿಂದ ನೀವು ಕಳುಹಿಸಲು ಕಾಯುತ್ತಿದೆ.",
        "none": "ಇತ್ತೀಚೆಗೆ ಇಲ್ಲಿಂದ ಹೋದ ಮೆಸೇಜ್ ಯಾವುದೂ ಕಾಣಲಿಲ್ಲ. ಯಾರಿಗೆ ಕಳುಹಿಸಿದ್ದು ಎಂದು ಹೇಳಿ, ನೋಡುತ್ತೇನೆ.",
    },
}
# why it did not go, in the reader's language; the closed words are app/whatsapp/not_sent.py's. A word that is not here: "other".
_GROUP = {
    **dict.fromkeys(("window_closed", "no_inbound_window", "template_required", "template_missing", "template_params", "template_paused", "template_disabled", "send_failed"), "template"),
    "closes_by_morning": "closes",
    "billing": "billing",
    **dict.fromkeys(("recipient_unreachable", "unreachable", "no_phone", "no_contact", "no_key", "bad_request"), "number"),
    **dict.fromkeys(("stopped", "erased", "opted_out_marketing"), "stopped"),
    **dict.fromkeys(("no_opt_in",), "consent"),
    **dict.fromkeys(("daily_limit", "auto_limit", "rate_limited", "throughput", "spam_limited"), "limit"),
    **dict.fromkeys(("not_configured", "token_expired"), "connect"),
    "payment_needed": "payment",
    "demo": "demo",   # a test business (migration 20261231998905)
}
WHY: dict[str, dict[str, str]] = {
    "en": {
        "template": "More than 24 hours have passed since they wrote, and WhatsApp then only allows an approved template. Send a template from the chat.",
        "closes": "It is night in India now, and by the morning more than 24 hours will have passed since they wrote. WhatsApp then allows only an approved template: send one from the chat, or wait until they write.",
        "billing": "Your plan does not allow messages now. Open Billing to see why.",
        "number": "WhatsApp could not reach their number. Check the number, or call them.",
        "stopped": "They asked us to stop, so nothing is sent to them.",
        "demo": "This is a test business, so nothing is sent to customers from it.",
        "consent": "They have not agreed to WhatsApp messages yet. Ask for their consent first, or wait until they write.",
        "limit": "The limit of messages is reached for now. Try again tomorrow.",
        "connect": "WhatsApp is not connected any more. Connect it again in Settings.",
        "payment": "WhatsApp is not delivering your messages. Add a payment method at Meta, then try again.",
        "other": "WhatsApp did not take it. Open the chat to see why and what to do.",
    },
    "te": {
        "template": "వాళ్ళు రాసి 24 గంటలు దాటింది, ఆ తర్వాత WhatsApp ఆమోదించిన template మాత్రమే పంపనిస్తుంది. చాట్ నుంచి ఒక template పంపండి.",
        "closes": "ఇండియాలో ఇప్పుడు రాత్రి, ఉదయానికి వాళ్ళు రాసి 24 గంటలు దాటిపోతుంది. ఆ తర్వాత WhatsApp ఆమోదించిన template మాత్రమే పంపనిస్తుంది: చాట్ నుంచి ఒకటి పంపండి, లేదా వాళ్ళు రాసే వరకు ఆగండి.",
        "billing": "మీ ప్లాన్ ఇప్పుడు మెసేజ్‌లను అనుమతించడం లేదు. ఎందుకో చూడడానికి బిల్లింగ్ తెరవండి.",
        "number": "WhatsApp ఆ నంబర్‌కి చేరలేకపోయింది. నంబర్ సరిచూడండి, లేదా కాల్ చేయండి.",
        "stopped": "మెసేజ్‌లు వద్దని వాళ్ళు చెప్పారు, అందుకే ఏమీ పంపడం లేదు.",
        "demo": "ఇది టెస్ట్ బిజినెస్, అందుకే ఇక్కడి నుండి కస్టమర్లకు ఏమీ వెళ్ళదు.",
        "consent": "WhatsApp మెసేజ్‌లకు వాళ్ళు ఇంకా ఒప్పుకోలేదు. ముందు వాళ్ళ అనుమతి అడగండి, లేదా వాళ్ళు రాసే వరకు ఆగండి.",
        "limit": "ప్రస్తుతానికి మెసేజ్‌ల పరిమితి అయిపోయింది. రేపు మళ్ళీ ప్రయత్నించండి.",
        "connect": "WhatsApp కనెక్షన్ తెగిపోయింది. సెట్టింగ్స్‌లో మళ్ళీ కనెక్ట్ చేయండి.",
        "payment": "WhatsApp మీ మెసేజ్‌లు డెలివర్ చేయడం లేదు. Meta లో ఒక పేమెంట్ మెథడ్ యాడ్ చేసి, మళ్ళీ ట్రై చేయండి.",
        "other": "WhatsApp దాన్ని తీసుకోలేదు. ఎందుకో, ఏం చేయాలో చూడడానికి చాట్ తెరవండి.",
    },
    "hi": {
        "template": "उनके लिखे 24 घंटे से ज़्यादा हो गए, इसके बाद WhatsApp सिर्फ़ मंज़ूर template भेजने देता है। चैट से एक template भेजिए।",
        "closes": "भारत में अभी रात है, और सुबह तक उनके लिखे 24 घंटे से ज़्यादा हो जाएँगे। तब WhatsApp सिर्फ़ मंज़ूर template भेजने देता है: चैट से एक भेजिए, या उनके लिखने का इंतज़ार कीजिए।",
        "billing": "आपका प्लान अभी मैसेज की अनुमति नहीं देता। क्यों, यह बिलिंग खोलकर देखिए।",
        "number": "WhatsApp उनके नंबर तक नहीं पहुँच पाया। नंबर देख लीजिए, या कॉल कीजिए।",
        "stopped": "उन्होंने मैसेज बंद करने को कहा है, इसलिए कुछ नहीं भेजा जाता।",
        "demo": "यह टेस्ट बिज़नेस है, इसलिए यहाँ से कस्टमर को कुछ नहीं जाता।",
        "consent": "उन्होंने WhatsApp मैसेज के लिए अभी हाँ नहीं कहा है। पहले उनकी सहमति लीजिए, या उनके लिखने का इंतज़ार कीजिए।",
        "limit": "अभी मैसेज की सीमा पूरी हो गई है। कल फिर कोशिश कीजिए।",
        "connect": "WhatsApp अब जुड़ा हुआ नहीं है। सेटिंग्स में फिर से जोड़िए।",
        "payment": "WhatsApp आपके मैसेज नहीं पहुँचा रहा है। Meta में एक पेमेंट मेथड जोड़ें, फिर दोबारा कोशिश करें।",
        "other": "WhatsApp ने इसे नहीं लिया। क्यों, और क्या करना है, यह चैट खोलकर देखिए।",
    },
    "kn": {
        "template": "ಅವರು ಬರೆದು 24 ಗಂಟೆ ದಾಟಿದೆ, ಆಮೇಲೆ ವಾಟ್ಸಾಪ್ ಅನುಮೋದಿತ ಟೆಂಪ್ಲೇಟ್ ಮಾತ್ರ ಕಳುಹಿಸಲು ಬಿಡುತ್ತದೆ. ಚಾಟ್‌ನಿಂದ ಒಂದು ಟೆಂಪ್ಲೇಟ್ ಕಳುಹಿಸಿ.",
        "closes": "ಭಾರತದಲ್ಲಿ ಈಗ ರಾತ್ರಿ, ಬೆಳಿಗ್ಗೆ ಹೊತ್ತಿಗೆ ಅವರು ಬರೆದು 24 ಗಂಟೆ ದಾಟಿರುತ್ತದೆ. ಆಮೇಲೆ ವಾಟ್ಸಾಪ್ ಅನುಮೋದಿತ ಟೆಂಪ್ಲೇಟ್ ಮಾತ್ರ ಕಳುಹಿಸಲು ಬಿಡುತ್ತದೆ: ಚಾಟ್‌ನಿಂದ ಒಂದನ್ನು ಕಳುಹಿಸಿ, ಅಥವಾ ಅವರು ಬರೆಯುವವರೆಗೆ ಕಾಯಿರಿ.",
        "billing": "ನಿಮ್ಮ ಪ್ಲಾನ್ ಈಗ ಮೆಸೇಜ್‌ಗಳನ್ನು ಅನುಮತಿಸುವುದಿಲ್ಲ. ಯಾಕೆ ಎಂದು ನೋಡಲು ಬಿಲ್ಲಿಂಗ್ ತೆರೆಯಿರಿ.",
        "number": "ವಾಟ್ಸಾಪ್ ಆ ನಂಬರ್‌ಗೆ ತಲುಪಲಿಲ್ಲ. ನಂಬರ್ ಪರಿಶೀಲಿಸಿ, ಅಥವಾ ಕಾಲ್ ಮಾಡಿ.",
        "stopped": "ಮೆಸೇಜ್ ಬೇಡ ಎಂದು ಅವರು ಹೇಳಿದ್ದಾರೆ, ಹಾಗಾಗಿ ಏನೂ ಕಳುಹಿಸುವುದಿಲ್ಲ.",
        "demo": "ಇದು ಟೆಸ್ಟ್ ಬಿಸಿನೆಸ್, ಹಾಗಾಗಿ ಇಲ್ಲಿಂದ ಕಸ್ಟಮರ್‌ಗೆ ಏನೂ ಹೋಗುವುದಿಲ್ಲ.",
        "consent": "ವಾಟ್ಸಾಪ್ ಮೆಸೇಜ್‌ಗೆ ಅವರು ಇನ್ನೂ ಒಪ್ಪಿಲ್ಲ. ಮೊದಲು ಅವರ ಒಪ್ಪಿಗೆ ಕೇಳಿ, ಅಥವಾ ಅವರು ಬರೆಯುವವರೆಗೆ ಕಾಯಿರಿ.",
        "limit": "ಸದ್ಯಕ್ಕೆ ಮೆಸೇಜ್‌ಗಳ ಮಿತಿ ಮುಗಿದಿದೆ. ನಾಳೆ ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.",
        "connect": "ವಾಟ್ಸಾಪ್ ಸಂಪರ್ಕ ಕಡಿದಿದೆ. ಸೆಟ್ಟಿಂಗ್ಸ್‌ನಲ್ಲಿ ಮತ್ತೆ ಕನೆಕ್ಟ್ ಮಾಡಿ.",
        "payment": "ವಾಟ್ಸಾಪ್ ನಿಮ್ಮ ಮೆಸೇಜಸ್ ತಲುಪಿಸುತ್ತಿಲ್ಲ. ಮೆಟಾದಲ್ಲಿ ಒಂದು ಪೇಮೆಂಟ್ ಮೆಥಡ್ ಸೇರಿಸಿ, ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.",
        "other": "ವಾಟ್ಸಾಪ್ ಅದನ್ನು ತೆಗೆದುಕೊಳ್ಳಲಿಲ್ಲ. ಯಾಕೆ, ಏನು ಮಾಡಬೇಕು ಎಂದು ನೋಡಲು ಚಾಟ್ ತೆರೆಯಿರಿ.",
    },
}
_THEM = {"en": "them", "te": "వాళ్ళ", "hi": "उन", "kn": "ಅವರಿ"}


def _say(key: str, language: str, **kw: str) -> str:
    return WORDS.get(language, WORDS["en"])[key].format(**kw)


def why(word: str, language: str) -> str:
    return WHY.get(language, WHY["en"])[_GROUP.get(word, "other")]


def state_words(row: dict[str, Any], events: list[dict[str, Any]], language: Language, now: datetime | None = None, stopped: str | None = None) -> str:
    """`stopped`: why a waiting message cannot go at its time (the database's outbox_outlook); no time is told then. One or two sentences from the message's own state. Nothing is guessed: "arrived" and "read" only when WhatsApp said so."""
    now = now or datetime.now(UTC)
    lang = language if language in WORDS else "en"
    name = _name_of(row) or _THEM[lang]
    status, reason = str(row.get("status") or ""), str(row.get("reason") or "")

    def at(value: Any) -> str:
        try:
            return night.said(datetime.fromisoformat(str(value).replace("Z", "+00:00")), lang, now)
        except ValueError:
            return ""

    def told(key: str, when: Any = None) -> str:
        return " ".join(_say(key, lang, name=name, when=at(when)).split())

    def failed(word: str) -> str:
        return _say("failed", lang, name=name, why=why(word, lang))

    if status == "needs_approval":
        return told("approval")
    if status == "queued" and stopped is not None:
        return _say("waits", lang, name=name, why=why(stopped, lang))
    if status == "queued":
        morning = night.goes_at(status, row.get("scheduled_for"), now)
        if morning is not None:
            return told("morning", morning.isoformat())
        due = str(row.get("scheduled_for") or "")
        try:
            ahead = (datetime.fromisoformat(due.replace("Z", "+00:00")) - now).total_seconds() if due else 0.0
        except ValueError:
            ahead = 0.0
        return told("own_phone" if ahead > 600 else "soon" if ahead > 0 and not row.get("claimed_at") else "going")
    if status == "blocked":
        return told("stopped") if reason == "owner_rejected" else failed(reason)
    if status == "failed":
        return failed(str(row.get("failure_code") or "send_failed"))
    if status != "sent":
        return told("going")
    last = {str(e.get("kind")): e for e in events}
    if "read" in last:
        return told("read", last["read"].get("at"))
    if "delivered" in last:
        return told("delivered", last["delivered"].get("at"))
    if "delivery_failed" in last:
        return failed(str(last["delivery_failed"].get("reason") or "other"))
    return told("sent", row.get("sent_at"))


def answer(runtime: Any, token: str, tenant: uuid.UUID, text: str, history: list[dict[str, Any]], language: Language) -> str | None:
    """The answer to "when will it reach him?", or None when this is not such a question (or the messages cannot be read): the turn then goes on as before."""
    q, outbox = asked(text), getattr(runtime, "outbox", None)
    if q is None or outbox is None:
        return None
    try:
        rows = outbox.recent(token, tenant, RECENT)
        row = find(rows, history, q)
        if row is None:
            return _say("none", language) if q.message_named and not q.name else None
        events = outbox.list_events(token, tenant, [uuid.UUID(str(row["id"]))]) if row.get("status") == "sent" else []
        stopped = outbox.outlook(token, tenant, [uuid.UUID(str(row["id"]))]).get(str(row["id"])) if row.get("status") == "queued" else None
        return state_words(row, events, language, stopped=stopped)
    except Exception as exc:   # the class only: a question about a message never fails the turn
        logger.warning("message when: the messages could not be read: %s", exc.__class__.__name__)
        return None


def send_now(runtime: Any, ctx: Any, history: list[dict[str, Any]], language: Language) -> tuple[str, dict[str, Any] | None] | None:
    """"Send it now" about the message the last answers announced: the same step as the button (app/outbox/routes.py `send_now`), and the message's state after it. None when no such message is there: the turn goes on as before."""
    from app.outbox.errors import OutboxStateError
    from app.outbox.routes import send_now as release
    from app.turns.act import _card

    outbox = getattr(runtime, "outbox", None)
    if outbox is None:
        return None
    token, tenant = ctx.principal.token, ctx.tenant.id
    try:
        row = _of_this_talk(outbox.recent(token, tenant, RECENT), history)
        last = next((_tight(h.get("body")) for h in reversed(history) if h.get("role") != "user"), "")
        if row is None or _tight(_name_of(row)) not in last:   # the last answer is about somebody or something else: "it" is not this message
            return None
        message_id = uuid.UUID(str(row["id"]))
        try:
            release(runtime, ctx, message_id)
        except OutboxStateError:
            pass   # undone, waiting for an approval, or for the owner's own WhatsApp: the state says which
        row = {**row, **(outbox.get_message(token, tenant, message_id) or {})}
        stopped = outbox.outlook(token, tenant, [message_id]).get(str(message_id)) if row.get("status") == "queued" else None
    except Exception as exc:
        logger.warning("message when: send now failed: %s", exc.__class__.__name__)
        return None
    status = str(row.get("status") or "")
    morning = night.goes_at(status, row.get("scheduled_for")) if stopped is None else None
    text = str(row.get("body") or "").split("\n\n")[0][:300]
    card = _card(message_id, _name_of(row) or "", text, status, goes_at=morning) if status == "sent" or morning is not None else None
    return state_words(row, [], language, stopped=stopped), card
