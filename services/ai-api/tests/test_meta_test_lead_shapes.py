"""What Meta's Lead Ads Testing Tool leads look like to the importer (3 Dec 2026): a placeholder answer ('<test lead: dummy data for phone_number>') is not a person's answer; a form with an e-mail question gets Meta's test e-mail and
IS imported, marked as a test (kept out of the counts and reports). The importer stays strict: no staging exception. Invented values."""

# ruff: noqa: E501
from __future__ import annotations

import pytest

from app.lead_sources.meta import LeadgenRef, MetaError, lead_with_consent

REF = LeadgenRef("9001", "100", "77")


def tool_lead(*pairs: tuple[str, str]) -> dict[str, object]:
    return {"id": "9001", "created_time": "2026-12-01T16:49:09+0000", "form_id": "77", "field_data": [{"name": n, "values": [v]} for n, v in pairs]}


def read(body: dict[str, object]) -> dict[str, object]:
    return lead_with_consent(body, REF, lambda form_id: None)


def test_a_testing_tool_lead_on_a_form_that_asks_a_phone_has_only_placeholders_and_is_dropped_as_no_contact() -> None:
    body = tool_lead(("full_name", "<test lead: dummy data for full_name>"), ("phone_number", "<test lead: dummy data for phone_number>"))
    with pytest.raises(MetaError) as why:
        read(body)
    assert why.value.reason == "no_contact"


def test_a_testing_tool_lead_on_a_form_that_asks_an_email_is_imported_and_marked_a_test() -> None:
    row = read(tool_lead(("full_name", "<test lead: dummy data for full_name>"), ("email", "test@fb.com"), ("phone_number", "<test lead: dummy data for phone_number>")))
    assert row["email"] == "test@fb.com" and "phone" not in row and row.get("is_test") is True and "name" not in row


def test_a_real_phone_typed_into_the_form_preview_is_imported_and_is_not_a_test() -> None:
    row = read(tool_lead(("full_name", "Asha Test"), ("phone_number", "+91 90000 12345")))
    assert row["phone"] == "+91 90000 12345" and row["name"] == "Asha Test" and not row.get("is_test")


def test_a_name_only_lead_is_dropped() -> None:
    with pytest.raises(MetaError):
        read(tool_lead(("full_name", "Asha Test"), ("what_is_your_budget", "5000")))
