"""META_LEADS_CONNECT and the Facebook card (docs/contracts/meta-lead-ads.md piece 1): while the flag is off the card says "coming soon" and has no button, whatever the older single-Page settings say."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

from app.lead_sources import meta
from app.lead_sources.service import LeadSourcesService
from tests.dr_sources_fakes import FakeLeadSourcesRepository, Receiver


def meta_card(service: LeadSourcesService) -> dict[str, Any]:
    return next(c for c in service.cards("t", uuid.uuid4()) if c["kind"] == "meta")


def test_off_the_card_is_coming_soon_with_no_button_even_with_the_older_webhook_settings() -> None:
    card = meta_card(LeadSourcesService(FakeLeadSourcesRepository(), receiver=Receiver(), meta=meta.FakeMetaFetcher(), meta_app_secret="meta-app-secret"))
    assert card["status"] == "coming_soon" and card["available"] is False and card["state"] == "off"
    assert card["action"] == {"type": "none", "label": ""} and card["problem"] is None and card["can_disconnect"] is False and card["can_test"] is False
