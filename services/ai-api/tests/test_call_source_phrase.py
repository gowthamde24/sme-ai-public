"""A call-back to an enquiry says where the enquiry was sent (Release C, 16 Dec 2026): the lead's source tag travels from the database's call facts to the opening on EVERY path that opens a call we placed.
Paths proved here, one test each: (1) placing (Plivo-style `PlivoOutbound.place`): only a speed-to-lead call keeps the source, (2) the Plivo answer, (3) the VoiceLink answer, (4) the opening rebuilt without the AI words
(`call_opening`), (5) the task dialer's own record of the opening. Outbound stays OFF in production: nothing is dialled here, no network."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import uuid
from types import SimpleNamespace
from typing import Any

from app.opening import render
from app.telephony import call_opening, plivo_outbound
from app.telephony.plivo_outbound import PENDING, answer_query, opening_for
from tests.test_dv_browser_voice import arun, until
from tests.test_pl_outbound import (
    LEAD,
    OUT,
    PERSON,
    ROW,
    TENANT,
    _client,
    _live,
    outbound_service,
    signed_query,
)
from tests.test_voicelink_outbound import ROW as VL_ROW
from tests.test_voicelink_outbound import (
    VL_LINE,
    LineStore,
    out_service,
    outbound_call,
    placed_custom,
)

WEBSITE = "I'm calling about the enquiry you sent on our website. Is this a good time to talk?"


def test_the_opening_for_a_task_or_goal_call_with_a_source_says_where_the_enquiry_was_sent() -> None:
    for kind in ("goal", "task"):
        said = opening_for(kind, "en", source_tag="website_form")
        assert said is not None and said.endswith(WEBSITE) and "AI assistant" in said, kind
        assert "Facebook form" in (opening_for(kind, "te", source_tag="meta_lead_ads") or "")
    plain_name = opening_for("task", "en", say_ai=False, source_tag="indiamart")
    assert plain_name is not None and "AI assistant" not in plain_name and "IndiaMART" in plain_name, "with the AI mention off the line is the name only, and still says where"
    usual = opening_for("task", "en")
    for tag in (None, "google_sheet", "csv_import"):
        assert opening_for("task", "en", source_tag=tag) == usual, tag
    for lang in ("ta", "ml", "mr"):
        assert opening_for("task", lang, source_tag="website_form") == render.default_line(lang, True), "a language with no phrase still says it is about the enquiry"
    for tag in ("google_ads", "email_forward", "99acres", "whatsapp"):
        assert opening_for("task", "en", source_tag=tag) == render.default_line("en", True), "the person wrote to the business; the place has no phrase"
    assert opening_for("test", "en", source_tag="website_form") == opening_for("test", "en"), "the line-check is never an enquiry call"


def test_path_1_placing_keeps_the_source_only_for_a_speed_to_lead_call_back() -> None:
    out, _, _ = _live(proof_source="website_form")
    placed = out.place("tok", TENANT, PERSON, lead_id=LEAD, approval_kind="standing_rule", purpose="sales_followup", kind="task", job="speed_to_lead")
    assert placed.source_tag == "website_form" and PENDING.take_source(placed.call_id) == "website_form"
    assert PENDING.take_source(placed.call_id) is None, "taken once"
    for job in (None, "followups", "store_visits", "offers"):
        out, _, _ = _live(proof_source="website_form")
        other = out.place("tok", TENANT, PERSON, lead_id=LEAD, approval_kind="standing_rule", purpose="sales_followup", kind="task", job=job)
        assert other.source_tag is None and PENDING.take_source(other.call_id) is None, job
    out, _, _ = _live(proof_source=None)   # the database named no source
    assert out.place("tok", TENANT, PERSON, lead_id=LEAD, approval_kind="standing_rule", purpose="sales_followup", kind="task", job="speed_to_lead").source_tag is None


def test_path_2_the_plivo_answer_opens_with_the_phrase_of_the_leads_source() -> None:
    from app.telephony.plivo_routes import BOOK

    BOOK._items.clear()
    query = answer_query(ROW, TENANT, "en", "visit_reminder", "task")
    PENDING.keep_source(ROW, "website_form")
    from tests.test_pl_outbound import ring_out

    params = ring_out()
    r = _client(outbound_service()).post(f"{OUT}?{query}", data=params, headers=signed_query(f"{OUT}?{query}", params))
    assert r.status_code == 200 and "<Stream" in r.text
    admitted = BOOK._items[params["CallUUID"]].outbound
    assert admitted is not None and admitted.source_tag == "website_form" and (admitted.opening_line or "").endswith(WEBSITE)
    assert PENDING.take_source(ROW) is None, "the answer took it"


@arun
async def test_path_3_the_voicelink_answer_opens_with_the_phrase_of_the_leads_source() -> None:
    from unittest import mock

    from app.telephony import voicelink_routes

    seen: list[Any] = []

    async def stub(*args: Any, **kwargs: Any) -> None:
        seen.append(kwargs["outbound"])

    PENDING.keep_source(VL_ROW, "meta_lead_ads")
    with mock.patch.object(voicelink_routes, "run_admitted", stub):
        sim, task = await outbound_call(out_service(store=LineStore(line=VL_LINE)), placed_custom(k="task", lang="en"))
        await until(lambda: bool(seen), 5)
        await sim.hang_up()
        await asyncio.wait_for(task, 10)
    assert seen[0].source_tag == "meta_lead_ads" and (seen[0].opening_line or "").endswith("I'm calling about the enquiry you sent on our Facebook form. Is this a good time to talk?")


def test_path_4_the_opening_rebuilt_without_the_ai_words_still_says_where_the_enquiry_was_sent() -> None:
    outbound = SimpleNamespace(goal="Follow up.", opening_line=opening_for("task", "en", source_tag="website_form"), owner_test=False, kind="task", tone="friendly", source_tag="website_form")
    said = call_opening.call_opening("en", business="Neelambari Silks", assistant=None, training=None, say_ai=False, outbound=outbound)
    assert said.startswith("Hello, this is Neelambari Silks.") and "enquiry you sent on our website" in said and "AI assistant" not in said
    with_ai = call_opening.call_opening("en", business="Neelambari Silks", assistant=None, training=None, say_ai=True, outbound=outbound)
    assert with_ai.startswith("Hello, this is the AI assistant of Neelambari Silks.") and "enquiry you sent on our website" in with_ai
    outbound.source_tag = None
    outbound.opening_line = opening_for("task", "en")
    assert "enquiry you sent" not in call_opening.call_opening("en", business="Neelambari Silks", assistant=None, training=None, say_ai=True, outbound=outbound)


def test_path_5_the_task_dialers_record_of_the_opening_says_where_too() -> None:
    from tests.test_pl_tasks import ask, dialer_for

    dialer, _, _ = dialer_for()
    original = dialer._outbound.place

    def place(*args: Any, **kwargs: Any) -> Any:
        placed = original(*args, **kwargs)
        return SimpleNamespace(call_id=placed.call_id, provider_call_id=placed.provider_call_id, state=placed.state, source_tag="website_form")

    dialer._outbound.place = place   # type: ignore[method-assign]
    result = ask(dialer, template="call_new_leads")
    assert result.transcript and "enquiry you sent on our website" in result.transcript[0]["text"], result.transcript


def test_the_module_still_exports_what_the_routes_import() -> None:
    assert plivo_outbound.PENDING is PENDING and callable(PENDING.keep_source) and callable(PENDING.take_source) and uuid.UUID(int=0) != LEAD
