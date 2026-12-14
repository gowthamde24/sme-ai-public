"""The Main agent over HTTP, under /v1/tenants/{tenant_id}/assistant/... (job AG).

  POST /assistant/messages                 one message of the owner; the answer STREAMS back as server-sent events
  GET  /assistant/conversations/{id}       a chat as stored, with its sources and draft cards (labels read fresh)

Authorization, in order: a valid JWT (401); membership of the tenant in the PATH (404); a role of Owner, Admin or Sales (403); then the DATABASE decides again: it proves the
role, the switches (platform, assistant, workspace), the run limits and the day's cost cap, and stores the message and starts the run in one step. The assistant reads and
drafts with the caller's own token only. Nothing is sent, approved or priced.

The model call is not streamed token by token (the model interface is one call at a time); what streams is the progress (`step`), then the finished answer in pieces
(`text`), then one `source` per source, one `draft` per draft, and `done`; or `error` in their place. Events: text, source, draft, error, done. Each is a server-sent event
(`event: <type>` and one `data:` line of JSON that repeats `type`), so a client can read the data line alone.

NOTE: no `from __future__ import annotations` here, for the same reason as app/orders/routes.py."""

import json
import logging
import queue
import threading
import time
import traceback
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.agent_runs import pause
from app.agents.errors import (
    AgentDbError,
    AgentsDisabled,
    CostCapReached,
    DataLayerUnavailable,
    LimitReached,
    ModelNotConfigured,
    RunDenied,
    RunExpired,
    ValueRefused,
)
from app.assistant import resolver
from app.assistant.db import AssistantDb, MessageConflict, bound
from app.assistant.language import COULD_NOT_ANSWER, Language, detect_owner_language
from app.assistant.models import ActionRefOut, ConversationOut, MessageIn, MessageOut
from app.assistant.notes import address_as, owner_notes
from app.assistant.runner import AssistantRunner, Outcome, _sha
from app.assistant.tools import Ctx, State
from app.assistant.voice import region_for
from app.auth.deps import Runtime, TenantContext, get_runtime, require_tenant_role
from app.errors import ApiError, not_found
from app.logging_safety import one_line
from app.tenancy.models import Role
from app.turns.status import action_status
from app.turns.words import run_limit_sentence

logger = logging.getLogger("app.assistant.routes")

router = APIRouter(prefix="/v1/tenants/{tenant_id}", tags=["assistant"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
SalesPlus = Annotated[
    TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN, Role.SALES))
]
HISTORY_LINES = 4  # the last two exchanges: enough context for a follow-up question, and a smaller request (job AO)

# fixed sentences for the ways a message can fail; nothing from the model or the data layer reaches a client
FAILURES: dict[str, tuple[str, str]] = {
    "killed": ("agents_disabled", "The assistant is switched off for this workspace."),
    "budget": (pause.CODE, pause.MESSAGE),
    "model_failed": (
        "model_failed",
        "The assistant could not answer just now. Send the message again as a new message.",
    ),
    # not a spending limit (job AN): the provider said 429 (a free tier is busy), or the model has no price row (the operator has to record it)
    "model_busy": ("model_busy", "The AI service is busy, try again in a minute."),
    "model_not_configured": (
        "model_not_configured",
        "The AI model is not set up yet. Ask the person who looks after this system to finish setting it up.",
    ),
    "expired": ("token_expiring", "Your session is about to expire. Sign in again and retry."),
    "cancelled": ("run_not_running", "That message was stopped."),
    "tool_failed": (
        "assistant_failed",
        "The assistant could not finish. Send the message again as a new message.",
    ),
    "invalid_output": (
        "assistant_failed",
        "The assistant could not finish. Send the message again as a new message.",
    ),
}


def _unavailable(reason: str) -> ApiError:
    return ApiError(
        503, "assistant_unavailable", f"The assistant is not available right now ({reason})."
    )


