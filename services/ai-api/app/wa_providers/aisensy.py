"""AiSensy (docs/contracts/wa-provider-connectors.md; wiki.aisensy.com "API Reference Docs", read 1 Dec 2026). SEND-ONLY: an API campaign bound to an approved template and set Live is called with
`POST https://backend.aisensy.com/campaign/t1/api/v2` and `{apiKey, campaignName, destination, userName, source, templateParams[], media, buttons, ...}`. The response body is not documented on the page read, so a 2xx
means only "AiSensy accepted it": never shown as delivered. Their webhooks are on a plan most small shops do not have, so there is no inbound side."""

# ruff: noqa: E501

from __future__ import annotations

import re

from app.outbound_http import GuardedHttp, HttpResult
from app.wa_providers.errors import ProviderError

SEND_URL = "https://backend.aisensy.com/campaign/t1/api/v2"
HOST = "backend.aisensy.com"
_PHONE = re.compile(r"^\+[1-9][0-9]{7,14}$")
_CAMPAIGN = re.compile(r"^[A-Za-z0-9 _.\-]{1,100}$")
MAX_PARAMS = 10
MAX_VALUE = 1024


def _check(result: HttpResult) -> None:
    code = result.status
    if code in (401, 403):
        raise ProviderError("credentials_rejected")
    if code == 429:
        raise ProviderError("rate_limited", retry_after_s=result.retry_after_s)
    if code in (400, 404, 422):
        raise ProviderError("template_not_ready")   # the campaign is missing, not Live, or its template is not approved: AiSensy gives no finer word
    if not result.ok:
        raise ProviderError("unavailable", retry_after_s=result.retry_after_s)


class AiSensyClient:
    def __init__(self, api_key: str, http: GuardedHttp | None = None) -> None:
        if not api_key or len(api_key) > 2000 or any(c in api_key for c in "\r\n "):
            raise ProviderError("credentials_rejected")
        self._key, self._http = api_key, http or GuardedHttp()

    def __repr__(self) -> str:
        return "AiSensyClient(key=<hidden>)"

    def send_campaign(self, phone_e164: str, campaign_name: str, user_name: str, template_params: list[str]) -> None:
        """Hand one approved template (through its Live API campaign) to AiSensy. Returns nothing: there is no message id to keep."""
        if not _PHONE.match(phone_e164) or not _CAMPAIGN.match(campaign_name) or not 1 <= len(user_name.strip()) <= 100 or len(template_params) > MAX_PARAMS or any(len(v) > MAX_VALUE for v in template_params):
            raise ProviderError("invalid_request")
        body = {"apiKey": self._key, "campaignName": campaign_name, "destination": phone_e164, "userName": user_name.strip(), "source": "stack19", "templateParams": template_params, "media": {}, "buttons": [], "carouselCards": [], "location": {}, "attributes": {}}
        _check(self._http.request("POST", SEND_URL, json_body=body, allowed_host=lambda h: h == HOST))
