"""Builds 'Have us set it up' from the settings: None unless SUPPORT_REQUESTS=on (every route then answers 404)."""

# ruff: noqa: E501

from __future__ import annotations

from app.config import Settings
from app.support_requests.repository import PostgrestSupportRequestsRepository
from app.support_requests.service import SupportRequests


def build_support_requests(settings: Settings, rest_url: str, anon_key: str) -> SupportRequests | None:
    if settings.support_requests != "on":
        return None
    return SupportRequests(PostgrestSupportRequestsRepository(rest_url, anon_key))
