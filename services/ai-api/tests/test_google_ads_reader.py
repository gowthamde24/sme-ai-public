"""A Google Ads lead (28 Dec 2026, release A): Google's test leads marked, no campaign claim (its ids would be cleaned to "[removed]": own fields come with migration 20261231998862), and a
consent only with the person's own wording and time.

Payloads follow Google's current webhook documentation (developers.google.com/google-ads/webhook/docs/implementation): int64 ids may come as JSON strings, column_name is deprecated and may be
missing, there is no consent field of Google's own, lead_submit_time is ISO-8601 and not promised on every lead. The database side is tests/integration/test_connect_google_ads.py."""

# ruff: noqa: E501

from __future__ import annotations

from typing import Any

import pytest

from app.lead_sources import form_templates
from app.lead_sources.service import LeadSourcesService


def lead(**more: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "lead_id": "TeSter-123-ABCDEFGHIJKLMNOPQRSTUVWXYZ",
        "api_version": "1.0",
        "form_id": "40000000000",
        "campaign_id": "12345678901",
        "google_key": "any-word",
        "user_column_data": [
            {"column_id": "FULL_NAME", "string_value": "Ravi Test"},
            {"column_id": "PHONE_NUMBER", "string_value": "+0098123456"},
            {"column_id": "CITY", "string_value": "Guntur"},
        ],
    }
    body.update(more)
    return body


@pytest.fixture
def switch(monkeypatch: pytest.MonkeyPatch) -> Any:
    def set_to(on: bool) -> None:
        monkeypatch.setattr(form_templates, "ENABLED", on)

    return set_to


@pytest.mark.parametrize("on", [True, False])
def test_the_lead_keeps_name_number_and_city_and_makes_no_campaign_claim(switch: Any, on: bool) -> None:
    switch(on)
    row = LeadSourcesService.form_row(lead(adgroup_id=555, asset_group_id="777"))
    assert row is not None
    assert row["name"] == "Ravi Test" and row["phone"] == "+0098123456" and row["external_id"].startswith("TeSter-123")
    assert row.get("city") == "Guntur" or "Guntur" in row.get("message", "")
    message = row.get("message", "")
    assert "campaign" not in message.lower() and "12345678901" not in message and "40000000000" not in message, message


@pytest.mark.parametrize("on", [True, False])
def test_googles_test_lead_is_marked(switch: Any, on: bool) -> None:
    switch(on)
    assert form_templates.GOOGLE_TEST_NOTE in (LeadSourcesService.form_row(lead(is_test=True)) or {}).get("message", "")
    assert form_templates.GOOGLE_TEST_NOTE not in (LeadSourcesService.form_row(lead(is_test=False)) or {}).get("message", "")
    assert form_templates.GOOGLE_TEST_NOTE not in (LeadSourcesService.form_row(lead()) or {}).get("message", "")


def test_only_the_test_mark_is_added() -> None:
    assert form_templates.google_notes({"campaign_id": "12345678901", "form_id": 9}) == []
    assert form_templates.google_notes({"is_test": True}) == [form_templates.GOOGLE_TEST_NOTE]
    assert form_templates.google_notes({"is_test": "true"}) == [form_templates.GOOGLE_TEST_NOTE]
    assert form_templates.google_notes({"is_test": False}) == []


def _consent_column(name: str | None = "I agree that City Dental may call or WhatsApp me about my enquiry") -> dict[str, Any]:
    item: dict[str, Any] = {"column_id": "CONSENT_1", "string_value": "Yes"}
    if name is not None:
        item["column_name"] = name
    return item


def test_with_the_switch_on_a_yes_with_its_wording_and_time_is_offered_as_consent(switch: Any) -> None:
    switch(True)
    body = lead(lead_submit_time="2026-12-27T10:30:00Z")
    body["user_column_data"].append(_consent_column())
    row = LeadSourcesService.form_row(body) or {}
    assert row.get("_ticked") is True
    assert row.get("_ctext") == "I agree that City Dental may call or WhatsApp me about my enquiry"
    assert row.get("_cat") == "2026-12-27T10:30:00Z", "the person's own time, from Google"


def test_without_googles_time_the_arrival_is_never_passed_off_as_the_time_of_consent(switch: Any) -> None:
    switch(True)
    body = lead()   # no lead_submit_time
    body["user_column_data"].append(_consent_column())
    row = LeadSourcesService.form_row(body) or {}
    assert "_cat" not in row and "_ticked" not in row, "no time: nothing to believe (these are our own form's words, which our hosted form may stamp with its arrival)"
    assert LeadSourcesService.consent_evidence("City Dental", row.get("_ctext"), row.get("_cat"), row.get("_cform")) is None


def test_without_real_wording_nothing_is_granted(switch: Any) -> None:
    switch(True)
    body = lead(lead_submit_time="2026-12-27T10:30:00Z")
    body["user_column_data"].append(_consent_column(name=None))   # column_name is deprecated and may not come
    row = LeadSourcesService.form_row(body) or {}
    assert LeadSourcesService.consent_evidence("City Dental", row.get("_ctext"), row.get("_cat"), row.get("_cform")) is None


def test_with_the_switch_off_a_google_answer_never_claims_consent(switch: Any) -> None:
    switch(False)
    body = lead(lead_submit_time="2026-12-27T10:30:00Z", consent="yes", consent_text="I agree to be called", consent_at="2026-12-27T10:30:00Z")
    body["user_column_data"].append(_consent_column())
    row = LeadSourcesService.form_row(body) or {}
    assert not any(k.startswith("_c") or k == "_ticked" for k in row), row
