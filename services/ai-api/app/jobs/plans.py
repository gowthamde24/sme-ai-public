"""The plan card of "New team member" (jobs contract 1.0 sections 3, 4 and 14; 1.1 part 1 sections 1, 2 and 8; docs/contracts/jobs-plan.md).

A plan is a PREVIEW: what a job of one kind would do for this workspace, worked out again from the database each time it is shown (who can be reached and why the others are left out, the line that is really said, the hours,
the cost). It starts nothing, and it is never a permission: Start checks again.

Start goes only through the functions the old screens use, with the caller's own token (the database decides who may):
  answer_calls   the assistant's own Go live (it only answers people who call)
  researcher     a Lead Finder search is PLANNED and waits: 409 approval_needed, kind `search`; nothing is searched or spent
  offers         an offer campaign is DRAFTED and waits: 409 approval_needed, kind `offer`; nothing is sent
  speed_to_lead, followups, store_visits
                 set up before (the Owner's OK was given then): the same Resume as the job's page. Never set up: 409 approval_needed, kind `rule`, with the job's own id. The rule, the follow-up policy and the visit hours are
                 the Owner's to save on their own screens: saving one IS the approval, so nothing here saves one.
Nothing in this file dials, sends, or approves."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import math
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from app.errors import ApiError
from app.jobs import catalogue, control, detail, listing, packdata, templates
from app.jobs.plain_words import times_of
from app.jobs.trust import REFUSALS, JobsRefused
from app.rpc_base import RpcClient
from app.tenancy.models import Role

logger = logging.getLogger("app.jobs.plans")
_NAMESPACE = uuid.UUID("8f0b7a52-6d0e-4c39-9a57-2f5f2f8f4c11")
LANGUAGES = ("en", "te", "hi", "kn")
RESULTS = (5, 10, 20)
FIT_BARS = (60, 70, 80, 90)
CALL_MINUTES = 1.5            # the contract's default length of a call, in minutes
QUIET_FROM, QUIET_TO = 21 * 60, 9 * 60   # a test call or message is refused outside 09:00 to 21:00 India time
AREA_MAX = 60
CALL_KINDS = ("speed_to_lead", "answer_calls")
BASIS = {"speed_to_lead": "enquired_calls", "followups": "consented_messages", "store_visits": "consented_messages", "offers": "said_yes_offer", "answer_calls": "none", "researcher": "none"}
# the title of a kind when the business type has no job template of it (English: a template's own title is used whenever there is one)
TITLES = {"speed_to_lead": "Call every new enquiry right away", "answer_calls": "Answer calls", "followups": "Follow up with customers", "store_visits": "Book and remind visits", "offers": "Send an offer to customers who said yes",
          "researcher": "Find new customers"}
# "call each new enquiry within ..." when the sentence asked for a time (22 Dec 2026: "within an hour" came back titled "right away"); 0 keeps the template's own title
_SOON = {"en": "Call every new enquiry within {w}", "te": "ప్రతి కొత్త ఎంక్వైరీకి {w} కాల్ చేయండి", "hi": "हर नई इन्क्वायरी को {w} कॉल करें", "kn": "ಪ್ರತಿ ಹೊಸ ಎನ್‌ಕ್ವೈರಿಗೆ {w} ಕಾಲ್ ಮಾಡಿ"}
_SOON_WORDS = {
    "en": {30: "half an hour", 60: "an hour", 120: "2 hours", 1: "a minute"},
    "te": {30: "అర గంటలో", 60: "ఒక గంటలో", 120: "రెండు గంటల్లో", 1: "ఒక నిమిషంలో"},
    "hi": {30: "आधे घंटे में", 60: "एक घंटे में", 120: "दो घंटे में", 1: "एक मिनट में"},
    "kn": {30: "ಅರ್ಧ ಗಂಟೆಯೊಳಗೆ", 60: "ಒಂದು ಗಂಟೆಯೊಳಗೆ", 120: "ಎರಡು ಗಂಟೆಯೊಳಗೆ", 1: "ಒಂದು ನಿಮಿಷದೊಳಗೆ"},
}
_SOON_MINUTES = {"en": "{n} minutes", "te": "{n} నిమిషాల్లో", "hi": "{n} मिनट में", "kn": "{n} ನಿಮಿಷದೊಳಗೆ"}


def soon_title(minutes: int, language: str) -> str | None:
    """The speed-to-lead title with the time the Owner asked for, in the plan's language (English for one we have no words in). None for 0 (right away) or a time a rule cannot hold."""
    if not 0 < minutes <= 120:
        return None
    lang = language if language in _SOON else "en"
    w = _SOON_WORDS[lang].get(minutes) or _SOON_MINUTES[lang].format(n=minutes)
    return _SOON[lang].format(w=w)


