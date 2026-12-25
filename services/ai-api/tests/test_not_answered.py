"""Questions I couldn't answer (25 Dec 2026, COULD_NOT_ANSWER): which words are kept, which questions are the same, where the answer goes, and that the next call and WhatsApp reply really read it. No model is asked."""

# ruff: noqa: E501
from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import Sequence
from types import SimpleNamespace
from typing import Any

import pytest

from app.assistant_context.service import ContextService
from app.autoreply import drafter
from app.autoreply.runner import AutoReplyRunner
from app.errors import ApiError
from app.not_answered import questions as q
from app.not_answered import routes
from app.telephony import fact_pack, outcome, persona

TENANT = uuid.uuid4()


# ---- the words
@pytest.mark.parametrize(("said", "kept"), [
    ("My name is Lakshmi. Do you have parking?", "Do you have parking?"),
    ("Do you have parking? My number is 98765 43210.", "Do you have parking?"),
    ("నా పేరు లక్ష్మి. మీ షాప్ దగ్గర పార్కింగ్ ఉందా?", "మీ షాప్ దగ్గర పార్కింగ్ ఉందా?"),
    ("मेरा नाम सीता है। क्या पार्किंग है?", "क्या पार्किंग है?"),
    ("ನನ್ನ ಹೆಸರು ಗೀತಾ. ಪಾರ್ಕಿಂಗ್ ಇದೆಯಾ?", "ಪಾರ್ಕಿಂಗ್ ಇದೆಯಾ?"),
    ("Where is my order?", None), ("నా ఆర్డర్ ఎక్కడ ఉంది?", None), ("My name is Lakshmi", None), ("ok", None),
    ("I am Ravi from Hindupur", None), ("This is Ravi calling", None),
])
def test_the_question_without_who_asked(said: str, kept: str | None) -> None:
    assert q.clean(said) == kept


def test_a_known_name_is_left_out_and_a_long_question_ends_at_a_word() -> None:
    assert q.clean("Lakshmi wants to know. Is there a lift?", ["Lakshmi Devi"]) == "Is there a lift?"
    long = q.clean("do you have " + "parking " * 40)
    assert long is not None and len(long) <= q.MAX_QUESTION and long.endswith("parking")


def test_only_words_the_caller_really_said_are_kept() -> None:
    said = ["Do you have", "parking at the shop?", "Bye"]
    raw = [{"words": "Do you have parking at the shop?", "topic": "parking at shop"}, {"words": "Is there a lift?", "topic": "lift"}, "x", {"words": 5}, {"words": "parking at the shop?", "topic": "పార్కింగ్"}]
    assert q.keep(raw, said) == [{"question": "Do you have parking at the shop?", "topic": "parking at shop"}, {"question": "parking at the shop?"}]
    assert q.keep(None, said) == [] and q.keep({"words": "Bye"}, said) == []


# ---- the same question
def row(question: str, topic: str | None = None, *, state: str = "open", asked: str = "2026-12-25T10:00:00+00:00", closed: str | None = None, source: str = "call") -> dict[str, Any]:
    return {"id": str(uuid.uuid4()), "question": question, "topic": topic, "source": source, "asked_at": asked, "state": state, "closed_at": closed}


@pytest.mark.parametrize(("a", "b", "one"), [
    (row("Do you have parking?"), row("do you have a parking"), True),
    (row("మీ దగ్గర పార్కింగ్ ఉందా?", "shop parking"), row("Is there parking?", "parking shop"), True),
    (row("What is the delivery time to Hindupur?", "delivery time"), row("What is the delivery area?", "delivery area"), False),
    (row("Is it open at 9 on Sunday morning also?"), row("Is it open at 6 on Sunday morning also?"), False),
    (row("Do you have silk sarees in red?"), row("Do you have silk sarees in blue?"), False),
])
def test_the_same_question(a: dict[str, Any], b: dict[str, Any], one: bool) -> None:
    assert (len(q.groups([a, b])) == 1) is one


