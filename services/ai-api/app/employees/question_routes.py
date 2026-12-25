# ruff: noqa: E501
"""Questions made from the job of a new employee (25 Dec 2026; docs/contracts/employees.md, "Questions made from the job"). Behind EMPLOYEE_QUESTIONS, EMPLOYEE_COPY and EMPLOYEES (404 while one is off).
  POST /v1/tenants/{t}/employees/copy/questions  Owner/Admin: {job, language} -> {questions: [{code, kind, question, example}]}, at most three, nothing is saved
  POST /v1/tenants/{t}/employees/copy/answers    Owner/Admin: {language, answers: [{code, answer} | {code: "price", item, rupees}]} -> {results: [{code, saved, reason, calls}]}
An answer belongs to the SHOP: it goes to the shared notes (one line under "Common questions") or, a price, to "What you sell", so every employee knows it. The same answer again changes nothing twice.
NOTE: no `from __future__ import annotations` (request models are attached to the endpoint signatures at registration time)."""

import logging
import uuid
from typing import Annotated, Any

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.assistant_context import rules as notes_rules
from app.assistant_context.rules import MAX_NOTES
from app.auth.deps import Runtime, TenantContext
from app.employees import copies
from app.employees import job_questions as jq
from app.employees.copy_routes import _on, _shop
from app.employees.routes import OwnerAdmin, OwnerAdminStrong, RuntimeDep, _json
from app.errors import ApiError, not_found
from app.not_answered import questions as q
from app.not_answered.routes import _on_calls
from app.sell_lists.repository import ListRefused
from app.telephony import fact_pack
from app.tenancy.models import Role
from app.tenancy.repository import Forbidden, TokenRejected

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/tenants/{tenant_id}/employees/copy", tags=["employees"])
LIST_NAME = {"en": "Prices", "te": "ధరలు", "hi": "कीमतें", "kn": "ಬೆಲೆಗಳು"}


class JobIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    job: Annotated[str, StringConstraints(max_length=500)]
    language: jq.Lang = "en"


class OneAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: Annotated[str, StringConstraints(pattern=r"^[a-z_]{1,30}$")]
    answer: Annotated[str, StringConstraints(max_length=q.MAX_ANSWER)] | None = None
    item: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)] | None = None
    rupees: Annotated[int, Field(ge=1, le=100_000_000)] | None = None


class AnswersIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    language: jq.Lang = "en"
    answers: Annotated[list[OneAnswer], Field(min_length=1, max_length=jq.AT_MOST)]


def _open(runtime: Runtime) -> None:
    _on(runtime)
    if not getattr(runtime, "employee_questions", False):
        raise not_found()


def _school(runtime: Runtime, ctx: TenantContext) -> bool:
    return runtime.tasks is not None and runtime.tasks.is_school(runtime, ctx.principal.token, ctx.tenant.id)


def _told(raw: dict[str, Any]) -> tuple[list[str], bool]:
    """The lines a call has of this business (without headings that hold nothing), and whether it can say a price."""
    facts = fact_pack.build({k: v for k, v in raw.items() if k != "orders"}).facts
    lines = [f["text"] for f in facts if f["kind"] not in ("business", "names")]
    lines += [line for line in str(raw.get("notes") or "").splitlines() if q.is_answer(line) or not fact_pack.is_heading(line)]
    return lines, any(f["kind"] == "price" for f in facts)


@router.post("/questions")
def questions(body: JobIn, ctx: OwnerAdmin, runtime: RuntimeDep) -> JSONResponse:
    _open(runtime)
    read = getattr(runtime.assistant_knows, "fact_pack", None)
    if read is None or runtime.assistant_context is None:
        return _json({"questions": []})
    try:
        told, has_price = _told(read(ctx.principal.token, ctx.tenant.id))
        school = _school(runtime, ctx)
    except TokenRejected:
        raise
    except Exception as exc:  # noqa: BLE001 - what is known cannot be read: nothing is asked twice, the form goes on without questions
        logger.info("job questions: what the business told was not read (%s)", exc.__class__.__name__)
        return _json({"questions": []})
    business, _, held = _shop(runtime, ctx)
    no_price = has_price or school or getattr(runtime, "sell_lists", None) is None or ctx.role != Role.OWNER or "prices" in held or "prices" in copies.rules_in([body.job])
    leave = {jq.PRICE} if no_price else set()
    if school:   # a question whose answer a school's notes would refuse
        leave |= {t.code for t in jq.catalogue().topics.values() if notes_rules.school_problem(" ".join([*t.ask.values(), *t.eg.values()]))}
    return _json({"questions": [jq.asked(t, body.language) for t in jq.choose(body.job, business, told, leave)]})