# what the job asks, for a key the web has no plan word for (the words of the job page: apps/web/i18n jobs.finds.*)
FINDS: dict[str, dict[str, str]] = {
    "need": {"en": "What they need", "te": "వాళ్ళకు ఏం కావాలి", "hi": "उन्हें क्या चाहिए", "kn": "ಅವರಿಗೆ ಏನು ಬೇಕು"},
    "quantity": {"en": "How much they need", "te": "ఎంత కావాలి", "hi": "कितना चाहिए", "kn": "ಎಷ್ಟು ಬೇಕು"},
    "when": {"en": "When they need it", "te": "ఎప్పటికి కావాలి", "hi": "कब तक चाहिए", "kn": "ಯಾವಾಗ ಬೇಕು"},
    "visit": {"en": "Whether they will visit", "te": "వస్తారా లేదా", "hi": "आएँगे या नहीं", "kn": "ಬರುತ್ತಾರೆಯೇ ಇಲ್ಲವೇ"},
    "budget_range": {"en": "Their budget", "te": "వాళ్ళ బడ్జెట్", "hi": "उनका बजट", "kn": "ಅವರ ಬಜೆಟ್"},
    "still_interested": {"en": "Whether they are still interested", "te": "ఇంకా ఆసక్తి ఉందా", "hi": "अब भी रुचि है या नहीं", "kn": "ಇನ್ನೂ ಆಸಕ್ತಿ ಇದೆಯೇ"},
}
OFFER_LABEL = {"diwali": "Diwali", "wedding_season": "Wedding season", "new_year": "New Year"}
OFFER_LABEL_PLAIN = "New arrivals"
# which of our own offer messages says what an idea is about, with the word that stands in it until the owner changes it (21 Dec 2026: every idea used "new collection" or "our festive collection is ready", nonsense for a property
# dealer or a gym). By the idea's id, the same in every business type; the draft shows the words and the owner approves them.
OFFER_MESSAGE: dict[str, tuple[str, str]] = {
    "new_listing_alert": ("new_listing_alert", "New property"), "open_house_invite": ("event_invite", "open house"), "event_invite": ("event_invite", "open house"), "new_batch_starting": ("new_batch_announcement", "classes"),
    "new_batch_or_class": ("new_batch_announcement", "classes"), "admissions_open_message": ("admissions_open", "new classes"), "festival_collection": ("festival_offer", "Diwali"), "wedding_season_reminder": ("new_collection_offer", "Wedding collection"),
}


def offer_message(template: packdata.JobTemplate | None) -> tuple[str, str]:
    """(our message, its short word). An idea with a season and no message of its own is a plain greeting: "our festive collection" is said only by a business type that has one."""
    if template is None:
        return "new_collection_offer", OFFER_LABEL_PLAIN
    if template.id in OFFER_MESSAGE:
        return OFFER_MESSAGE[template.id]
    if template.season != "none":
        return "festival_greeting", OFFER_LABEL[template.season]
    return "new_collection_offer", OFFER_LABEL_PLAIN


class PlanStore:
    """The database's door for the plan cards (migration 20261231998570). The database decides who may; the caller's token goes with every call."""

    def __init__(self, rest_url: str, anon_key: str, *, rpc: RpcClient | None = None) -> None:
        self._rpc = rpc or RpcClient(rest_url, anon_key)

    def save(self, token: str, tenant_id: uuid.UUID, plan_id: uuid.UUID, *, kind: str, template_id: str | None, language: str, area: str | None = None, results: int | None = None, fit_bar: int | None = None) -> dict[str, Any]:
        return self._rpc.object(token, "job_plan_save", {"p_tenant_id": str(tenant_id), "p_id": str(plan_id), "p_kind": kind, "p_template_id": template_id, "p_language": language, "p_area": area, "p_results": results, "p_fit_bar": fit_bar})

    def get(self, token: str, tenant_id: uuid.UUID, plan_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "job_plan_get", {"p_tenant_id": str(tenant_id), "p_id": str(plan_id)})

    def search_set(self, token: str, tenant_id: uuid.UUID, plan_id: uuid.UUID, *, area: str | None, results: int | None, fit_bar: int | None) -> dict[str, Any]:
        return self._rpc.object(token, "job_plan_search_set", {"p_tenant_id": str(tenant_id), "p_id": str(plan_id), "p_area": area, "p_results": results, "p_fit_bar": fit_bar})

    def said_set(self, token: str, tenant_id: uuid.UUID, plan_id: uuid.UUID, times: dict[str, int]) -> dict[str, Any]:
        return self._rpc.object(token, "job_plan_said_set", {"p_tenant_id": str(tenant_id), "p_id": str(plan_id), "p_within": times.get("within_minutes"), "p_from": times.get("from_minute"), "p_to": times.get("to_minute")})

    def mark_started(self, token: str, tenant_id: uuid.UUID, plan_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "job_plan_mark_started", {"p_tenant_id": str(tenant_id), "p_id": str(plan_id)})

    def audience(self, token: str, tenant_id: uuid.UUID, basis: str) -> dict[str, Any]:
        return self._rpc.object(token, "job_plan_audience", {"p_tenant_id": str(tenant_id), "p_basis": basis})

    def my_phone(self, token: str, tenant_id: uuid.UUID) -> str | None:
        """The phone the caller saved in their own profile (the only number a test call goes to)."""
        phone = self._rpc.object(token, "task_my_phone", {"p_tenant_id": str(tenant_id)}).get("phone")
        return str(phone) if phone else None