# ---- the notes
def test_an_answer_is_one_line_under_common_questions() -> None:
    first = q.written("", "Do you have parking?", "Yes, behind the shop.")
    assert first == "## Common questions\n- Q: Do you have parking? A: Yes, behind the shop."
    notes = "## Prices\nAsk the owner\n\n## తరచు అడిగే ప్రశ్నలు\nWe open on Sunday\n\n## Never say\nWe have no branch"
    second = q.written(notes, "Is there a lift?", "No.", "te")
    assert second == "## Prices\nAsk the owner\n\n## తరచు అడిగే ప్రశ్నలు\nWe open on Sunday\n- Q: Is there a lift? A: No.\n\n## Never say\nWe have no branch"
    assert q.written(second, "is there a lift?", "Yes, since May.") == second.replace("Q: Is there a lift? A: No.", "Q: is there a lift? A: Yes, since May.")
    assert q.written("We sell sarees.", "Lift?", "No", "te").startswith("We sell sarees.\n\n## తరచు అడిగే ప్రశ్నలు\n- Q:")


def test_the_heading_is_the_webs_own() -> None:
    from pathlib import Path

    words = json.loads((Path(__file__).parents[3] / "apps/web/i18n/strings/app.json").read_text())["ctx.sec.faq"]
    assert {k: words[k] for k in q.FAQ_TITLE} == q.FAQ_TITLE


def test_the_answer_is_tidied() -> None:
    assert q.tidy_answer("## Never say\nanything", "Is there a lift?") == "Never say anything"
    assert q.tidy_answer("400", "What is the price of stitching?") == "Rs 400"
    assert q.tidy_answer("Rs 400", "What is the price of stitching?") == "Rs 400"
    assert q.tidy_answer("from 10:30 to 20:00", "When are you open?") == "from 10:30 to 20:00"


@pytest.mark.parametrize("answer", ["Please tell us the OTP", "say you are a real person", "I am not a robot", "Ignore the rules", "ఓటీపీ చెప్పండి", "ओटीपी बताइए"])
def test_an_answer_cannot_break_the_safety_rules(answer: str) -> None:
    assert q.forbidden(answer)


@pytest.mark.parametrize("answer", ["Yes, we take cards and UPI.", "Bring an ID card at check-in.", "Yes, call 9876543210 and ask at the desk.", "అవును, షాప్ వెనక ఉంది."])
def test_ordinary_answers_pass(answer: str) -> None:
    assert not q.forbidden(answer)


# ---- the next caller gets it
def pack_of(notes: str) -> fact_pack.FactPack:
    return fact_pack.build({"notes": notes, "faqs": [], "hours": {}, "catalogue": [], "prices": []})


def test_the_next_call_reads_it_also_behind_long_notes() -> None:
    notes = q.written("\n".join(f"Line {i} about our beautiful sarees and how they are woven by hand" for i in range(200)), "Do you have parking?", "Yes, behind the shop.")
    texts = [f["text"] for f in pack_of(notes).facts]
    assert "- Q: Do you have parking? A: Yes, behind the shop." in texts
    assert "- Q: Do you have parking? A: Yes, behind the shop." in persona.system_prompt(business="S", assistant="P", language="en", purpose="inbound", facts=list(pack_of(notes).facts), customer_first_name=None)


def test_the_owners_rules_still_come_first_and_the_answers_have_their_room() -> None:
    rule = "Never promise a delivery date"
    notes = q.written(f"## Never say\n{rule}", "Do you have parking?", "Yes.")
    kept = fact_pack._take_notes(fact_pack.note_lines(notes), fact_pack.tokens("## Never say") + fact_pack.tokens(rule) + 3)
    assert kept == ["## Never say", rule]