def _refusal(
    exc: AgentDbError, today_repo: Any = None, token: str = "", tenant: uuid.UUID | None = None
) -> ApiError:
    if isinstance(exc, AgentsDisabled):
        return ApiError(
            409, "agents_disabled", "The assistant is not switched on for this workspace."
        )
    if isinstance(exc, LimitReached):
        # the hourly limit of assistant runs: a plain sentence with the time it takes requests again (not changed: 30 a business an hour)
        at = pause.runs_reopen_at(today_repo, token, tenant)
        extra = {"until": at.astimezone(UTC).isoformat().replace("+00:00", "Z")} if at is not None else None
        return ApiError(429, "run_limit_reached", run_limit_sentence("en", at), extra=extra, retry_after=max(1, int((at - datetime.now(UTC)).total_seconds())) if at is not None else None)
    if isinstance(exc, ModelNotConfigured):  # before CostCapReached, which it extends
        return ApiError(503, "model_not_configured", FAILURES["model_not_configured"][1])
    if isinstance(exc, CostCapReached):
        return pause.paused_error(pause.resolve_until(today_repo, token, tenant), payer=pause.is_payer(today_repo, token, tenant))
    if isinstance(exc, RunExpired):
        return ApiError(
            409, "token_expiring", "Your session is about to expire. Sign in again and retry."
        )
    if isinstance(exc, RunDenied):
        return not_found()
    if isinstance(exc, ValueRefused):
        return ApiError(422, "validation_error", "Invalid input.")
    if isinstance(exc, MessageConflict):
        return ApiError(
            409,
            "message_id_used",
            "That message id was already used for different words. Use a new one.",
        )
    if isinstance(exc, DataLayerUnavailable):
        return ApiError(502, "upstream_error", "The data layer failed.")
    return ApiError(502, "upstream_error", "The data layer failed.")


# the codes of a run that ended with no reply because of a fault of ours: the stream says the could-not-answer sentence (text + done), not an `error` event with an English message
SORRY_CODES = frozenset({"model_failed", "tool_failed", "invalid_output"})


def sorry_stream(language: Language, reply_id: uuid.UUID, conversation_id: uuid.UUID, code: str, kind: str = "answer") -> Iterator[str]:
    logger.warning("assistant turn ended with no reply (%s); the could-not-answer sentence is shown (%s)", one_line(code), one_line(language))
    yield _sse("text", {"type": "text", "delta": COULD_NOT_ANSWER[language]})
    yield _sse("done", {"type": "done", "message_id": str(reply_id), "conversation_id": str(conversation_id), "language": language, "kind": kind})


def _where(exc: BaseException) -> str:
    """Where a crash happened: the last two parts of the file path and the line, never a value (the log keeps the class and this, nothing the exception says)."""
    frames = traceback.extract_tb(exc.__traceback__)
    if not frames:
        return "-"
    last = frames[-1]
    return "/".join(last.filename.replace("\\", "/").split("/")[-2:]) + f":{last.lineno}"


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _factory(runtime: Runtime) -> Any:
    agents = runtime.agents
    if agents is None or agents.assistant_db is None or agents.assistant_llm is None:
        raise _unavailable(
            agents.unavailable if agents is not None and agents.unavailable else "not configured"
        )
    return agents


SSE_HEADERS = {"Cache-Control": "no-store", "X-Accel-Buffering": "no"}


@router.post("/assistant/messages")
def send_message(body: MessageIn, ctx: SalesPlus, runtime: RuntimeDep) -> StreamingResponse:
    """One message of the owner. The answer streams back as server-sent events."""
    return StreamingResponse(
        start_message(runtime, ctx, body), media_type="text/event-stream", headers=SSE_HEADERS
    )