# ------------------------------------------------------------------------------------------------------------------ refusals
def expired() -> ApiError:
    return ApiError(409, "plan_expired", "This plan has expired. Say it again and we will make a new one.")


def approval_needed(ref: uuid.UUID, kind: str) -> ApiError:
    return ApiError(409, "approval_needed", "This needs the Owner's OK first. Nothing has started.", extra={"approval": {"id": str(ref), "kind": kind}})


def unknown_template() -> ApiError:
    return ApiError(422, "job_unknown_template", "That idea is not available for this business.")


def test_not_available() -> ApiError:
    return ApiError(409, "test_not_available", "A test to your own phone is not available here.")


def quiet_hours() -> ApiError:
    return ApiError(409, "quiet_hours", "Tests go out between 9 am and 9 pm India time.")


@dataclass
class Card:
    """The stored card with its template (None: this business type has none of that kind)."""

    id: uuid.UUID
    kind: str
    language: str
    template: packdata.JobTemplate | None
    area: str | None = None
    results: int | None = None
    fit_bar: int | None = None
    said: dict[str, int] | None = None   # the times of the owner's sentence as minutes (never the sentence)


def pack_of(runtime: Any, jobs: Any, token: str, tenant_id: uuid.UUID) -> packdata.PackJobs | None:
    if runtime.packs is None:
        raise ApiError(503, "packs_unavailable", "Business types are not available on this system.")
    return packdata.for_pack(str(runtime.packs.workspace_pack(token, tenant_id)["pack_id"]), jobs.directory)


def shown(pack: packdata.PackJobs | None, jobs: Any) -> list[packdata.JobTemplate]:
    """The templates the owner is shown: the payment ones only while they are switched on."""
    return [t for t in pack.templates if templates.offered(t, jobs.get_paid)] if pack is not None else []


def template_of_kind(pack: packdata.PackJobs | None, jobs: Any, kind: str) -> packdata.JobTemplate | None:
    mine = [t for t in shown(pack, jobs) if t.kind == kind]
    return next((t for t in mine if t.popular), mine[0] if mine else None)


def card_of(row: dict[str, Any], pack: packdata.PackJobs | None) -> Card:
    if row.get("expired") is not False:
        raise expired()
    template = pack.get(str(row["template_id"])) if pack is not None and row.get("template_id") else None
    return Card(uuid.UUID(str(row["id"])), str(row["kind"]), str(row["language"]), template, row.get("search_area"), row.get("search_results"), row.get("search_fit_bar"), row.get("said"))


def _safe(what: str, make: Any, default: Any) -> Any:
    try:
        return make()
    except Exception as err:   # noqa: BLE001 - a part that cannot be read is left out of the preview; Start checks again
        logger.info("job plan: %s not readable (%s)", what, type(err).__name__)
        return default


# ------------------------------------------------------------------------------------------------------------------ the parts of the card
def blockers_of(env: catalogue.Env, card: Card) -> list[str]:
    """What stands in the way, in the web's closed words. A state that cannot be read blocks nothing here."""
    out: list[str] = []
    needs = card.template.needs if card.template is not None else (("phone_number",) if card.kind in CALL_KINDS else ("whatsapp",) if card.kind != "researcher" else ())
    if card.kind in CALL_KINDS:
        phone = _safe("number", lambda: getattr(env.runtime.assistant_status.status(env.token, env.tenant_id), "phone_number_state", None), None)
        if phone in ("none", "getting_ready"):
            out.append("no_number")
        if card.kind == "speed_to_lead" and sources_of(env) == []:   # nothing can bring an enquiry in yet: there would be nobody to call and no rule to approve
            out.append("no_lead_source")
    elif "whatsapp" in needs:
        wa = env.runtime.whatsapp
        status = "none" if wa is None else _safe("whatsapp", lambda: str(wa.repository.account_get(env.token, env.tenant_id).get("status") or "none"), None)
        if status is not None and status != "active":
            out.append("no_whatsapp")
    if card.kind == "researcher":
        left = _searches(env)
        if left is not None and left["left"] == 0:
            out.append("search_limit")
        if not card.area:
            out.append("area_needed")
    return out


def _searches(env: catalogue.Env) -> dict[str, int] | None:
    """The free searches left this month and how many the plan gives; None when the plan has no monthly number (nothing is made up)."""
    per, left = _safe("searches", lambda: env.runtime.lead_finder.free_left(env.token, env.tenant_id), (None, None))
    return None if per is None or left is None else {"left": max(0, int(left)), "per_month": max(0, int(per))}


