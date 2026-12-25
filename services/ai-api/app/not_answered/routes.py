"""Questions I couldn't answer (My assistant > Knowledge; COULD_NOT_ANSWER, 404 while it is off). Owner and Admin.

  GET  /ai-assistant/questions                    at most 20 questions, the same ones together, newest first
  POST /ai-assistant/questions/{id}/answer        {answer, language}: one line in the shop's notes; says whether a call can tell it
  POST /ai-assistant/questions/{id}/not-needed    off the list

`id` is any question of its group. The notes are read and saved through the notes' own service (versions, the school rules, the size limit). NOTE: no `from __future__ import annotations` here (the dependencies are read from the signature)."""

# ruff: noqa: E501
import logging
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, StringConstraints

from app.assistant_context.rules import MAX_NOTES
from app.auth.deps import Runtime, TenantContext, get_runtime, require_tenant_role
from app.errors import ApiError, not_found
from app.not_answered import questions as q
from app.not_answered.repository import NotAnsweredRepository
from app.tenancy.models import Role

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/tenants/{tenant_id}/ai-assistant/questions", tags=["ai-assistant"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
OwnerAdmin = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN))]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class QuestionOut(_Strict):
    id: UUID
    question: str                              # the customer's words, without who they are
    topic: str | None                          # a few English words, for a question in a script the reader does not know
    times: int                                 # how often it was asked in the last 90 days
    asked_at: datetime                         # the last time
    sources: list[Literal["call", "whatsapp"]]
    about_price: bool                          # a price is told from the price list only
    note: q.Note | None = None                 # why an answered question is back


class QuestionsOut(_Strict):
    items: list[QuestionOut]


class AnswerIn(_Strict):
    answer: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=q.MAX_ANSWER)]
    language: Literal["en", "te", "hi", "kn"] = "en"   # of the heading, when the notes have none yet


class AnswerOut(_Strict):
    question: str
    answer: str
    calls: Literal["yes", "price_list", "no_room", "unknown"]   # can a call tell it? price_list: calls say amounts from the price list only; no_room: the notes are too long


class ClosedOut(_Strict):
    closed: bool = True


def _repo(runtime: Runtime) -> NotAnsweredRepository:
    if runtime.not_answered is None:
        raise not_found()
    repo: NotAnsweredRepository = runtime.not_answered
    return repo


def _group(repo: NotAnsweredRepository, ctx: TenantContext, question_id: UUID) -> list[Any]:
    rows = repo.list(ctx.principal.token, ctx.tenant.id)
    for group in q.groups(rows):
        if any(str(r["id"]) == str(question_id) for r in group):
            return list(group)
    raise not_found()


@router.get("", response_model=QuestionsOut)
def list_questions(ctx: OwnerAdmin, runtime: RuntimeDep) -> QuestionsOut:
    from app.telephony.fact_pack import asks_price

    rows = _repo(runtime).list(ctx.principal.token, ctx.tenant.id)
    in_notes = q.answered_in(runtime.assistant_context.notes_text(ctx.principal.token, ctx.tenant.id)) if runtime.assistant_context is not None and any(r["state"] == "answered" for r in rows) else []
    items: list[QuestionOut] = []
    for group in q.groups(rows):
        shown, note = q.still_open(group, in_notes)
        if shown:
            first = group[0]
            items.append(QuestionOut(id=first["id"], question=first["question"], topic=next((r["topic"] for r in group if r.get("topic")), None), times=len(group), asked_at=first["asked_at"],
                                     sources=[s for s in ("call", "whatsapp") if any(r["source"] == s for r in group)], about_price=any(asks_price(str(r["question"])) for r in group), note=note))
    return QuestionsOut(items=items[: q.SHOWN])


@router.post("/{question_id}/answer", response_model=AnswerOut)
def answer_question(question_id: UUID, body: AnswerIn, ctx: OwnerAdmin, runtime: RuntimeDep) -> AnswerOut:
    repo = _repo(runtime)
    if runtime.assistant_context is None:
        raise ApiError(503, "assistant_context_unavailable", "The assistant's notes are not available right now.")
    group = _group(repo, ctx, question_id)
    question = str(group[0]["question"])
    answer = q.tidy_answer(body.answer, question)
    if len(answer) < 2:
        raise ApiError(422, "validation_error", "Type an answer first.")
    if q.forbidden(answer):
        raise ApiError(422, "answer_not_allowed", "The assistant may not say that. It never asks for an OTP, a password or a card number, and never says that it is not an AI.")
    for attempt in (1, 2):   # somebody saved the notes in the same moment: once more on the new ones
        current = runtime.assistant_context.get(ctx.principal.token, ctx.tenant.id)
        notes = q.written(current.notes, question, answer, body.language)
        if len(notes) > MAX_NOTES:
            raise ApiError(422, "notes_full", "Your notes are full (20,000 characters). Shorten them, then save the answer again.")
        try:
            runtime.assistant_context.save(runtime, ctx, notes, current.version)
            break
        except ApiError as exc:
            if exc.code != "context_changed" or attempt == 2:
                raise
    repo.close(ctx.principal.token, ctx.tenant.id, [str(r["id"]) for r in group], "answered")
    return AnswerOut(question=question, answer=answer, calls=_on_calls(runtime, ctx, question))


@router.post("/{question_id}/not-needed", response_model=ClosedOut)
def not_needed(question_id: UUID, ctx: OwnerAdmin, runtime: RuntimeDep) -> ClosedOut:
    repo = _repo(runtime)
    repo.close(ctx.principal.token, ctx.tenant.id, [str(r["id"]) for r in _group(repo, ctx, question_id)], "not_needed")
    return ClosedOut()


def _on_calls(runtime: Runtime, ctx: TenantContext, question: str) -> Literal["yes", "price_list", "no_room", "unknown"]:
    """Read the call's own pack once more, as the next call will: is the line in it, and whole?"""
    from app.telephony import fact_pack

    read = getattr(runtime.assistant_knows, "fact_pack", None)
    if read is None:
        return "unknown"
    try:
        pack = fact_pack.build(read(ctx.principal.token, ctx.tenant.id))
    except Exception as exc:  # noqa: BLE001 - the answer is saved; only the class is logged
        logger.info("answered question: the call's pack was not read (%s)", exc.__class__.__name__)
        return "unknown"
    wanted = q.plain(fact_pack.strip_amounts(q.line_of(question, "")))
    line = next((f["text"] for f in pack.facts if f["kind"] == "notes" and q.is_answer(f["text"]) and q.plain(f["text"]).startswith(wanted)), None)
    return "no_room" if line is None else "price_list" if fact_pack.REMOVED in line else "yes"