def start_message(
    runtime: Runtime,
    ctx: TenantContext,
    body: MessageIn,
    *,
    charge: "Callable[[AssistantDb], None] | None" = None,
    on_reply: "Callable[[AssistantDb, str, str], None] | None" = None,
) -> Iterator[str]:
    """Begin one message and return its stream of server-sent events (shared with the voice route, job BD). Everything that can refuse does so HERE, before any byte is streamed.
    `charge(db)` runs once the message and its run exist (the voice route charges the transcription to the run's cost ledger there); `on_reply(db, text, language)` runs with the finished
    answer just before the run is closed (the voice route charges and makes the spoken reply there). Neither can break the run: a failure is logged by class and the message goes on."""
    agents = _factory(runtime)
    token, tenant = ctx.principal.token, ctx.tenant.id
    conversation_id = body.conversation_id or uuid.uuid4()
    run_id = uuid.uuid4()
    language = detect_owner_language(body.text)
    db: AssistantDb = bound(agents.assistant_db(token, run_id), ctx.tenant.id)
    try:
        began = db.begin_message(
            tenant_id=tenant,
            conversation_id=conversation_id,
            message_id=body.message_id,
            text=body.text,
            language=language,
            input_sha256=_sha(
                {
                    "conversation": str(conversation_id),
                    "message": str(body.message_id),
                    "text": body.text,
                }
            ),
        )
    except AgentDbError as exc:
        db.close()
        raise _refusal(exc, runtime.today, token, tenant) from None

    if began.get("replayed"):
        # the same message again: the stored answer, if there is one; nothing is spent
        try:
            stored = db.conversation(conversation_id)
        finally:
            db.close()
        messages = (stored or {}).get("assistant_messages") or []
        reply = next(
            (m for m in messages if str(m["id"]) == str(began.get("reply_message_id"))), None
        )
        if reply is None:
            raise ApiError(
                409,
                "message_unanswered",
                "That message was not answered. Send it again as a new message.",
            )
        db2: AssistantDb = bound(agents.assistant_db(token, uuid.uuid4()), ctx.tenant.id)
        try:
            sources, drafts = resolver.resolve(db2, reply["sources"], reply["drafts"])
        finally:
            db2.close()

        def replay() -> Iterator[str]:
            yield _sse("text", {"type": "text", "delta": reply["body"]})
            for source in sources:
                yield _sse("source", {"type": "source", **source.model_dump(mode="json")})
            for draft in drafts:
                yield _sse("draft", {"type": "draft", **draft.model_dump(mode="json")})
            yield _sse(
                "done",
                {
                    "type": "done",
                    "message_id": str(reply["id"]),
                    "conversation_id": str(conversation_id),
                    "language": reply.get("language"),
                    "kind": "replayed",
                },
            )

        return replay()

    if charge is not None:
        try:
            charge(db)
        except AgentDbError as exc:
            try:
                db.finish("failed", "budget" if isinstance(exc, CostCapReached) else "tool_failed")
            except AgentDbError:
                pass
            finally:
                db.close()
            raise _refusal(exc, runtime.today, token, tenant) from None

    seq = int(began.get("seq") or 1)
    history = db.history(conversation_id, seq, HISTORY_LINES)
    state = State()
    runner = AssistantRunner(
        db=db,
        llm=agents.llm_for("ask")(),   # the setting AI_JOB_ASK decides which model (ADR 0102)
        ctx=Ctx(db, runtime, token, tenant, run_id, state),
        on_reply=(lambda text, lang: on_reply(db, text, lang)) if on_reply is not None else None,
        owner_notes=owner_notes(runtime, token, tenant),   # job EB: the owner's own notes are a source the answer may cite
        address_as=address_as(runtime, token, tenant),
        region_for=region_for(runtime, token, tenant),
    )
    events: queue.Queue[tuple[str, dict[str, Any]] | None] = queue.Queue()
    reply_id = uuid.uuid4()
    outcome_box: list[Outcome] = []

    def work() -> None:
        try:
            outcome_box.append(
                runner.run(
                    question=body.text,
                    language=language,
                    history=history,
                    emit=lambda e, d: events.put((e, d)),
                    message_id=reply_id,
                )
            )
        except (
            Exception
        ) as exc:  # last resort: only the class is kept; the stream ends with a fixed error
            logger.error("assistant run %s crashed: %s at %s", run_id, exc.__class__.__name__, _where(exc))
            outcome_box.append(Outcome("failed", "tool_failed"))
        finally:
            events.put(None)
            db.close()

    threading.Thread(target=work, daemon=True).start()

    began_at = time.monotonic()

    def stream() -> Iterator[str]:
        first = True
        while True:
            item = events.get()
            if item is None:
                break
            if first:  # job DG: when the first event of a run is ready (the number only, no content), to show where a slow start is
                first = False
                logger.info(
                    "assistant run %s: first event %s after %d ms",
                    run_id,
                    item[0],
                    (time.monotonic() - began_at) * 1000,
                )
            yield _sse(item[0], item[1])
        outcome = outcome_box[0] if outcome_box else Outcome("failed", "tool_failed")
        if outcome.reply is None and (outcome.shown or outcome.error_code or "tool_failed") in SORRY_CODES:
            yield from sorry_stream(language, reply_id, conversation_id, outcome.error_code or "tool_failed")
        elif outcome.reply is None:
            code, message = FAILURES.get(
                outcome.shown or outcome.error_code or "tool_failed", FAILURES["tool_failed"]
            )
            event: dict[str, Any] = {"type": "error", "code": code, "message": message}
            if (
                code == pause.CODE
            ):  # the time the AI is back (the allowance of the day or the month is used up)
                event["until"] = (
                    pause.resolve_until(runtime.today, token, tenant)
                    .astimezone(UTC)
                    .isoformat()
                    .replace("+00:00", "Z")
                )
                if pause.is_payer(runtime.today, token, tenant):
                    event["payer"] = True
                    event["message"] = pause.PAYER_MESSAGE
            yield _sse("error", event)
        else:
            yield _sse(
                "done",
                {
                    "type": "done",
                    "message_id": str(reply_id),
                    "conversation_id": str(conversation_id),
                    "language": outcome.reply.language,
                    "kind": outcome.reply.kind,
                },
            )

    return stream()