def who_of(env: catalogue.Env, store: PlanStore, kind: str) -> dict[str, Any]:
    basis = BASIS[kind]
    if basis == "none":
        return {"basis": {"code": "none", "params": {}}, "total": 0, "eligible": 0, "excluded": []}
    seen = store.audience(env.token, env.tenant_id, basis)   # a count that cannot be read is an error, never a made-up number
    return {"basis": {"code": basis, "params": {"days": 7, "count": int(seen["total"])}}, "total": int(seen["total"]), "eligible": int(seen["eligible"]), "excluded": [{"code": str(e["code"]), "count": int(e["count"])} for e in seen["excluded"]]}


SAMPLE_CUSTOMER = "Ravi"   # the sample first name of our own message templates (app/whatsapp/first_templates.SAMPLES)


# the sources whose enquiries the call gate takes as a written request (app.call_back_proof): any other (a missed call, a connection of the shop's own) would be offered here and then refused at every call
WRITTEN_SOURCES = frozenset({"website_form", "meta_lead_ads", "google_ads", "indiamart", "justdial", "99acres", "magicbricks", "housing", "sulekha", "tradeindia", "email_forward", "click_to_whatsapp"})


def sources_of(env: catalogue.Env) -> list[dict[str, str]] | None:
    """[{source, label}] of the connected ones, each once; None when they cannot be read (nothing is blocked on a guess)."""
    def read() -> list[dict[str, str]]:
        out: dict[str, str] = {}
        for row in env.runtime.lead_sources.sources(env.token, env.tenant_id):
            if row.get("status") == "active" and str(row.get("tag")) in WRITTEN_SOURCES:
                out.setdefault(str(row["tag"]), str(row.get("label") or row["tag"]))
        return [{"source": k, "label": v} for k, v in out.items()]

    return env.once("lead sources", lambda: _safe("lead sources", read, None))   # type: ignore[no-any-return]


def rule_of(env: catalogue.Env, card: Card, waits: bool) -> dict[str, Any] | None:
    """The calling rule as the Owner would save it, filled in from the card (null when one exists already): the body of POST /outreach/rules without its id, the business's calling hours (a rule has none of its own) and the hours the
    sentence asked for. It saves nothing: the Owner's own save, with the second factor, is the approval."""
    if not waits:
        return None
    sources = sources_of(env) or []
    said = card.said or {}
    hours = _safe("hours", lambda: env.runtime.outreach.policy(env.token, env.tenant_id).hours, None)
    asked = {"from_minute": said["from_minute"], "to_minute": said["to_minute"], "days": None} if "from_minute" in said and "to_minute" in said else None
    return {
        "sources": sources, "source": sources[0]["source"] if len(sources) == 1 else None, "action": "call_within_minutes", "within_minutes": int(said.get("within_minutes", 0)), "goal": "callback", "channel": "call", "language": "auto",
        "questions": [], "hours": {"days": list(hours.days), "from_minute": hours.from_minute, "to_minute": hours.to_minute, "from": hours.from_} if hours is not None else None, "asked_hours": asked,
    }


def says_of(env: catalogue.Env, card: Card, item: str | None) -> list[dict[str, str]]:
    """What a customer hears or reads first. A CALL: the line a call really starts with (the job page's own function). A MESSAGE: an offer's own words, the ones Start puts in the draft; for the others the template's sample with this
    business's name in it (the job page's line is a call's opening, which is not what a message says)."""
    kind = card.kind
    if kind == "researcher":
        return []
    if kind == "offers":
        words = offer_words(env, card)
        text = words["text"].replace("{{name}}", SAMPLE_CUSTOMER).replace("{{business}}", env.ctx.tenant.name).replace("{{label}}", words["label"])
        return [{"language": words["language"], "channel": "whatsapp", "text": text}]
    channel = "call" if kind in CALL_KINDS else "whatsapp"
    texts = (card.template.call if channel == "call" else card.template.whatsapp) if card.template is not None else {}
    if channel == "call" or not texts:
        meta = detail.meta_of(env.runtime, env.token, env.tenant_id, kind)
        helper = str(meta["custom_name"]) if meta and meta.get("custom_name") else None
        lines = [s for s in detail.says_of(env, kind, helper) if s["channel"] == "call"] if channel == "call" else []
        if lines or not texts:
            return lines
    language = card.language if card.language in texts else "en"
    assistant = _safe("assistant", lambda: env.runtime.repository.get_assistant_name(env.token, env.tenant_id), None) or "Priya"
    sample = (packdata.text_in(card.template.sample_item, language) if card.template is not None and card.template.sample_item else None) or item
    sample = packdata.item_or_fallback(sample, card.template.item_fallback if card.template is not None else packdata.GENERIC_ITEM, language)   # never an empty {item} (audit 22 Dec, item 3)
    return [{"language": language, "channel": channel, "text": packdata.fill(texts[language], business=env.ctx.tenant.name, customer=SAMPLE_CUSTOMER, item=sample, assistant=str(assistant))}]


