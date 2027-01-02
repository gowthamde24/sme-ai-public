"""Real school sending, the set-up half (2 Jan 2027, docs/contracts/school-messages.md "Real school sending"): the school's WhatsApp templates per message kind AND language on its own account.

    GET  /v1/tenants/{t}/institution/school-sending                  Owner/Admin/Sales  -> set-up status: demo or real, WhatsApp connected, ready or what is missing, per kind and language
    GET  /v1/tenants/{t}/institution/school-templates                Owner/Admin/Sales  -> one row per kind and language (ours where the school has none yet: status "none")
    PUT  /v1/tenants/{t}/institution/school-templates/draft          Owner/Admin        {kind, language, body?} -> a draft of our words, or "Change the wording" of a refused one
    POST /v1/tenants/{t}/institution/school-templates/submit         Owner/Admin strong {kind, languages, confirm?} -> each language to Meta on the school's account, one answer per language

The words are shown and taken with NAMED blanks ({school}, {date} ...): the same number means another field in another language, so the server numbers them per language.
`usable` (approved AND still utility) is what counts, never `status` alone: Meta may make a template marketing when it reviews it.
Nothing here sends a message. A demo business never reaches Meta. Meta's refusals are kept as its closed reason code, never its prose."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from app.auth.deps import Runtime, TenantContext, get_runtime, require_tenant_role
from app.crm.repository import ConflictError
from app.education import school_templates
from app.errors import ApiError
from app.tenancy.models import Role
from app.tenancy.repository import InvalidInput, RepositoryError
from app.whatsapp import routes as wa_routes
from app.whatsapp.repository import WhatsAppStateError

router = APIRouter(prefix="/v1/tenants/{tenant_id}/institution", tags=["school"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
Reader = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN, Role.SALES))]
OwnerAdmin = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN))]
OwnerAdminStrong = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN, strong=True))]

KindIn = Literal["fee_due", "exam", "event", "holiday", "ptm", "info"]
LangIn = Literal["en", "te", "hi", "kn", "ta", "ml", "mr"]   # a language the school's parents may use; school templates exist in en/te/hi/kn
ALREADY = ("submitted", "approved")


class DraftIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: KindIn
    language: Literal["en", "te", "hi", "kn"]
    body: str | None = Field(default=None, max_length=4000)   # named blanks; None: our ready-made words


class SubmitIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: KindIn
    languages: list[LangIn] = Field(min_length=1, max_length=7)
    confirm: bool = False


def _usable(row: dict[str, Any] | None) -> bool:
    """A row the runner may send with: approved by Meta and still a utility template."""
    return row is not None and row.get("status") == "approved" and row.get("category") == "utility"


def _shown(row: dict[str, Any]) -> dict[str, Any]:
    """A row as the web gets it: the words with named blanks, and whether the runner may use it."""
    return {**row, "body": school_templates.named(str(row["body"]), list(row["blanks"])), "usable": _usable(row)}


def _rows(wa: Any, ctx: TenantContext) -> dict[tuple[str, str], dict[str, Any]]:
    return {(str(r["kind"]), str(r["language"])): r for r in wa.repository.school_template_list(ctx.principal.token, ctx.tenant.id)}


def _none_row(kind: str, language: str) -> dict[str, Any]:
    body, blanks = school_templates.ready(kind, language)
    return {"kind": kind, "language": language, "source": "ready", "edited": False, "template_id": None, "name": f"school_{kind}", "status": "none", "reject_code": None,
            "previous_reject_code": None, "category": "utility", "body": body, "blanks": list(blanks)}


@router.get("/school-sending")
def school_sending(ctx: Reader, runtime: RuntimeDep) -> dict[str, Any]:
    """The set-up status in one read (contract section 1). `default_language` is the school's first parent language even when we have no templates in it (Tamil: those parents need a choice)."""
    wa = wa_routes._wa(runtime)
    facts = wa.repository.school_sending_facts(ctx.principal.token, ctx.tenant.id)
    account = wa.repository.account_get(ctx.principal.token, ctx.tenant.id)
    connected = bool(account.get("configured")) and account.get("number_moved") is not True and account.get("status") != "disabled"
    parent_languages = [str(x) for x in facts.get("parent_languages") or []]
    ours = [x for x in parent_languages if x in school_templates.LANGUAGES]
    rows = _rows(wa, ctx)
    kinds: list[dict[str, Any]] = [{"kind": k, "languages": [{"language": lang, "status": (rows.get((k, lang)) or {}).get("status", "none"), "source": (rows.get((k, lang)) or {}).get("source"),
                                                              "usable": _usable(rows.get((k, lang)))} for lang in ours]} for k in school_templates.KINDS]
    if facts.get("demo"):
        sending = "demo"
    elif not facts.get("real_on"):
        sending = "not_available_yet"
    elif not connected:
        sending = "needs_whatsapp"
    elif not any(lang["usable"] for k in kinds for lang in k["languages"]):
        sending = "needs_template"
    else:
        sending = "ready"
    return {"mode": "demo" if facts.get("demo") else "real", "whatsapp": {"connected": connected, "display_phone": account.get("display_phone") if connected else None},
            "sending": sending, "parent_languages": parent_languages, "default_language": parent_languages[0] if parent_languages else None, "kinds": kinds}