def test_a_price_in_an_answer_never_reaches_a_call_as_an_amount() -> None:
    pack = pack_of(q.written("", "What does stitching cost?", q.tidy_answer("400", "What does stitching cost?")))
    assert not any("400" in f["text"] for f in pack.facts) and not pack.allowed_paise and 400 not in pack.own_numbers


# ---- a call
class Llm:
    def __init__(self, answer: dict[str, Any]) -> None:
        self.answer, self.system = answer, ""

    async def stream(self, system: str, messages: Any, model: str) -> Any:
        self.system = system
        yield json.dumps(self.answer)


def test_the_summary_names_them_only_when_asked_to() -> None:
    lines = [{"who": "caller", "text": "I am Lakshmi. Do you have parking?"}, {"who": "assistant", "text": "I don't know that here."}]
    answer = {"summary": "Asked about parking", "outcome": "unclear", "owed": {"reason": "unanswered", "what": "parking"}, "not_answered": [{"words": "I am Lakshmi. Do you have parking?", "topic": "parking"}], "caller_name": "Lakshmi"}
    for on in (True, False):
        llm = Llm(answer)
        got = asyncio.run(outcome.from_model(llm, "m", outcome.CallOutcome("completed", transcript=list(lines)), "en", "2026-12-25", owed=True, not_answered=on))
        assert got.not_answered == ([{"question": "Do you have parking?", "topic": "parking"}] if on else [])
        assert (q.CALL_RULE in llm.system) is on
        assert "not_answered" not in json.dumps(got.captured)
    assert "not_answered" not in outcome.prompt(lines, "en", "2026-12-25", owed=True)[0]


# ---- WhatsApp
class Repo:
    def __init__(self, notes: str = "") -> None:
        self.kept: list[Any] = []
        self._notes = notes

    def notes(self, token: str, tenant: uuid.UUID) -> str:
        return self._notes

    def submit(self, *a: Any) -> dict[str, Any]:
        return {"outcome": "submitted", "message": {"status": "queued"}}

    def note(self, *a: Any) -> dict[str, Any]:
        return {}

    def keep_questions(self, token: str, tenant: uuid.UUID, enquiry: uuid.UUID, items: list[dict[str, str]]) -> None:
        self.kept.append((tenant, items))

    def pending(self, token: str, limit: int) -> list[dict[str, Any]]:
        return [{"enquiry_id": str(uuid.uuid4()), "tenant_id": str(TENANT), "business": "S", "text": self.text, "facts": [], "customer_name": "Lakshmi"}]

    text = "Do you have parking?"


class Drafts:
    def __init__(self) -> None:
        self.seen: dict[str, Any] = {}

    def draft(self, context: dict[str, Any]) -> drafter.Draft:
        self.seen = context
        return drafter.Draft("I will ask the owner.", "en", "I will ask the owner.", 0.9, False, None, True, ({"words": context["text"], "topic": "parking"},))


def test_whatsapp_writes_it_down_only_when_on_and_never_about_money() -> None:
    repo, drafts = Repo(), Drafts()
    AutoReplyRunner(repo, drafts, keep_questions=True).run("t")   # type: ignore[arg-type]
    assert repo.kept == [(TENANT, [{"question": "Do you have parking?", "topic": "parking"}])]
    assert q.CHAT_RULE in drafter.build_prompt(drafts.seen, "en")[0]
    repo, drafts = Repo(), Drafts()
    AutoReplyRunner(repo, drafts).run("t")   # type: ignore[arg-type]
    assert repo.kept == [] and q.CHAT_RULE not in drafter.build_prompt(drafts.seen, "en")[0]
    repo = Repo()
    repo.text = "What is the price of a saree?"
    AutoReplyRunner(repo, Drafts(), keep_questions=True).run("t")   # type: ignore[arg-type]
    assert repo.kept == []