def when_of(env: catalogue.Env, card: Card, waits: bool) -> dict[str, Any]:
    start = "after_ok" if waits else "today"
    if card.kind == "answer_calls":
        return {"start": start, "from": "00:00", "to": "23:59", "days": list(detail.DAYS), "pace_per_hour": 0}
    if card.kind == "offers":
        return {"start": start, "from": "10:00", "to": "21:00", "days": list(detail.DAYS), "pace_per_hour": 0}
    seen = detail.when_of(env, card.kind)
    calls = card.kind == "speed_to_lead"
    return {"start": start, "from": seen["from_hour"] or ("10:00" if calls else "09:00"), "to": seen["to_hour"] or "21:00", "days": seen["days"] or list(detail.DAYS), "pace_per_hour": 0}


def finds_of(env: catalogue.Env, card: Card) -> dict[str, bool]:
    """What the helper will ask once started: what is on now, and what the template asks (only the closed keys of the kind)."""
    allowed = catalogue.FINDS_OUT.get(card.kind, ())
    on = {f["key"] for f in detail.finds_out_of(card.kind, detail.meta_of(env.runtime, env.token, env.tenant_id, card.kind)) if f["enabled"]}
    wanted = set(card.template.finds_out) if card.template is not None else set()
    return {k: True for k in allowed if k in on or k in wanted}


def cost_of(env: catalogue.Env, card: Card, eligible: int) -> dict[str, Any]:
    """The minutes of the people who can be called now (a call of about a minute and a half each), against the plan's own minutes, or in rupees at the plan's rate when it includes none."""
    if card.kind == "researcher":
        searches = _searches(env)
        return {"minutes": 0, "minutes_included": 0, "minutes_used": 0, "rupees": None, "rupees_per_minute": None, **({"searches": searches} if searches is not None else {})}
    minutes = math.ceil(eligible * CALL_MINUTES) if card.kind == "speed_to_lead" else 0
    seen = detail.cost_of(env)
    included = int(seen["minutes_included"] or 0)
    pricing = env.runtime.pricing
    rate = _safe("price", lambda: next(p.rate_paise_per_minute for p in pricing.catalogue(env.token).plans if p.id == pricing.balance(env.token, env.tenant_id).plan_id), None) if card.kind in CALL_KINDS and pricing is not None else None
    rupees = math.ceil(minutes * int(rate) / 100) if rate is not None and minutes and not included else None
    # what a minute costs, also with nobody to call yet: the calls of future enquiries are paid too (the owner saw "0 calls", 21 Dec 2026); null when the rate cannot be read or the helper makes no calls
    return {"minutes": minutes, "minutes_included": included, "minutes_used": int(seen["minutes_used"]), "rupees": rupees, "rupees_per_minute": math.ceil(int(rate) / 100) if rate is not None else None}


def waits_for_ok(env: catalogue.Env, kind: str) -> bool:
    """Does Start stop at the Owner's OK? Always for a search and an offer; for the standing jobs only while they were never set up."""
    if kind in ("researcher", "offers"):
        return True
    if kind == "answer_calls":
        return False
    job = listing.read_one(env.runtime, env.token, env.tenant_id, kind)
    return job is None or job["result"]["code"] in ("not_set_up", "not_readable")


def _soon(card: Card) -> str | None:
    minutes = (card.said or {}).get("within_minutes")
    return soon_title(minutes, card.language) if card.kind == "speed_to_lead" and isinstance(minutes, int) else None


def build(env: catalogue.Env, jobs: Any, card: Card, *, item: str | None) -> dict[str, Any]:
    """The Plan of the contract, worked out now."""
    kind = card.kind
    who = who_of(env, jobs.plans, kind)
    out: dict[str, Any] = {
        "plan_id": str(card.id), "expires_in_minutes": 30,
        "kind": kind,   # which team member the card is for (21 Dec 2026; null for an unclear sentence)
        "title": (_soon(card) or (packdata.text_in(card.template.title, card.language) if card.template is not None else TITLES[kind]))[:160],
        "who": who,
        "says": says_of(env, card, item),
        "when": when_of(env, card, waits_for_ok(env, kind)),
        "finds_out": [{"key": k, "text": packdata.text_in(FINDS[k], card.language)} for k in finds_of(env, card)],
        "cost": cost_of(env, card, who["eligible"]),
        "primary": "start",
        "alternatives": [],   # "send those a WhatsApp instead" has nothing behind it yet: it is never offered
        "blockers": [{"code": b} for b in blockers_of(env, card)],
        "test_available": can_test(env, jobs, kind),
        "rule": rule_of(env, card, waits_for_ok(env, kind)) if kind == "speed_to_lead" else None,
    }
    if kind == "researcher":
        out["search"] = {"area": card.area or "", "results": card.results or 10, "fit_bar": card.fit_bar or 70}
    return out