def _action_of(runtime: Runtime, ctx: TenantContext, message: dict[str, Any]) -> ActionRefOut | None:
    """Job EA: where the action behind a reply stands now (read from its task); None for a reply with no action or a task that can no longer be read."""
    task_id = message.get("task_id")
    if not task_id or runtime.tasks is None:
        return None
    try:
        task = runtime.tasks.get(ctx.principal.token, ctx.tenant.id, uuid.UUID(str(task_id)))
        proposed_at = datetime.fromisoformat(str(message["created_at"]).replace("Z", "+00:00"))
        return ActionRefOut(action_id=uuid.UUID(str(task_id)), status=action_status(task.status, proposed_at, datetime.now(UTC)))  # type: ignore[arg-type]
    except Exception:   # the history still shows the words; only the state is missing
        return None


@router.get("/assistant/conversations/{conversation_id}", response_model=ConversationOut)
def get_conversation(conversation_id: str, ctx: SalesPlus, runtime: RuntimeDep) -> ConversationOut:
    """A chat as stored. A person reads only their own chats (the database sees to it); anyone else's, an erased one and an unknown one are the same 404."""
    agents = _factory(runtime)
    try:
        parsed = uuid.UUID(conversation_id)
    except ValueError:
        raise not_found() from None
    db: AssistantDb = bound(agents.assistant_db(ctx.principal.token, uuid.uuid4()), ctx.tenant.id)
    try:
        try:
            row = db.conversation(parsed)
            if row is None:
                raise not_found()
            messages: list[MessageOut] = []
            for m in row.get("assistant_messages") or []:
                sources, drafts = resolver.resolve(db, m["sources"], m["drafts"])
                messages.append(
                    MessageOut(
                        id=m["id"],
                        role=m["role"],
                        text=m["body"],
                        language=m.get("language"),
                        sources=sources,
                        drafts=drafts,
                        created_at=m["created_at"],
                        kind=m.get("kind") or "answer",
                        action=_action_of(runtime, ctx, m),
                    )
                )
        except AgentDbError as exc:
            raise _refusal(exc) from None
    finally:
        db.close()
    # the Lead Finder's cards (a plan made in the chat has the id of the reply that showed it); a business without the Lead Finder reads nothing more
    from app.lead_finder.models import ChatCardOut
    from app.turns.lead_finder import cards_for

    plain = [str(m.id) for m in messages if m.role == "assistant" and m.kind == "answer" and not m.sources and not m.drafts]
    for found_id, lf_card in cards_for(runtime, ctx, plain).items():
        for m in messages:
            if str(m.id) == found_id:
                m.lead_finder = ChatCardOut.model_validate(lf_card)
    # the work cards (a file's preview and its plan, job assistant-does-the-work A2), by the reply that showed them
    from app.assistant_work.service import cards_for as work_cards_for

    replies = [str(m.id) for m in messages if m.role == "assistant"]
    for found_id, cards in work_cards_for(runtime, ctx, replies).items():
        for m in messages:
            if str(m.id) == found_id:
                m.work_cards = cards
    return ConversationOut(
        id=row["id"], created_at=row["created_at"], updated_at=row["updated_at"], messages=messages
    )