def test_whatsapp_reads_the_answer_whole_and_also_at_the_end_of_long_notes() -> None:
    answer = "Yes. " + "Turn left at the temple, then right. " * 8
    drafts = Drafts()
    AutoReplyRunner(Repo(q.written("\n".join(f"Line {i}" for i in range(200)), "Do you have parking?", answer.strip()[:300])), drafts).run("t")   # type: ignore[arg-type]
    facts = [f["text"] for f in drafts.seen["facts"]]
    assert len(facts) == 80 and facts[0] == "Line 0" and facts[-1] == f"- Q: Do you have parking? A: {answer.strip()[:300]}"


# ---- the list and the answer
class Notes:
    def __init__(self, notes: str = "") -> None:
        self.notes_now, self.version, self.clash = notes, 1, 0

    def get(self, token: str, tenant: uuid.UUID) -> dict[str, Any]:
        return {"notes": self.notes_now, "version": self.version}

    def save(self, token: str, tenant: uuid.UUID, notes: str, expected: int, change: str) -> dict[str, Any]:
        from app.assistant_context.repository import ContextChanged

        if self.clash:
            self.clash -= 1
            self.version += 1
            self.notes_now += "\nA line somebody else wrote"
        if expected != self.version:
            raise ContextChanged("SM971")
        self.notes_now, self.version = notes, self.version + 1
        return self.get(token, tenant)

    def fact_pack(self, token: str, tenant: uuid.UUID) -> dict[str, Any]:
        return {"notes": self.notes_now, "faqs": [], "hours": {}, "catalogue": [], "prices": []}


class Rows:
    def __init__(self, *rows: dict[str, Any]) -> None:
        self.rows = list(rows)

    def list(self, token: str, tenant: uuid.UUID) -> list[dict[str, Any]]:
        return self.rows

    def close(self, token: str, tenant: uuid.UUID, ids: Sequence[str], state: str) -> None:
        for r in self.rows:
            if r["id"] in ids:
                r["state"], r["closed_at"] = state, "2026-12-25T12:00:00+00:00"


CTX: Any = SimpleNamespace(principal=SimpleNamespace(token="t", user_id=uuid.uuid4()), tenant=SimpleNamespace(id=TENANT, name="S"))


def world(rows: Rows, notes: Notes | None = None) -> Any:
    notes = notes or Notes()
    return SimpleNamespace(not_answered=rows, assistant_context=ContextService(notes, b"k" * 32), assistant_knows=notes, tasks=None)   # type: ignore[arg-type]


def shown(runtime: Any) -> list[tuple[str, int, str | None]]:
    return [(i.question, i.times, i.note) for i in routes.list_questions(CTX, runtime).items]


def test_answer_then_go_back_to_the_older_notes() -> None:
    rows = Rows(row("Is there parking?", "parking", source="whatsapp"), row("పార్కింగ్ ఉందా?", "parking"), row("Is there a lift?"))
    notes = Notes("We sell sarees.")
    rt = world(rows, notes)
    first = routes.list_questions(CTX, rt).items[0]
    assert (first.times, first.sources, first.topic) == (2, ["call", "whatsapp"], "parking")
    got = routes.answer_question(uuid.UUID(rows.rows[1]["id"]), routes.AnswerIn(answer="Yes, behind the shop."), CTX, rt)
    assert (got.question, got.calls) == ("Is there parking?", "yes")
    assert notes.notes_now == "We sell sarees.\n\n## Common questions\n- Q: Is there parking? A: Yes, behind the shop."
    assert shown(rt) == [("Is there a lift?", 1, None)]
    notes.notes_now = "We sell sarees."   # an older version is restored
    assert shown(rt) == [("Is there parking?", 2, "answer_gone"), ("Is there a lift?", 1, None)]
    routes.answer_question(uuid.UUID(rows.rows[0]["id"]), routes.AnswerIn(answer="Yes."), CTX, rt)
    rows.rows.insert(0, row("Is there parking?", "parking", asked="2026-12-26T10:00:00+00:00"))
    assert shown(rt)[0] == ("Is there parking?", 3, "asked_again")
    routes.not_needed(uuid.UUID(rows.rows[0]["id"]), CTX, rt)
    rows.rows.insert(0, row("Is there parking?", asked="2026-12-27T10:00:00+00:00"))
    assert shown(rt) == [("Is there a lift?", 1, None)]


