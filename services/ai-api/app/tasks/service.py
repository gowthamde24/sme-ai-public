"""What the routes call (job DR B1): plan, answer, review, approve, run, report. The model is reached only by the Planner; the people only by the resolver; the sending only by the runner through the outbox; the numbers (estimate, cap, short answer) only by code."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING, Any

from app.crm.repository import RealDataGateError
from app.errors import ApiError
from app.opening import greeting
from app.tasks import report as report_module
from app.tasks import templates
from app.tasks.dialer import Dialer, FakeDialer, NoDialer, may_ring
from app.tasks.knowledge import KnowledgeBase, NoKnowledge
from app.tasks.models import (
    AnswerIn,
    AskFirstOut,
    CallLimitOut,
    Estimate,
    PlanIn,
    PlanOut,
    Progress,
    ReportOut,
    SampleContact,
    SkippedPerson,
    TaskContactOut,
    TaskContactsOut,
    TaskOut,
    TemplatesOut,
)
from app.tasks.repository import TasksRepository
from app.tasks.runner import TaskRunner

logger = logging.getLogger("app.tasks.service")

if TYPE_CHECKING:   # the runtime holds this service: the import is for types only
    from app.auth.deps import Runtime
    from app.tasks.planner import Planned

NOTES_TEXT = {
    "promotional_calls_off": "Promotional calls are off: WhatsApp only.",
    "unmatched_numbers": "Some numbers you gave are not among your contacts and will not be contacted.",
    "capped_at_500": "A task has at most 500 people; the first 500 are in.",
    "some_skipped": "Some people are skipped (stopped, erased, no phone, no consent, or they did not ask for a call in writing in time).",
    "calls_only": "They are called; no WhatsApp message is sent after the call.",
    "nobody_found": "Nobody in your contacts fits this yet, so there is no one to contact. Say who, or give a list of numbers.",
}


def planner_ist() -> Any:
    from app.tasks.planner import IST

    return IST


PLAN_KEYS = ("channel", "goal", "window", "follow_up")


class TasksService:
    def __init__(self, repository: TasksRepository, dialer: Dialer | None = None, knowledge: KnowledgeBase | None = None, named_dialer: Dialer | None = None,
                 record_keys: Callable[[str, uuid.UUID, str], object] | None = None, counter: Any = None) -> None:
        self._record_keys = record_keys   # the new person's do-not-contact keys (a listed number marks the person at once); the call itself asks the list again in any case
        self._repo = repository
        self._counter = counter   # knows the call gate's rules about a person but never dials: the card of a list counts with them while calling is still switched off
        self._dialer: Dialer = dialer or FakeDialer()
        self._named_dialer = named_dialer   # for ONE person the Owner named: a real call on a sandbox-list number (app/telephony/wiring.py NamedCallDialer)
        self._knowledge: KnowledgeBase = knowledge or NoKnowledge()

    # ------------------------------------------------------------------------------------------------ shapes
    @staticmethod
    def _out(raw: dict[str, Any]) -> TaskOut:
        plan = raw.get("plan")
        plan_out = None
        if plan and all(k in plan for k in PLAN_KEYS):   # a plan still being asked about (a question, no window yet) has no full plan to show: the list must not fail on it (14 Nov: GET /tasks answered 500 KeyError 'window')
            plan_out = PlanOut(
                channel=plan["channel"], goal=plan["goal"], questions=plan.get("questions") or [], script_notes=plan.get("script_notes") or "", message_text=plan.get("message_text"),
                window=plan["window"], follow_up=plan["follow_up"], contacts_total=int(plan.get("contacts_total") or 0),
                contacts_sample=[SampleContact(contact_id=s["contact_id"], name=s.get("name")) for s in raw.get("contacts_sample") or []],
                unmatched=plan.get("unmatched") or [], notes=[NOTES_TEXT.get(n, n) for n in plan.get("notes") or []],
                note_codes=list(plan.get("notes") or []), person_notes=plan.get("person_notes"), audience=plan.get("audience"), consent=plan.get("consent"), needs_second_confirm=bool(plan.get("needs_second_confirm")),
            )
        estimate = raw.get("estimate") or None
        return TaskOut(
            id=raw["id"], status=raw["status"], instruction=raw["instruction"], language=raw["language"], template=raw["template"], question=raw.get("question"), plan=plan_out,
            estimate=Estimate(**estimate) if estimate else None, cap_paise=raw.get("cap_paise"), spent_paise=int(raw.get("spent_paise") or 0), pause_reason=raw.get("pause_reason"),
            progress=Progress(**raw["progress"]), origin=raw.get("origin") or "screen", employee_id=raw.get("employee_id"), plan_sha256=raw.get("plan_sha256"), created_at=str(raw["created_at"]), approved_at=raw.get("approved_at"), finished_at=raw.get("finished_at"),
        )

    # ------------------------------------------------------------------------------------------------ plan
    def templates(self, school: bool) -> TemplatesOut:
        return TemplatesOut(templates=templates.listing(school=school))  # type: ignore[arg-type]

    def _school(self, runtime: Runtime, token: str, tenant_id: uuid.UUID) -> bool:
        try:
            return bool(self._repo.context(token, tenant_id).get("school"))   # the database knows (the API never reads a pack id)
        except Exception:   # an unreadable answer is treated as not a school by the API; the database decides again when the task is saved (SM951)
            return False

    def is_school(self, runtime: Runtime, token: str, tenant_id: uuid.UUID) -> bool:
        """Job EA: does the database say this workspace is a school? (The conversational assistant keeps fees, marks and dues out of a chat with a model.)"""
        return self._school(runtime, token, tenant_id)

    def plan(self, runtime: Runtime, token: str, tenant_id: uuid.UUID, tenant_name: str, body: PlanIn, refusal: Any, history: list[str] | None = None, said: str | None = None, card: bool = False) -> TaskOut:
        task_id = uuid.UUID(str(body.task_id)) if body.task_id else uuid.uuid4()
        if body.task_id:
            try:
                existing = self._repo.get(token, tenant_id, task_id)
            except Exception:
                existing = None
            if existing is not None:   # the same id again is a replay: what is stored is the answer
                return self._for_the_card(token, tenant_id, self._out(existing))
        school = self._school(runtime, token, tenant_id)
        from app.tasks.planner import Planner

        planned = Planner(runtime, self._knowledge).plan(
            token=token, tenant_id=tenant_id, tenant_name=tenant_name, instruction=body.instruction, language=body.language, provided=body.contacts, answer=None, question=None, school=school, refusal=refusal, save_person=self._saver(token, tenant_id), history=history, myself=self._myself(token, tenant_id), said=said, can_ring=self._can_ring_for(card), person_reasons=self._person_reasons(token, tenant_id),
        )
        return self._save(token, tenant_id, task_id, body.instruction, body.language, planned, answer=None)

    def answer(self, runtime: Runtime, token: str, tenant_id: uuid.UUID, tenant_name: str, task_id: uuid.UUID, body: AnswerIn, refusal: Any, history: list[str] | None = None, card: bool = False) -> TaskOut:
        current = self._repo.get(token, tenant_id, task_id)
        if current["status"] != "needs_answer":
            raise ApiError(409, "task_state", "That task is not waiting for an answer.")
        school = self._school(runtime, token, tenant_id)
        from app.tasks.planner import Planner

        planned = Planner(runtime, self._knowledge).plan(
            token=token, tenant_id=tenant_id, tenant_name=tenant_name, instruction=current["instruction"], language=current["language"], provided=None, answer=body.answer,
            question=current.get("question"), school=school, refusal=refusal, save_person=self._saver(token, tenant_id), history=history, myself=self._myself(token, tenant_id), can_ring=self._can_ring_for(card), person_reasons=self._person_reasons(token, tenant_id),
        )
        return self._save(token, tenant_id, task_id, current["instruction"], current["language"], planned, answer=body.answer)

    def _myself(self, token: str, tenant_id: uuid.UUID) -> Any:
        def mine() -> Any:
            from app.tasks.planner import Myself

            try:
                row = self._repo.my_phone(token, tenant_id)
            except Exception as exc:
                logger.warning("own number could not be read: %s", exc.__class__.__name__)
                return None
            name, phone = row.get("name"), row.get("phone")
            return Myself(str(name) if name else None, str(phone) if phone else None)

        return mine

    @property
    def repository(self) -> TasksRepository:
        return self._repo

    @property
    def by_worker(self) -> bool:
        """Are the calls of an approved list started by the worker (a real dialer)? Then nothing is dialled from the owner's own request."""
        return hasattr(self._dialer, "start")

    def _person_reasons(self, token: str, tenant_id: uuid.UUID) -> Any:
        """The gate's own rules about each person of a call plan, from the facts the gate reads at the call; None where no real call can be made. Facts that cannot be read fail the plan (the card must not promise)."""
        source = self._dialer if self.by_worker else self._counter if isinstance(self._dialer, NoDialer) else None
        ask = getattr(source, "person_reason", None)
        if ask is None:
            return None

        def reasons(people: list[Any]) -> dict[uuid.UUID, str]:
            if not people:
                return {}
            facts = self._repo.call_facts(token, tenant_id, [p.lead_id for p in people])
            out: dict[uuid.UUID, str] = {}
            for p in people:
                row = facts.get(str(p.lead_id))
                why = "no_proof_of_request" if row is None else ask(row)
                if why is not None:
                    out[p.contact_id] = why
            return out

        return reasons

    def calls_blocked(self, token: str, tenant_id: uuid.UUID, owner_named: bool) -> str | None:
        """Why an approved call list of this workspace could not dial now (a closed word); None: it can, inside the calling hours."""
        if isinstance(self._dialer_for(owner_named), NoDialer):
            return "calling_not_on"
        if not self.by_worker:
            return None   # a pretend setup, or the test phones of a sandbox
        if self._repo.context(token, tenant_id).get("school"):
            return "school_rule"   # every list call is a sales call to the gate, and a school makes none
        ask = getattr(self._dialer, "workspace_reason", None)
        return None if ask is None else ask(token, tenant_id)

    def _for_the_card(self, token: str, tenant_id: uuid.UUID, out: TaskOut) -> TaskOut:
        """A plan that waits for the Owner: a sample of who is left out and, for calls, whether calling is on. An answer we cannot read says calling is not available."""
        if out.status != "planned" or out.plan is None:
            return out
        plan = out.plan
        if plan.consent is not None and plan.consent.skipped:
            rows = self._repo.contacts(token, tenant_id, out.id, "skipped", 10, None)
            plan.skipped_sample = [SkippedPerson(name=r.get("name"), reason=str(r.get("skip_reason") or "")) for r in rows[:10]]
        if plan.channel in ("call", "both"):
            try:
                why = self.calls_blocked(token, tenant_id, plan.consent is not None and plan.consent.owner_named)
            except Exception as exc:  # noqa: BLE001 - only the class is logged; unreadable = not available
                logger.warning("calling availability could not be read: %s", exc.__class__.__name__)
                why = "telephony_off"
            plan.calls_available, plan.calls_blocked_reason = why is None, why
        return out

    def _dialer_for(self, owner_named: bool) -> Any:
        if self.by_worker:
            return self._dialer
        return self._named_dialer if owner_named and self._named_dialer is not None else self._dialer

    def _can_ring_for(self, card: bool) -> Callable[[str, bool], bool]:
        """`card`: the Tasks screen, which shows WHO would be called and says that calling is off (`calls_available`): a list is planned there even with no dialer. A conversation keeps the plain sentence instead of a card with no yes."""
        def ring(phone: str, owner_named: bool) -> bool:
            return (card and not owner_named and isinstance(self._dialer, NoDialer)) or self.can_ring(phone, owner_named)

        return ring

    def can_ring(self, phone: str, owner_named: bool) -> bool:
        return may_ring(self._dialer_for(owner_named), phone)

    def pretend_call(self, task: TaskOut) -> bool:
        """Is this task's call a pretend one (a setup with no real calling)? The chat says so."""
        named = task.plan is not None and task.plan.consent is not None and task.plan.consent.owner_named
        return bool(getattr(self._dialer_for(named), "pretend", False))

    def _saver(self, token: str, tenant_id: uuid.UUID) -> Any:
        def save(name: str, phone: str) -> str:
            """"" = saved; `gate` = this workspace does not take real numbers yet; `error` = anything else (the planner then says so plainly, it never makes an empty plan)."""
            try:
                saved = self._repo.person_save(token, tenant_id, name, phone)
            except RealDataGateError:
                return "gate"
            except Exception as exc:
                logger.warning("person could not be saved: %s", exc.__class__.__name__)
                return "error"
            contact = saved.get("contact_id") if isinstance(saved, dict) else None
            if contact and self._record_keys is not None:
                try:
                    self._record_keys(token, uuid.UUID(str(contact)), phone)
                except Exception as exc:  # noqa: BLE001 - never fails the save; a listed number is still refused at the call and the send
                    logger.warning("a new person's do-not-contact keys were not recorded: %s", exc.__class__.__name__)
            return ""

        return save

    def _save(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID, instruction: str, language: str | None, planned: Planned, answer: str | None) -> TaskOut:
        from app.assistant.language import detect_language

        chosen = language or detect_language(instruction)
        contacts = None
        if planned.question is None:
            contacts = [{"contact_id": str(p.contact_id), "lead_id": str(p.lead_id), "skip_reason": planned.skips.get(p.contact_id)} for p in planned.people]
        args = {
            "p_tenant_id": str(tenant_id), "p_task_id": str(task_id), "p_instruction": instruction, "p_language": chosen,
            "p_status": "needs_answer" if planned.question else "planned", "p_template": planned.template, "p_question": planned.question, "p_answer": answer,
            "p_plan": planned.plan, "p_estimate": planned.estimate, "p_estimated_paise": int((planned.estimate or {}).get("cost_paise") or 0), "p_contacts": contacts,
        }
        self._repo.save(token, args)
        if planned.closed:   # nothing waits for a reply: the next message is a new one
            self._repo.set_state(token, tenant_id, task_id, "cancel")
        return self.get(token, tenant_id, task_id)

    # ------------------------------------------------------------------------------------------------ read and review
    def get(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID) -> TaskOut:
        return self._for_the_card(token, tenant_id, self._out(self._repo.get(token, tenant_id, task_id)))

    def list_tasks(self, token: str, tenant_id: uuid.UUID, status: str | None, limit: int, before: datetime | None) -> list[TaskOut]:
        return [self._out({**raw, "contacts_sample": []}) for raw in self._repo.list_tasks(token, tenant_id, status, limit, before)]

    def contacts(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID, status: str | None, limit: int, after_seq: int | None) -> TaskContactsOut:
        limit = min(limit, 199)   # one more row is asked for, to know whether there is a next page, and the database gives at most 200: a page of 200 was always refused (C2, 21 Dec 2026)
        rows = self._repo.contacts(token, tenant_id, task_id, status, limit + 1, after_seq)
        more = len(rows) > limit
        rows = rows[:limit]
        items = [TaskContactOut(**{k: v for k, v in r.items() if k in TaskContactOut.model_fields}) for r in rows]   # the database row also holds the message status and the cursor; the list shows neither
        return TaskContactsOut(contacts=items, next_cursor=str(rows[-1]["seq"]) if more and rows else None)

    def exclude(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID, contact_ids: list[uuid.UUID], excluded: bool) -> TaskOut:
        self._repo.exclude(token, tenant_id, task_id, contact_ids, excluded)
        return self.get(token, tenant_id, task_id)

    def approve(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID, plan_sha256: str, cap_paise: int | None) -> TaskOut:
        before = self.get(token, tenant_id, task_id)
        if before.plan is not None and before.plan.channel in ("call", "both"):
            if before.status == "planned" and before.plan.calls_available is False:   # switched off since the card was drawn, or an old open page: refused before anything is recorded
                from app.tasks.planner import cannot_ring

                said, why = cannot_ring(before.language, False), {"reason": before.plan.calls_blocked_reason}
                if before.plan.calls_blocked_reason == "calling_not_on":
                    raise ApiError(409, "cannot_ring", said, extra=why)   # no dialer at all: the published code of this situation stays
                raise ApiError(409, "calls_not_available", said, extra=why)
        self._repo.approve(token, tenant_id, task_id, plan_sha256, cap_paise)
        if before.plan is not None and before.plan.consent is not None and before.plan.consent.owner_named:
            self._record_named_consent(token, tenant_id, before)
        return self.get(token, tenant_id, task_id)

    def _record_named_consent(self, token: str, tenant_id: uuid.UUID, task: TaskOut) -> None:
        """The Owner named ONE person and said yes to the card: that is the Owner's own confirmation of consent for the plan's channel (owner, 14 Nov 2026), recorded before the first call or message.
        A person whose consent is already granted, or who stopped it, is left as the ledger has it."""
        assert task.plan is not None   # noqa: S101
        channels = ("whatsapp",) if task.plan.channel == "whatsapp" else ("phone", "whatsapp") if task.plan.channel == "both" else ("phone",)
        for row in self._repo.contacts(token, tenant_id, task.id, "waiting", 5, None):
            for channel in channels:
                self._repo.record_consent(token, {"p_tenant_id": str(tenant_id), "p_contact_id": str(row["contact_id"]), "p_channel": channel, "p_status": "granted", "p_basis": "explicit_consent",
                                                  "p_evidence_type": "verbal", "p_evidence_ref": f"owner:named-{task.id}"})

    def call_limit(self, token: str, tenant_id: uuid.UUID) -> CallLimitOut:
        return CallLimitOut.model_validate(self._repo.call_limit(token, tenant_id))

    def set_call_limit(self, token: str, tenant_id: uuid.UUID, limit: int) -> CallLimitOut:
        return CallLimitOut.model_validate(self._repo.call_limit_set(token, tenant_id, limit))

    def record_consent(self, token: str, tenant_id: uuid.UUID, contact_id: uuid.UUID, task_id: uuid.UUID) -> None:
        """The Owner says this person agreed (verbally, in the shop or on a call): the consent ledger gets the row, with a reference to the plan it was said for. Phone and WhatsApp both."""
        for channel in ("phone", "whatsapp"):
            self._repo.record_consent(token, {"p_tenant_id": str(tenant_id), "p_contact_id": str(contact_id), "p_channel": channel, "p_status": "granted", "p_basis": "explicit_consent",
                                              "p_evidence_type": "verbal", "p_evidence_ref": f"owner:confirmed-{task_id}"})

    def mark_conversation(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID) -> None:
        """A plan the assistant proposed inside a conversation (typed, composer or Talk live): it waits in that conversation's card for the yes and never appears in Needs you or the badge."""
        self._repo.mark_conversation(token, tenant_id, task_id)

    def ask_first(self, token: str, tenant_id: uuid.UUID) -> AskFirstOut:
        return AskFirstOut.model_validate(self._repo.ask_first(token, tenant_id))

    def mark_asked(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID, contact_ids: list[uuid.UUID]) -> int:
        return self._repo.mark_asked(token, tenant_id, task_id, contact_ids) if contact_ids else 0

    def ask_first_dismiss(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID) -> None:
        self._repo.ask_first_dismiss(token, tenant_id, task_id)

    def followup_for(self, token: str, tenant_id: uuid.UUID, task: TaskOut, people: list[tuple[uuid.UUID, uuid.UUID]]) -> TaskOut:
        """A new plan for people who have just agreed: the same goal, questions and words as `task`, only these people (contact id, lead id), the window moved to today. It waits for the Owner's yes like any plan."""
        from datetime import UTC
        from datetime import datetime as _dt

        from app.tasks import cost
        from app.tasks.planner import BIG_BATCH

        assert task.plan is not None   # noqa: S101
        plan = task.plan.model_dump(mode="json", exclude={"contacts_sample", "unmatched", "notes", "note_codes", "audience", "consent", "needs_second_confirm", "skipped_sample", "calls_available", "calls_blocked_reason"})
        n = len(people)
        today = _dt.now(UTC).astimezone(planner_ist()).date().isoformat()
        plan["window"] = {**plan["window"], "date": today}
        plan.update({"contacts_total": n, "notes": [], "unmatched": [], "audience": {"kind": "list", "count": n}, "consent": {"callable": n, "skipped": 0, "reason_counts": {}}, "needs_second_confirm": n > BIG_BATCH})
        estimate = cost.estimate(n, task.plan.channel, task.plan.follow_up.kind)
        new_id = uuid.uuid4()
        self._repo.save(token, {
            "p_tenant_id": str(tenant_id), "p_task_id": str(new_id), "p_instruction": task.instruction, "p_language": task.language, "p_status": "planned", "p_template": task.template,
            "p_question": None, "p_answer": None, "p_plan": plan, "p_estimate": estimate, "p_estimated_paise": int(estimate.get("cost_paise") or 0),
            "p_contacts": [{"contact_id": str(c), "lead_id": str(lead), "skip_reason": None} for c, lead in people],
        })
        return self.get(token, tenant_id, new_id)

    def set_cap(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID, cap_paise: int) -> TaskOut:
        self._repo.set_cap(token, tenant_id, task_id, cap_paise)
        return self.get(token, tenant_id, task_id)

    def set_state(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID, action: str) -> TaskOut:
        self._repo.set_state(token, tenant_id, task_id, action)
        return self.get(token, tenant_id, task_id)

    # ------------------------------------------------------------------------------------------------ run and report
    def run(self, runtime: Runtime, token: str, tenant_id: uuid.UUID, tenant_name: str, task_id: uuid.UUID) -> None:
        """Process what is waiting (called after the approval, in the background, and by POST /tasks/{id}/run). With a real dialer the worker starts the calls of a list (app/tasks/call_step.py): nothing is dialled from here."""
        if self.by_worker:
            waiting = self.get(token, tenant_id, task_id).plan
            if waiting is None or waiting.channel in ("call", "both"):
                return
        dialer = self._dialer
        if self._named_dialer is not None:
            try:
                plan = self.get(token, tenant_id, task_id).plan
                if plan is not None and plan.consent is not None and plan.consent.owner_named:
                    dialer = self._named_dialer
            except Exception as exc:   # an unreadable task runs on the ordinary dialer, as before
                logger.warning("task dialer choice failed: %s", exc.__class__.__name__)
        def say_ai_for(tok: str, tid: uuid.UUID, job: str | None = None) -> bool:
            return greeting.from_repo(getattr(runtime, "talk_training", None), tok, tid, job=job)

        TaskRunner(self._repo, dialer, runtime.outbox, say_ai_for=say_ai_for).run(token, tenant_id, tenant_name, task_id)

    def report(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID) -> ReportOut:
        raw = self._repo.report(token, tenant_id, task_id)
        return ReportOut.model_validate(report_module.build(raw, raw["language"]))