def unclear() -> dict[str, Any]:
    """The sentence was not understood: a card that says so (200), with nothing kept and nothing to start."""
    return {"plan_id": f"unclear-{uuid.uuid4()}", "kind": None, "expires_in_minutes": None, "title": "", "who": {"basis": {"code": "none", "params": {}}, "total": 0, "eligible": 0, "excluded": []}, "says": [],
            "when": {"start": "today", "from": "10:00", "to": "21:00", "days": [], "pace_per_hour": 0}, "finds_out": [], "cost": {"minutes": 0, "minutes_included": 0, "minutes_used": 0, "rupees": None, "rupees_per_minute": None},
            "primary": "start", "alternatives": [], "blockers": [{"code": "unclear_who"}], "test_available": False, "rule": None}


def _nearest(value: int, options: tuple[int, ...]) -> int:
    return min(options, key=lambda o: (abs(o - value), o))


def new_card(env: catalogue.Env, jobs: Any, *, kind: str, template: packdata.JobTemplate | None, language: str, said: str | None = None) -> Card:
    """Keeps a card (30 minutes). For the Lead Finder: the area in the owner's own words, else the town of the business; the numbers of the Lead Finder's settings."""
    area: str | None = None
    results: int | None = None
    fit: int | None = None
    if kind == "researcher":
        finder = env.runtime.lead_finder
        if finder is None:
            raise ApiError(409, "lead_finder_off", "Finding new customers is switched off right now.")
        from app.lead_finder import intent

        if said is not None and intent.names_individuals(said):
            from app.lead_finder.service import individuals_not_allowed

            raise individuals_not_allowed(finder.data_for(env.token, env.tenant_id))
        settings = finder.settings(env.token, env.tenant_id)   # the refusal of a business that never has it, or of the switch, is the answer
        area = (intent.area_of(said) if said is not None else None) or _safe("town", lambda: env.runtime.workspace.profile(env.token, env.tenant_id).get("town"), None)
        area = " ".join(str(area).split())[:AREA_MAX].strip() or None if area else None
        results, fit = _nearest(int(settings.results_per_search), RESULTS), _nearest(int(settings.fit_bar), FIT_BARS)
    row = jobs.plans.save(env.token, env.tenant_id, uuid.uuid4(), kind=kind, template_id=template.id if template is not None else None, language=language, area=area, results=results, fit_bar=fit)
    times = times_of(said) if said and kind == "speed_to_lead" else {}
    if times:
        row = jobs.plans.said_set(env.token, env.tenant_id, uuid.UUID(str(row["id"])), times)
    return Card(uuid.UUID(str(row["id"])), kind, language, template, row.get("search_area"), row.get("search_results"), row.get("search_fit_bar"), row.get("said"))


# ------------------------------------------------------------------------------------------------------------------ Start
def _cannot(blockers: list[str]) -> ApiError:
    return ApiError(409, "job_not_set_up", "This cannot start yet: something it needs is missing.", extra={"blockers": blockers})


def _keep_what_it_asks(env: catalogue.Env, card: Card) -> None:
    """The questions the card showed, on the job's own row (the same function as the job page). Only what is not on already."""
    trust = getattr(env.runtime.jobs, "trust", None)
    wanted = finds_of(env, card)
    now = {f["key"] for f in detail.finds_out_of(card.kind, detail.meta_of(env.runtime, env.token, env.tenant_id, card.kind)) if f["enabled"]}
    missing = {k: True for k in wanted if k not in now}
    if trust is None or not missing:
        return
    try:
        row = trust.meta_ensure(env.token, env.tenant_id, card.kind)
        trust.meta_set_finds_out(env.token, env.tenant_id, uuid.UUID(str(row["id"])), missing)
    except JobsRefused as refused:
        status, code, message = REFUSALS[refused.code]
        raise ApiError(status, code, message) from None


def _start_search(env: catalogue.Env, card: Card) -> uuid.UUID:
    """The search is planned with the card's own id behind it, so pressing Start twice is one search. Nothing is searched before the Owner's OK."""
    from app.lead_finder import packdata as finder_data
    from app.lead_finder.models import PlanIn, SettingsIn

    finder = env.runtime.lead_finder
    data: finder_data.PackLeadFinder = finder.data_for(env.token, env.tenant_id)
    settings = finder.settings(env.token, env.tenant_id)
    changes: dict[str, int] = {}
    if card.fit_bar is not None and card.fit_bar != settings.fit_bar:
        changes["fit_bar"] = card.fit_bar
    if card.results is not None and card.results > settings.results_per_search:
        changes["results_per_search"] = card.results   # a search never brings more than the setting: the owner chose more on the card
    if changes:
        finder.set_settings(env.token, env.tenant_id, SettingsIn(**changes))
    query = data.default_query.get("en") or "shops"
    out = finder.plan(env.token, env.tenant_id, PlanIn(query=query, area=card.area, max_results=card.results, language=card.language), search_id=uuid.uuid5(_NAMESPACE, f"search:{card.id}"))   # type: ignore[arg-type]
    return uuid.UUID(str(out.id))