@router.get("/school-templates")
def school_template_list(ctx: Reader, runtime: RuntimeDep) -> dict[str, Any]:
    """One row per kind and language: the school's live row, else our ready-made words with status "none" (contract section 3)."""
    wa = wa_routes._wa(runtime)
    rows = _rows(wa, ctx)
    return {"items": [_shown(rows.get((k, lang)) or _none_row(k, lang)) for k in school_templates.KINDS for lang in school_templates.LANGUAGES]}


@router.put("/school-templates/draft")
def school_template_draft(body: DraftIn, ctx: OwnerAdmin, runtime: RuntimeDep) -> dict[str, Any]:
    """Save a draft of our words for this kind and language, or the school's changed words ("Change the wording" of a refused, paused or disabled one). Every blank stays (contract section 9)."""
    wa = wa_routes._wa(runtime)
    words, blanks = school_templates.ready(body.kind, body.language)
    ours = school_templates.named(words, blanks)
    text = body.body.strip() if body.body is not None else ours
    problem = school_templates.wording_problem(text, blanks)
    if problem is not None:
        raise ApiError(422, problem, "The words cannot be saved: keep every blank like {date} once, not at the start or the end, and not two side by side.")
    numbered, order = school_templates.numbered(text)
    try:
        row = wa.repository.school_template_save(ctx.principal.token, ctx.tenant.id, body.kind, body.language, numbered, list(order), text != ours)
    except WhatsAppStateError as exc:
        raise ApiError(409, "template_approved_locked", "These words are with WhatsApp or approved; they cannot be changed now.") from exc
    except ConflictError as exc:
        raise ApiError(409, "template_name_taken", "This business already has a WhatsApp template with this name.") from exc
    except InvalidInput as exc:
        raise ApiError(422, "template_not_clean", "WhatsApp would not accept these words.") from exc
    return _shown(row)


def _submit_one(wa: Any, ctx: TenantContext, account: dict[str, Any], token: str, kind: str, lang: str, row: dict[str, Any] | None) -> dict[str, Any]:
    """One language to Meta. Never raises: whatever goes wrong is this language's answer, and the other languages still go."""
    try:
        if row is None:
            words, blanks = school_templates.ready(kind, lang)
            row = wa.repository.school_template_save(ctx.principal.token, ctx.tenant.id, kind, lang, words, list(blanks), False)
        if row.get("status") in ALREADY:
            return {"language": lang, "result": "already", "code": None}
        if row.get("status") != "draft":   # refused, paused or disabled: the same words would be refused again
            return {"language": lang, "result": "failed", "code": "needs_new_wording"}
        template = {"id": row["template_id"], "name": row["name"], "meta_name": None, "language": lang, "category": "utility", "purpose": "school", "body": row["body"], "blanks": row["blanks"]}
        why, _renamed = wa_routes._to_meta(wa, ctx, account, token, template)
    except RepositoryError as exc:
        now = _rows(wa, ctx).get((kind, lang))   # a second press at the same moment: the first one already took this language to Meta
        if now is not None and now.get("status") in ALREADY:
            return {"language": lang, "result": "already", "code": None}
        return {"language": lang, "result": "failed", "code": "state_changed" if isinstance(exc, WhatsAppStateError) else "not_saved"}
    if why is None:
        return {"language": lang, "result": "submitted", "code": None}
    code = "meta_unavailable" if why.get("code") in ("unavailable", "rate_limited") else str(why.get("code") or "refused")
    return {"language": lang, "result": "failed", "code": code}


@router.post("/school-templates/submit")
def school_template_submit(body: SubmitIn, ctx: OwnerAdminStrong, runtime: RuntimeDep) -> dict[str, Any]:
    """Send this kind's chosen languages to Meta on the school's own account, one answer per requested language, in the order asked (contract section 4).
    A language without a row gets our draft first. Safe to press again: the same name with the same words at Meta counts as submitted, never a second template."""
    wa = wa_routes._wa(runtime)
    facts = wa.repository.school_sending_facts(ctx.principal.token, ctx.tenant.id)
    if facts.get("demo"):
        raise ApiError(409, "not_available_yet", "A test business never sends anything to WhatsApp.")
    used = [str(x) for x in facts.get("parent_languages") or []]
    asked = list(dict.fromkeys(body.languages))
    if not any(x in used and x in school_templates.LANGUAGES for x in asked):
        raise ApiError(422, "language_not_used", "Choose the languages your parents use (the school profile).")
    try:
        account, token = wa_routes._meta_account(wa, ctx)
    except ApiError as exc:
        raise ApiError(409, "whatsapp_not_connected", "Connect the school's WhatsApp first.") from exc
    wa_routes._confirmed(wa, ctx, wa_routes.ConfirmIn(confirm=body.confirm))
    rows = _rows(wa, ctx)
    results: list[dict[str, Any]] = []
    for lang in asked:
        if lang not in used:
            results.append({"language": lang, "result": "failed", "code": "language_not_used"})
        elif lang not in school_templates.LANGUAGES:
            results.append({"language": lang, "result": "failed", "code": "language_not_available"})
        else:
            results.append(_submit_one(wa, ctx, account, token, body.kind, lang, rows.get((body.kind, lang))))
    return {"results": results}
