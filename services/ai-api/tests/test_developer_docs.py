"""The developer docs (docs/developer/) say what the code does: every error code they list exists, every scope and every route of the generated OpenAPI file is mentioned, every webhook event is named, and no page promises what does not exist."""

# ruff: noqa: E501

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DOCS = ROOT / "docs" / "developer"
PAGES = ("README.md", "quick-start.md", "authentication.md", "endpoints.md", "idempotency.md", "errors.md", "rate-limits.md", "webhooks.md", "sandbox-and-live.md", "versioning-and-deprecation.md")


def text(name: str) -> str:
    return (DOCS / name).read_text()


def known_codes() -> set[str]:
    catalogue = {c["code"] for c in json.loads((ROOT / "packages/contracts/error_codes.json").read_text())["codes"]}
    # the developer API raises its own key and idempotency words through `_refused(<status>, "<code>", ...)`
    source = "\n".join(p.read_text() for p in (ROOT / "services/ai-api/app/developer_api").glob("*.py"))
    return catalogue | set(re.findall(r"_refused\(\d+, \"([a-z_]+)\"", source))


def test_every_page_exists_and_the_index_links_to_every_other_page() -> None:
    for name in PAGES:
        assert (DOCS / name).is_file(), name
    index = text("README.md")
    for name in PAGES[1:]:
        assert f"({name})" in index, f"README does not link {name}"


def test_every_error_code_in_the_errors_table_exists() -> None:
    table = [line for line in text("errors.md").splitlines() if line.startswith("| `")]
    documented = {re.match(r"\| `([a-z_]+)`", line).group(1) for line in table}  # type: ignore[union-attr]
    assert len(documented) >= 15
    missing = documented - known_codes()
    assert not missing, f"documented but not in the code or the error catalogue: {sorted(missing)}"


def test_every_error_code_named_in_the_other_pages_exists() -> None:
    used: set[str] = set()
    for name in PAGES:
        used |= set(re.findall(r"`((?:[a-z]+_)+[a-z]+)`", text(name)))
    codes_like = {u for u in used if re.search(r"(?:invalid|missing|required|conflict|not_|too_many|rate_limited|wallet|live_not|idempotency|consent)", u)}
    assert "consent_required" in codes_like and "idempotency_conflict" in codes_like
    # `leads:write`-style scopes and field names are not codes; only the words the docs present as an error are checked
    asked = {u for u in codes_like if u not in {"idempotency_key", "not_connected", "next_step_at", "consent_given"}}
    unknown = {u for u in asked if u not in known_codes() and u.upper() != u}
    allowed_fields = {"missing_scope"}
    assert not (unknown - allowed_fields), f"named like an error code but unknown: {sorted(unknown)}"


def test_every_route_of_the_generated_openapi_and_every_scope_is_documented() -> None:
    spec = json.loads((ROOT / "docs/contracts/developer-api.openapi.json").read_text())
    endpoints = text("endpoints.md")
    for path in spec["paths"]:
        short = path.removeprefix("/api/v1")
        short = re.sub(r"/\{[a-z_]+\}", "", short) or "/me"
        assert short in endpoints, f"{path} is not in endpoints.md"
    scopes = "leads:write leads:read calls:write calls:read campaigns:write campaigns:read usage:read webhooks".split()
    for scope in scopes:
        assert f"`{scope}`" in text("authentication.md"), scope


def test_every_webhook_event_the_code_sends_is_named_and_the_retry_schedule_is_true() -> None:
    from app.webhooks_out.retry import BACKOFF_S
    from app.webhooks_out.service import EVENTS

    page = text("webhooks.md")
    for event in (*EVENTS, "test.ping"):
        assert f"`{event}`" in page, event
    assert BACKOFF_S == (60, 300, 1800, 7200, 21600), "the docs say 1 minute, 5 minutes, 30 minutes, 2 hours and 6 hours"
    assert "1 minute, 5 minutes, 30 minutes, 2 hours and 6 hours" in page and "256 KB" in page
    assert "Stack19-Signature" in page and "whsec_" in page


def test_the_deprecation_policy_says_twelve_months_and_live_keys_are_not_promised() -> None:
    policy = text("versioning-and-deprecation.md")
    assert "12 months" in policy and "additive" in policy.lower()
    live = text("sandbox-and-live.md")
    assert "do not exist yet" in live and "live_not_available" in live