def _offer_label(card: Card) -> str:
    """The short word of the message: the idea's own sample item where it fits ("Silk sarees"), else the message's own word."""
    from app.whatsapp.first_templates import offer_label_problem

    name, word = offer_message(card.template)
    item = " ".join((card.template.sample_item.get("en") or "").split()) if card.template is not None else ""
    label = item[:1].upper() + item[1:] if item and name == "new_collection_offer" and word == OFFER_LABEL_PLAIN else word
    return label if offer_label_problem(label) is None else word


def offer_words(env: catalogue.Env, card: Card) -> dict[str, str]:
    """Which of our offer templates the draft uses, in which language, its words and its short label: what the card shows is what Start drafts."""
    from app.whatsapp import first_templates

    main = str(_safe("language", lambda: catalogue._assistant(env).settings.main_language, "en"))
    name = offer_message(card.template)[0]
    ready = {d["language"]: d for d in first_templates.drafts() if d["name"] == name}
    language = main if main in ready else "en"
    return {"name": name, "language": language, "label": _offer_label(card), "text": ready[language]["body"].replace("{{1}}", "{{name}}").replace("{{2}}", "{{business}}").replace("{{3}}", "{{label}}")}


def _start_offer(env: catalogue.Env, card: Card, now: datetime) -> uuid.UUID:
    """An offer campaign as a DRAFT, through the campaign screen's own functions, with the card's own id behind it (Start twice is one draft): the words the card showed, the customers who said yes, tomorrow at 10 am. The Owner reads
    it, changes it and approves it on the campaign's own page; until then nothing is planned or sent."""
    repo = env.runtime.campaigns
    if repo is None:
        raise ApiError(503, "campaigns_unavailable", "Campaigns are not available right now.")
    words = offer_words(env, card)
    rows = _safe("templates", lambda: env.runtime.whatsapp.repository.template_list(env.token, env.tenant_id), [])
    approved = next((str(r["id"]) for r in rows if r.get("name") == words["name"] and r.get("language") == words["language"] and r.get("status") == "approved"), None)
    cid = uuid.uuid5(_NAMESPACE, f"offer:{card.id}")
    title = (packdata.text_in(card.template.title, card.language) if card.template is not None else TITLES["offers"])[:80]
    repo.save(env.token, {"p_campaign_id": str(cid), "p_tenant_id": str(env.tenant_id), "p_name": title, "p_kind": "offer", "p_language": words["language"], "p_wa_template_id": approved, "p_message_text": words["text"],
                          "p_steps": [{"offset_days": 0, "time": "10:00"}], "p_call_after_step": None, "p_call_wait_hours": 24})
    repo.offer_set(env.token, env.tenant_id, cid, words["label"], 1)
    tomorrow = (now.astimezone(catalogue.IST) + timedelta(days=1)).date()
    _safe("offer people", lambda: repo.recipients_add_consented(env.token, env.tenant_id, cid, tomorrow, None), None)   # nobody yet: the draft says what is missing
    return cid


def waiting_offer(env: catalogue.Env) -> uuid.UUID | None:
    """An offer that is a draft already: one tap on the suggestion again leads to it, never to a second draft."""
    rows = _safe("offers", lambda: env.runtime.campaigns.list_campaigns(env.token, env.tenant_id, "draft", 50, None), [])
    return next((uuid.UUID(str(r["id"])) for r in rows if r.get("kind") == "offer" and r.get("status") == "draft"), None)


def start(env: catalogue.Env, jobs: Any, card: Card) -> uuid.UUID:
    """The job's id when it is on now; else ApiError (409 approval_needed when it waits for the Owner's OK). Everything is checked again: the card is never a permission."""
    kind = card.kind
    blockers = [b for b in blockers_of(env, card) if b != "search_limit"]   # (a used-up search is refused by the Lead Finder itself, with its own word)
    if blockers:
        raise _cannot(blockers)
    if kind == "researcher":
        raise approval_needed(_start_search(env, card), "search")
    if kind == "offers":
        raise approval_needed(_start_offer(env, card, jobs.clock()), "offer")
    ref = listing.job_id(env.tenant_id, kind)
    waits = waits_for_ok(env, kind)
    _keep_what_it_asks(env, card)
    if waits:
        raise approval_needed(ref, "rule")
    control.set_enabled(env.runtime, env.token, env.tenant_id, kind, True)
    job = listing.read_one(env.runtime, env.token, env.tenant_id, kind)
    if job is not None:
        listing.overlay(job, listing.metas_of(env.runtime, env.token, env.tenant_id), {})
    if job is None or not job["enabled"]:   # a limit or the plan holds it: a tap does not lift that, and it is never said to have started
        raise _cannot([job["result"]["code"]] if job is not None else [])
    return ref