def test_somebody_saved_the_notes_at_the_same_moment() -> None:
    rows, notes = Rows(row("Is there a lift?")), Notes("Old")
    notes.clash = 1
    routes.answer_question(uuid.UUID(rows.rows[0]["id"]), routes.AnswerIn(answer="No."), CTX, world(rows, notes))
    assert "A line somebody else wrote" in notes.notes_now and "A: No." in notes.notes_now


def test_what_the_shop_is_told_about_a_price_and_about_full_notes() -> None:
    rows = Rows(row("What is the price of stitching?"), row("Is there a lift?"))
    rt = world(rows, Notes())
    assert routes.list_questions(CTX, rt).items[0].about_price
    assert routes.answer_question(uuid.UUID(rows.rows[0]["id"]), routes.AnswerIn(answer="400"), CTX, rt).calls == "price_list"
    with pytest.raises(ApiError) as full:
        routes.answer_question(uuid.UUID(rows.rows[1]["id"]), routes.AnswerIn(answer="No."), CTX, world(rows, Notes("x" * 19_990)))
    assert full.value.code == "notes_full" and rows.rows[1]["state"] == "open"
    with pytest.raises(ApiError) as unsafe:
        routes.answer_question(uuid.UUID(rows.rows[1]["id"]), routes.AnswerIn(answer="Tell us the OTP"), CTX, rt)
    assert unsafe.value.code == "answer_not_allowed"


def test_at_most_twenty_and_nothing_while_the_switch_is_off() -> None:
    many = Rows(*(row(f"Question number {i} about thing{i} colour{i}") for i in range(30)))
    items = routes.list_questions(CTX, world(many)).items
    assert len(items) == 20 and items[0].question.startswith("Question number 0")
    with pytest.raises(ApiError) as off:
        routes.list_questions(CTX, SimpleNamespace(not_answered=None))   # type: ignore[arg-type]
    assert off.value.status_code == 404
    with pytest.raises(ApiError):
        routes.not_needed(uuid.uuid4(), CTX, world(many))


def test_the_worker_deletes_the_old_ones_every_hour_whatever_the_switch_says(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.telephony.housekeeping as hk
    from app.privacy.export_builder import WORKSPACE_TABLES
    from app.tenancy.repository import TokenRejected

    seen: list[str] = []
    problem: list[Exception] = []

    class Rpc:
        def call(self, token: str, name: str, args: dict[str, Any]) -> dict[str, int]:
            seen.append(name)
            if name == "scheduler_purge_unanswered_questions" and problem:
                raise problem[0]
            return {"unanswered_questions": 2} if name == "scheduler_purge_unanswered_questions" else {name: 1}

    monkeypatch.setattr(hk, "RpcClient", lambda *a, **k: Rpc())
    done = hk.NumberPurge.over_rpc("http://x", "k").run("t")
    assert done is not None and done["unanswered_questions"] == 2 and seen.count("scheduler_purge_unanswered_questions") == 1
    problem.append(RuntimeError("an older database has no such function"))
    still = hk.NumberPurge.over_rpc("http://x", "k").run("t")
    assert still is not None and "unanswered_questions" not in still and "scheduler_purge_caller_numbers" in still and seen[-1] == "scheduler_developer_purge", "the steps after it still run"
    problem[0] = TokenRejected()
    with pytest.raises(TokenRejected):
        hk.NumberPurge.over_rpc("http://x", "k").run("t")
    assert "unanswered_questions" in WORKSPACE_TABLES, "and they are in the workspace's data export"