def _result(code: str, reason: str | None = None, calls: str | None = None) -> dict[str, Any]:
    return {"code": code, "saved": reason is None, "reason": reason, "calls": calls}


@router.post("/answers")
def answers(body: AnswersIn, ctx: OwnerAdminStrong, runtime: RuntimeDep) -> JSONResponse:
    _open(runtime)
    topics = jq.catalogue().topics
    if len({a.code for a in body.answers}) != len(body.answers) or any(a.code not in topics for a in body.answers):
        raise ApiError(422, "validation_error", "Answer each question once.")
    if runtime.assistant_context is None:
        raise ApiError(503, "assistant_context_unavailable", "The assistant's notes are not available right now.")
    school = _school(runtime, ctx)
    out: dict[str, dict[str, Any]] = {}
    lines: list[tuple[str, str, str]] = []
    for a in body.answers:
        if a.code == jq.PRICE:
            continue
        question = topics[a.code].ask[body.language]
        text = q.tidy_answer(a.answer or "", question)
        if not q.plain(text):
            out[a.code] = _result(a.code, "empty")
        elif q.forbidden(text):
            out[a.code] = _result(a.code, "not_allowed")
        elif school and notes_rules.school_problem(q.line_of(question, text)):
            out[a.code] = _result(a.code, "not_for_schools")
        else:
            lines.append((a.code, question, text))
    if lines:
        saved = _save(runtime, ctx, lines, body.language)
        for code, question, _ in lines:
            out[code] = _result(code, calls=_on_calls(runtime, ctx, question)) if code in saved else _result(code, "notes_full")
    price = next((a for a in body.answers if a.code == jq.PRICE), None)
    if price is not None:
        out[jq.PRICE] = _result(jq.PRICE, "not_for_schools") if school else _price(runtime, ctx, price, body.language)
    return _json({"results": [out[a.code] for a in body.answers]})


def _save(runtime: Runtime, ctx: TenantContext, lines: list[tuple[str, str, str]], language: str) -> set[str]:
    """All of them in ONE version of the notes; the codes that found room."""
    context: Any = runtime.assistant_context
    for attempt in (1, 2):   # somebody saved the notes in the same moment: once more on the new ones
        current = context.get(ctx.principal.token, ctx.tenant.id)
        notes, saved = current.notes, set()
        for code, question, text in lines:
            longer = q.written(notes, question, text, language)
            if len(longer) <= MAX_NOTES:
                notes = longer
                saved.add(code)
        if notes == current.notes:
            return saved
        try:
            context.save(runtime, ctx, notes, current.version)
            return saved
        except ApiError as exc:
            if exc.code != "context_changed" or attempt == 2:
                raise
    return set()


def _price(runtime: Runtime, ctx: TenantContext, a: OneAnswer, language: str) -> dict[str, Any]:
    """One item with its amount in a list of the owner's own whose usual price is said once ("Rs 500", not "a month"); a business with no such list gets one."""
    repo = getattr(runtime, "sell_lists", None)
    if not a.item or a.rupees is None:
        return _result(jq.PRICE, "empty")
    if repo is None or ctx.role != Role.OWNER:
        return _result(jq.PRICE, "only_owner")
    token, tenant = ctx.principal.token, ctx.tenant.id
    try:
        own = [x for x in repo.lists(token, tenant).get("lists") or [] if not x.get("builtin")]
        found = next(((x, key) for x in sorted(own, key=lambda x: not x.get("is_main")) if (key := _price_column(x))), None)
        if found is None:
            made = repo.create(token, tenant, uuid.uuid4(), LIST_NAME[language], "services")
            found = (made, _price_column(made) or "price")
        repo.rows_import(token, tenant, uuid.UUID(str(found[0]["id"])), [{"name": a.item, "cells": {found[1]: a.rupees * 100}}], None, None)
    except ListRefused as exc:
        logger.info("job questions: the price was not saved (%s)", exc.reason)
        return _result(jq.PRICE, "list_full" if exc.reason in ("list_limit", "row_limit") else "not_saved")
    except Forbidden:
        return _result(jq.PRICE, "only_owner")
    return _result(jq.PRICE, calls="yes")


def _price_column(one: dict[str, Any]) -> str | None:
    return next((str(c["key"]) for c in one.get("columns") or [] if c.get("role") == "price" and c.get("quote_default") and c.get("billing_period") == "one_time"), None)
