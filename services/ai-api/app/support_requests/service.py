"""What the routes share: the repository and the per-workspace window (5 requests an hour; the database counts too and is the authority)."""

# ruff: noqa: E501

from __future__ import annotations

from app.integrations.ratelimit import SlidingWindow
from app.support_requests.repository import SupportRequestsRepository

# the closed list of tools a shop may ask us to set up: the ids of the Connectors page without their in/out prefix (the same words the database accepts)
TOOLS = (
    "website", "missed_calls", "meta", "click_to_whatsapp", "indiamart", "email_forward", "google_ads", "sheets", "files", "whatsapp",
    "hubspot", "zoho_crm", "leadsquared", "selldo", "pipedrive", "freshsales", "kylas", "bitrix24", "salesforce", "google_sheets", "airtable", "notion",
    "google_calendar", "calendly", "calcom", "outlook", "google_contacts", "webhooks", "developer_api",
)


class SupportRequests:
    def __init__(self, repo: SupportRequestsRepository) -> None:
        self.repo = repo
        self.window = SlidingWindow(5, 3600.0)