# ------------------------------------------------------------------------------------------------------------------ the test, to the owner's own phone
def in_quiet_hours(now: datetime) -> bool:
    local = (now if now.tzinfo else now.replace(tzinfo=UTC)).astimezone(catalogue.IST)
    minute = local.hour * 60 + local.minute
    return minute >= QUIET_FROM or minute < QUIET_TO


def can_test(env: catalogue.Env, jobs: Any, kind: str) -> bool:
    """May the card show a Test button to THIS person? Only when a test of the plan's channel could really be placed: a call, by the Owner, to the phone in their own profile, where the phone system allows it. There is no test
    message yet. An answer we cannot read is no. The hour is not counted: at night the test says `quiet_hours`."""
    if kind not in CALL_KINDS or env.ctx.role != Role.OWNER:
        return False
    placer = getattr(getattr(env.runtime, "phone_inbound", None), "outbound", None)
    ask = getattr(placer, "can_test", None)
    if ask is None:
        return False
    own = _safe("own phone", lambda: jobs.plans.my_phone(env.token, env.tenant_id), None)
    return bool(own) and _safe("test available", lambda: bool(ask(env.token, env.tenant_id, own)), False)


def test_call(env: catalogue.Env, jobs: Any, card: Card) -> int:
    """A test call to the phone in the caller's OWN profile, through the same gate as "Place a test call". The gate decides; whatever it refuses is said plainly and nothing is dialled. Returns the minutes counted (an estimate)."""
    from app.opening.resolve import say_ai_setting
    from app.telephony.plivo_api import PlivoError
    from app.telephony.plivo_outbound import OutboundRefused
    from app.telephony.routes import _pack_tone

    if card.kind not in CALL_KINDS:
        raise test_not_available()
    if in_quiet_hours(jobs.clock()):
        raise quiet_hours()
    phone_in = env.runtime.phone_inbound
    placer = getattr(phone_in, "outbound", None) if phone_in is not None else None
    own = _safe("own phone", lambda: jobs.plans.my_phone(env.token, env.tenant_id), None) if placer is not None else None
    if placer is None or own is None:
        raise test_not_available()
    goal = packdata.text_in(card.template.title, "en") if card.template is not None else TITLES[card.kind]
    try:
        placer.place(env.token, env.tenant_id, own, approval_kind="owner_test", language=card.language, business=env.ctx.tenant.name, goal=goal, tone=_pack_tone(env.runtime, env.ctx), owner_test=True, say_ai=say_ai_setting(env.runtime, env.ctx))
    except OutboundRefused as refused:
        logger.info("job plan test call refused reason=%s", refused.reason)   # a closed word
        if refused.reason == "start_not_free":
            raise ApiError(409, "test_not_available", "The call could not be started just now, so nobody was called. Try again in a minute.") from None
        raise (quiet_hours() if refused.reason in ("outside_window", "outside_hours") else test_not_available()) from None
    except PlivoError:
        raise ApiError(502, "call_provider_failed", "The call could not be placed.") from None
    return 1


# ------------------------------------------------------------------------------------------------------------------ suggestions
def suggestions(env: catalogue.Env, jobs: Any, pack: packdata.PackJobs | None, *, language: str, item: str | None) -> list[dict[str, Any]]:
    """Up to four jobs of the business type that are not on yet. Every number is the database's own count; without one the plain reason is given."""
    out: list[dict[str, Any]] = []
    for kind in ("speed_to_lead", "followups", "store_visits", "offers"):
        template = template_of_kind(pack, jobs, kind)
        if template is None:
            continue
        job = listing.read_one(env.runtime, env.token, env.tenant_id, kind)
        if job is None or job["enabled"]:
            continue
        why: dict[str, Any] = {"code": {"speed_to_lead": "generic_speed", "followups": "generic_followups", "store_visits": "generic_visits"}.get(kind, ""), "params": {}}
        if kind == "offers":
            n = int(_safe("offer count", lambda: jobs.plans.audience(env.token, env.tenant_id, "said_yes_offer")["eligible"], 0))
            if n == 0:
                continue   # nobody said yes to offers: there is nobody to send one to
            why = {"code": "offer_yes", "params": {"n": n}}
        card = Card(uuid.uuid4(), kind, language, template)
        blocked = blockers_of(env, card)
        ready = not blocked
        if not ready:
            why = {"code": blocked[0], "params": {}}
        lines = says_of(env, card, item)
        if not lines:
            continue
        out.append({"kind": kind, "title": None, "why": why, "preview": lines[0]["text"][:600], "ready": ready})
    return out
