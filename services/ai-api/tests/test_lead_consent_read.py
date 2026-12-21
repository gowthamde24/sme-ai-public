"""The lead page's "Permission to contact" (migration 20261231998610; 21 Dec 2026: a Meta reviewer looks for the proof of the ticked box, and the page showed none). The SQL is proven by
supabase/tests/database/436_lead_consent_read.test.sql; here the route, its shape and who may read."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

import pytest
from fastapi.exceptions import ResponseValidationError
from fastapi.testclient import TestClient

from app.lead_sources.service import LeadSourcesService
from tests.dr_sources_fakes import FakeLeadSourcesRepository
from tests.fakes import TENANT_A, auth, make_client

T = f"/v1/tenants/{TENANT_A.id}"
LEAD = str(uuid.uuid4())
FACEBOOK = {"phone": "granted", "whatsapp": "granted", "changed_at": "2026-12-21T21:26:52+00:00", "via": "facebook_form", "words": "Yes, call me or message me on WhatsApp about my enquiry."}


def client(answer: dict[str, Any] | None = FACEBOOK) -> TestClient:
    repo = FakeLeadSourcesRepository()
    repo.lead_consents = {LEAD: answer}
    c, _ = make_client(lead_sources=LeadSourcesService(repo))
    return c


def test_the_lead_page_reads_when_how_and_the_exact_words_the_person_ticked() -> None:
    r = client().get(f"{T}/leads/{LEAD}/consent", headers=auth("a_owner"))
    got = r.json()
    assert r.status_code == 200 and {k: v for k, v in got.items() if k != "changed_at"} == {k: v for k, v in FACEBOOK.items() if k != "changed_at"}
    assert got["changed_at"].startswith("2026-12-21T21:26:52")


def test_every_member_who_can_see_the_lead_may_read_it_and_nothing_else_is_said_about_a_lead_they_cannot_see() -> None:
    c = client()
    for who in ("a_owner", "a_admin", "a_sales", "a_viewer"):
        assert c.get(f"{T}/leads/{LEAD}/consent", headers=auth(who)).status_code == 200, who
    assert c.get(f"{T}/leads/{uuid.uuid4()}/consent", headers=auth("a_owner")).status_code == 404   # the database answered null: not visible, or not there
    assert c.get(f"{T}/leads/not-an-id/consent", headers=auth("a_owner")).status_code == 404
    assert c.get(f"/v1/tenants/{uuid.uuid4()}/leads/{LEAD}/consent", headers=auth("a_owner")).status_code in (403, 404)


def test_an_erased_person_and_a_person_who_never_said_yes_are_shown_as_unknown_without_words() -> None:
    blank = {"phone": "unknown", "whatsapp": "unknown", "changed_at": None, "via": None, "words": None}
    assert client(blank).get(f"{T}/leads/{LEAD}/consent", headers=auth("a_owner")).json() == blank


def test_a_word_the_web_does_not_know_never_leaves_the_api() -> None:
    with pytest.raises(ResponseValidationError):   # refused by the strict model: the web is never handed a word it has no text for
        client({**FACEBOOK, "via": "carrier_pigeon"}).get(f"{T}/leads/{LEAD}/consent", headers=auth("a_owner"))
