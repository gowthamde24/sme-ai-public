"""The "Lead" event of the public early-access form for Meta's Conversions API (docs/contracts/ad-measurement.md). OFF unless META_CAPI_LEAD, the dataset id and the access token are all set.

It is measurement, never part of the sign-up: it runs after the entry is saved and the visitor has their answer, it never raises, and a request it does not understand is dropped, not refused.
Sent: the event name, time and id, the page's address on our own public site without its query, the visitor's browser (user agent, which Meta requires for a website event), Meta's own click and browser ids when the browser
has them, and the e-mail and phone as SHA-256 hashes. Nothing else: no name, no town, no business type, no IP address. Nothing logged identifies a person."""

# ruff: noqa: E501

from __future__ import annotations

import hashlib
import logging
import re
import time
import urllib.parse
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

import httpx

logger = logging.getLogger("app.dpdp.ad_lead")
GRAPH_BASE = "https://graph.facebook.com"
_EVENT_ID = re.compile(r"[A-Za-z0-9._:-]{8,64}")
_META_ID = re.compile(r"fb\.[0-2]\.[0-9]{10,16}\.[A-Za-z0-9_-]{1,500}")   # the `_fbc` and `_fbp` cookies
_DATASET = re.compile(r"[0-9]{5,32}")
NOTICE_VERSION_WITH_ADS = "2026-12-11"   # the first privacy notice that describes this: under an older one nothing is asked, recorded or sent


@dataclass(frozen=True)
class AdConsent:
    """What the browser sent for a visitor who agreed to ad measurement, already checked."""

    event_id: str
    page_url: str
    user_agent: str
    fbc: str | None = None
    fbp: str | None = None


def _page(value: Any, hosts: frozenset[str]) -> str | None:
    """https://host/path of OUR public site only: a query or a fragment may carry anything, so neither is passed on."""
    if not isinstance(value, str) or len(value) > 2000:
        return None
    try:
        parts = urllib.parse.urlsplit(value.strip())
        host = parts.hostname
    except ValueError:
        return None
    if parts.scheme != "https" or not host or host not in hosts or "@" in parts.netloc:
        return None
    return f"https://{host}{parts.path}"[:300]


def _meta_id(value: Any) -> str | None:
    return value if isinstance(value, str) and _META_ID.fullmatch(value) else None


def parse_ad(raw: Any, hosts: frozenset[str]) -> AdConsent | None:
    """None unless the visitor said yes (`consent` is exactly true) and the event can be sent as Meta requires. Never raises: a bad value must not cost anyone their sign-up."""
    if not isinstance(raw, Mapping) or raw.get("consent") is not True:
        return None
    event_id, page, agent = raw.get("event_id"), _page(raw.get("page_url"), hosts), raw.get("user_agent")
    if not isinstance(event_id, str) or not _EVENT_ID.fullmatch(event_id) or page is None or not isinstance(agent, str) or not agent.strip():
        return None
    return AdConsent(event_id, page, "".join(c for c in agent.strip() if c.isprintable())[:512], _meta_id(raw.get("fbc")), _meta_id(raw.get("fbp")))


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def phone_digits(phone: str | None) -> str | None:
    """The number with its country code and no sign, as Meta matches it. The form is for India: ten digits that start 6 to 9 get 91. A number we cannot place is not sent."""
    text = (phone or "").strip()
    digits = re.sub(r"[^0-9]", "", text)
    if text.startswith("+") or digits.startswith("00"):
        digits = digits.lstrip("0")
    else:
        if len(digits) == 11 and digits.startswith("0"):
            digits = digits[1:]
        if len(digits) == 10 and digits[0] in "6789":
            digits = "91" + digits
        elif not (len(digits) == 12 and digits.startswith("91")):
            return None
    return digits if 8 <= len(digits) <= 15 else None


class AdLeadSender:
    def __init__(self, dataset_id: str, access_token: str, *, graph_version: str, test_event_code: str | None = None, client: httpx.Client | None = None, clock: Callable[[], float] = time.time, site_hosts: frozenset[str] = frozenset()) -> None:
        self.site_hosts = site_hosts
        self._url = f"{GRAPH_BASE}/{graph_version}/{dataset_id}/events"
        self._token, self._test_code, self._clock = access_token, test_event_code, clock
        self._client = client or httpx.Client(timeout=httpx.Timeout(3.0, connect=2.0))

    def stamp(self) -> int:
        """The moment of the sign-up, taken when the entry is saved: the event carries it even when it is sent later."""
        return int(self._clock())

    def event(self, ad: AdConsent, email: str | None, phone: str | None, at: int | None = None) -> dict[str, Any]:
        user: dict[str, Any] = {"client_user_agent": ad.user_agent}
        if email and email.strip():
            user["em"] = [_hash(email.strip().lower())]
        digits = phone_digits(phone)
        if digits:
            user["ph"] = [_hash(digits)]
        if ad.fbc:
            user["fbc"] = ad.fbc
        if ad.fbp:
            user["fbp"] = ad.fbp
        return {"event_name": "Lead", "event_time": at if at is not None else int(self._clock()), "event_id": ad.event_id, "action_source": "website", "event_source_url": ad.page_url, "user_data": user}

    def send(self, ad: AdConsent, email: str | None, phone: str | None, at: int | None = None) -> None:
        """One try, a short wait, never raises. The log holds the outcome and the HTTP status, nothing else."""
        try:
            body: dict[str, Any] = {"data": [self.event(ad, email, phone, at)]}
            if self._test_code:
                body["test_event_code"] = self._test_code
            answer = self._client.post(self._url, json=body, headers={"Authorization": f"Bearer {self._token}"})
            logger.info("ad_lead sent=%s status=%d", answer.is_success, answer.status_code)
        except Exception as exc:  # measurement only: whatever goes wrong, the sign-up is already saved
            logger.warning("ad_lead sent=False error=%s", type(exc).__name__)


def build_sender(*, on: bool, dataset_id: str | None, access_token: str | None, graph_version: str, test_event_code: str | None = None, site_hosts: str = "") -> AdLeadSender | None:
    if not on:
        return None
    dataset, token = (dataset_id or "").strip(), (access_token or "").strip()
    if not _DATASET.fullmatch(dataset) or not token:
        logger.warning("META_CAPI_LEAD is on but the dataset id or the access token is missing or malformed: no event is sent")
        return None
    hosts = frozenset(h.strip().lower() for h in site_hosts.split(",") if h.strip())
    return AdLeadSender(dataset, token, graph_version=graph_version, test_event_code=(test_event_code or "").strip() or None, site_hosts=hosts)
