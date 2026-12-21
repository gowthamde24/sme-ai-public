"""The launch switch (14 Dec 2026, migration 20261231998070; docs/contracts/launch.md): everything is deployed hidden and the owner opens public sign-up with ONE button.

  GET  /v1/public/launch           {open: false} | {open: true, since}: no sign-in, cached for 15 seconds, nothing else in it (the website's and the app's sign-up buttons read it)
  GET  /v1/admin/launch            the owner's view: the state, who and when, and a PRE-FLIGHT of green / amber / red checks computed from real state (ADMIN_ACTIONS)
  POST /v1/admin/launch/open       {confirm: "LAUNCH", reason}   owner only; no per-action authenticator code (asked at sign-in only); one audit row
  POST /v1/admin/launch/close      {confirm: "CLOSE", reason}    the same; closing only closes sign-ups

The single source of truth is the database row signup.settings.open. The environment keeps only the hard "never" overrides (NEXT_PUBLIC_SIGNUP_OPEN=0 on the web, SIGNUP_OPEN off on the API)."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated, Any

import httpx
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app.admin.plus import PLUS_ERRORS, _guard
from app.auth.deps import PrincipalDep, Runtime, get_runtime
from app.errors import ApiError, not_found
from app.rpc_base import RpcClient

logger = logging.getLogger("app.launch")
PUBLIC_TTL_S = 15.0
PROBE_TTL_S = 60.0


@dataclass(frozen=True)
class LaunchFacts:
    """What the pre-flight knows about THIS deployment: closed words and booleans only, never a key or a value."""

    signup_open: bool = False
    phone_sender: str = "none"
    pricing_v2: bool = False
    billing_provider: str = "fake"
    cashfree_live_ok: bool = False
    llm_provider: str = "fake"
    llm_key_present: bool = False
    voice_key_present: bool = False
    whatsapp_sender: str = "fake"
    whatsapp_number_set: bool = False
    developer_api: str = "off"
    webhooks_out: str = "off"
    telephony_llm: str = "haiku"
    supabase_url: str = ""
    anon_key: str = ""


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class OpenIn(_In):
    confirm: str = Field(max_length=20)
    reason: str = Field(min_length=3, max_length=300)


SIGNUP_KEYS = ("phone_required", "free_start_paise", "email_only_paise", "free_start_daily_cap", "email_only_daily_cap", "free_starts_today")


PAYING_START_PLAN = "free_trial"   # plan-id-ok: the settings value itself is checked here. The plan id behind "Pay per use" for a new business: charged, with the sign-up credit and the smaller first AI allowance (migration 20261231998100)


def signup_settings(db: dict[str, Any]) -> dict[str, Any]:
    """The sign-up settings as the console shows and edits them (the six keys of docs/contracts/admin-launch-settings.md); a key the database did not answer is null."""
    return {k: db.get(k) for k in SIGNUP_KEYS}


class SignupSettingsIn(_In):
    """PUT /v1/admin/launch/signup-settings: only the fields sent are changed. The bounds are business limits (16 Dec 2026): a free start up to Rs 500, daily caps up to 5,000. `open` is not here: the LAUNCH button is the only way to open or close sign-up."""

    confirm: str = Field(max_length=30)
    reason: str = Field(min_length=3, max_length=300)
    phone_required: bool | None = None
    free_start_paise: int | None = Field(default=None, ge=0, le=50_000)
    email_only_paise: int | None = Field(default=None, ge=0, le=50_000)
    free_start_daily_cap: int | None = Field(default=None, ge=0, le=5_000)
    email_only_daily_cap: int | None = Field(default=None, ge=0, le=5_000)


class LaunchService:
    def __init__(self, rest_url: str, anon_key: str, facts: LaunchFacts, *, client: httpx.Client | None = None, probe: httpx.Client | None = None,
                 clock: Callable[[], float] = time.monotonic, now: Callable[[], datetime] = lambda: datetime.now(UTC)) -> None:
        self._rpc = RpcClient(rest_url, anon_key, PLUS_ERRORS, client=client)   # the database's coded refusals (typed word, reason, step-up, not staff) reach the routes as their own words
        self._anon = anon_key
        self._facts = facts
        self._probe = probe
        self._clock = clock
        self._now = now
        self._cached: tuple[float, dict[str, Any]] | None = None
        self._auth: tuple[float, dict[str, Any] | None] | None = None

    def close(self) -> None:
        self._rpc.close()

    # ------------------------------------------------------------------ the public read
    def public_state(self) -> dict[str, Any]:
        """{open: false} or {open: true, since}. Cached 15 s per process. When the database cannot be asked the last answer stands (never "open" by guess); with no earlier answer it is closed."""
        t = self._clock()
        if self._cached is not None and t - self._cached[0] < PUBLIC_TTL_S:
            return self._cached[1]
        try:
            got = self._rpc.object(self._anon, "launch_state", {})
            state: dict[str, Any] = {"open": True, "since": got.get("since")} if got.get("open") is True else {"open": False}
        except Exception as exc:  # noqa: BLE001 - the website must always get an answer
            logger.warning("launch state could not be read: %s", exc.__class__.__name__)
            state = self._cached[1] if self._cached is not None else {"open": False}
        self._cached = (t, state)
        return state

    # ------------------------------------------------------------------ the owner's view
    def status(self, token: str) -> dict[str, Any]:
        db = {**self._rpc.object(token, "admin_launch_status", {}), "new_tenant_plan": self._starting_plan(token)}
        return {
            "open": db.get("open") is True, "since": db.get("opened_at"), "by": db.get("opened_by"), "closed_at": db.get("closed_at"),
            "waitlist_count": db.get("waitlist_count"), "preflight": self.preflight(db), "signup": signup_settings(db),
        }

    def _starting_plan(self, token: str) -> str | None:
        """The plan a new business starts on (the staff console's Platform page changes it); None when it could not be read."""
        try:
            got = self._rpc.object(token, "admin_signup_default_plan_get", {}).get("plan")
        except Exception as exc:  # noqa: BLE001 - the page must still show every other check
            logger.warning("the starting plan could not be read: %s", exc.__class__.__name__)
            return None
        return got if isinstance(got, str) else None

    def set_signup_settings(self, token: str, body: SignupSettingsIn) -> dict[str, Any]:
        """Change one or more of the sign-up settings (owner only; the typed word LAUNCH-SETTINGS; a reason; one audit row). Only the fields that were sent are changed."""
        changes = body.model_dump(exclude={"confirm", "reason"}, exclude_unset=True)
        changes = {k: v for k, v in changes.items() if v is not None}
        if not changes:
            raise ApiError(422, "validation_error", "Send at least one setting to change.", extra={"fields": ["settings"]})
        out = self._rpc.object(token, "admin_launch_settings_set", {"p_changes": changes, "p_confirm": body.confirm, "p_reason_text": body.reason})
        return {"signup": signup_settings(out), "changed": list(out.get("changed") or [])}

    def set_open(self, token: str, opened: bool, body: OpenIn) -> dict[str, Any]:
        out = self._rpc.object(token, "admin_launch_set", {"p_open": opened, "p_confirm": body.confirm, "p_reason_text": body.reason})
        self._cached = None   # the very next public read sees it on this instance (others within 15 s)
        return out

    # ------------------------------------------------------------------ the pre-flight
    def _auth_settings(self) -> dict[str, Any] | None:
        t = self._clock()
        if self._auth is not None and t - self._auth[0] < PROBE_TTL_S:
            return self._auth[1]
        got: dict[str, Any] | None = None
        f = self._facts
        if f.supabase_url and f.anon_key:
            try:
                client = self._probe or httpx.Client(timeout=httpx.Timeout(4.0, connect=3.0))
                r = client.get(f"{f.supabase_url.rstrip('/')}/auth/v1/settings", headers={"apikey": f.anon_key})
                body = r.json() if r.is_success else None
                got = body if isinstance(body, dict) else None
            except Exception as exc:  # noqa: BLE001
                logger.warning("auth settings could not be read: %s", exc.__class__.__name__)
        self._auth = (t, got)
        return got

    def preflight(self, db: dict[str, Any]) -> list[dict[str, Any]]:
        f = self._facts
        checks: list[dict[str, Any]] = []

        def add(key: str, label: str, status: str, detail: str) -> None:
            checks.append({"key": key, "label": label, "status": status, "ok": status != "red", "detail": detail})

        add("api", "The API", "green", "It answers.")
        tick = db.get("worker_last_tick_at")
        interval = int(db.get("worker_interval_seconds") or 60)
        age: float | None = None
        if isinstance(tick, str):
            try:
                age = (self._now() - datetime.fromisoformat(tick.replace("Z", "+00:00"))).total_seconds()
            except ValueError:
                age = None
        if age is None:
            add("worker", "The worker", "red", "No sign of it yet: nothing reminds, sends or calls without it.")
        elif age <= interval * 3 + 30:
            add("worker", "The worker", "green", f"Last tick {int(age)} seconds ago.")
        else:
            add("worker", "The worker", "red", f"Last tick {int(age // 60)} minutes ago.")
        auth = self._auth_settings()
        if auth is None:
            add("auth_signups", "Sign-ups at the login service", "amber", "Could not ask. Check Supabase, Authentication: \"Allow new users to sign up\" must be ON at launch.")
        elif auth.get("disable_signup") is True:
            add("auth_signups", "Sign-ups at the login service", "red", "Supabase \"Allow new users to sign up\" is OFF: switch it ON (Authentication, Sign In / Providers) before you press the button, or nobody can register.")
        else:
            add("auth_signups", "Sign-ups at the login service", "green", "New users are allowed at the login service; our own switch decides.")
        add("api_signup", "Sign-up steps on the API", "green" if f.signup_open else "red", "The phone-code and free-credit steps are on." if f.signup_open else "SIGNUP_OPEN is off on the API: the phone code and the free credit do not exist yet.")
        sender = {"whatsapp": ("green", "Codes go by WhatsApp."), "sms": ("green", "Codes go by SMS."), "fake": ("amber", "Only a test sender: nobody real receives a code.")}.get(f.phone_sender, ("red", "No way to send the phone code: nobody can finish sign-up."))
        if db.get("phone_required") is False:   # 21 Dec 2026: the check was red although no code is asked; the free start then goes by the confirmed e-mail alone
            sender = ("green", "Not needed: signing up asks for no phone code. The e-mail-only free start is given.")
        add("phone_code", "The phone code sender", sender[0], sender[1])
        add("pricing", "Credits and the free start", "green" if f.pricing_v2 else "red", "On." if f.pricing_v2 else "PRICING_V2 is off: no balance, no free start.")
        if not db.get("agents_flag") or not db.get("assistant_flag"):
            add("assistant", "The assistant", "red", "The system flag is off.")
        elif db.get("assistant_open_to_all") is True:
            add("assistant", "The assistant", "green", "Open to every workspace.")
        else:
            add("assistant", "The assistant", "amber", f"Open to {db.get('assistant_allowed_workspaces')} workspaces; the button opens it to everyone.")
        runs, failed, ok_day = int(db.get("assistant_runs_last_hour") or 0), int(db.get("assistant_failed_last_hour") or 0), int(db.get("assistant_succeeded_last_day") or 0)
        if runs >= 5 and failed * 10 >= runs * 3:
            add("assistant_health", "Assistant errors, last hour", "red", f"{failed} of {runs} runs failed.")
        elif ok_day == 0:
            add("assistant_health", "Assistant errors, last hour", "amber", "No successful answer in the last 24 hours: ask it one question first.")
        else:
            add("assistant_health", "Assistant errors, last hour", "green", f"{failed} of {runs} runs failed; {ok_day} answered in 24 hours.")
        add("claude", "The AI model", "green" if f.llm_provider == "anthropic" and f.llm_key_present else "red", "Claude is set up." if f.llm_provider == "anthropic" and f.llm_key_present else "The AI provider or its key is not set.")
        add("voice", "The voice provider", "green" if f.voice_key_present else "amber", "The voice key is set." if f.voice_key_present else "No voice key: live talk and previews will not speak.")
        # RED until payments are really open (14 Dec 2026, planner): after launch the site tells visitors they add credits and pay per use, and nobody can add credits until a LIVE payment account is connected. The button stays usable.
        if f.billing_provider == "cashfree" and f.cashfree_live_ok:
            add("payments", "Payments", "green", "Cashfree LIVE: people can add credits.")
        elif f.billing_provider == "cashfree":
            add("payments", "Payments", "red", "Cashfree is connected but not live: nobody can add credits yet. Do not launch yet unless you accept that.")
        else:
            add("payments", "Payments", "red", "No live payment account: nobody can add credits yet. After launch the website says they can, so do not launch yet unless you accept that.")
        # 21 Dec 2026: new businesses still started on `early_access`, which is never charged for anything and tells them so on their Billing page
        plan = db.get("new_tenant_plan")
        change = "Change it on the Platform page, \"Plan new businesses start on\"."
        if plan == PAYING_START_PLAN:
            add("starting_plan", "The plan new businesses start on", "green", "Pay per use: their calls are charged.")
        elif plan is None:
            add("starting_plan", "The plan new businesses start on", "red", "Could not be read. Look at the Platform page before you launch.")
        elif plan == "early_access":
            add("starting_plan", "The plan new businesses start on", "red", f"Free early access: new businesses would NEVER be charged. {change}")
        else:
            add("starting_plan", "The plan new businesses start on", "red", f"{plan}: not the pay-per-use start ({PAYING_START_PLAN}). {change}")
        add("whatsapp", "WhatsApp", "info", f"Sender: {f.whatsapp_sender}; a number is {'set' if f.whatsapp_number_set else 'not set'}.")
        add("developer", "Developer API and outgoing webhooks", "info", f"API {f.developer_api}; outgoing webhooks {f.webhooks_out}.")
        add("free_start", "Free start", "info", f"₹{int(db.get('free_start_paise') or 0) // 100} per workspace (e-mail only ₹{int(db.get('email_only_paise') or 0) // 100}); daily caps {db.get('free_start_daily_cap')} and {db.get('email_only_daily_cap')}; {db.get('free_starts_today')} given today; phone {'required' if db.get('phone_required') else 'not required'}.")
        add("waitlist", "Waiting list", "info", f"{db.get('waitlist_count')} people.")
        add("migrations", "Database", "info", f"Newest migration applied: {db.get('latest_migration')}.")
        return checks


# ---------------------------------------------------------------------------------------------------- the routes
public_router = APIRouter(prefix="/v1/public", tags=["launch"])
router = APIRouter(prefix="/v1/admin/launch", tags=["launch"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]


def _service(runtime: Runtime) -> LaunchService:
    svc = getattr(runtime, "launch", None)
    if svc is None:
        raise not_found()
    return svc  # type: ignore[no-any-return]


def _admin(runtime: Runtime) -> LaunchService:
    if not getattr(runtime, "admin_actions", False):
        raise not_found()   # off = the routes do not exist
    return _service(runtime)


@public_router.get("/launch")
def public_launch(runtime: RuntimeDep) -> JSONResponse:
    """Is public sign-up open? {open: false} or {open: true, since}. Cached 15 seconds; nothing else is in it."""
    return JSONResponse(_service(runtime).public_state(), headers={"Cache-Control": "public, max-age=15"})


@router.get("")
def launch_status(principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """The state and the pre-flight (owner, support). Each check: key, label, status green | amber | red | info, ok (false only for red) and a plain detail. The button stays pressable on red: the screen warns."""
    return _guard(lambda: _admin(runtime).status(principal.token))


@router.put("/signup-settings")
def launch_signup_settings(body: SignupSettingsIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Change the sign-up settings (owner only; confirm = LAUNCH-SETTINGS; a reason; one audit row naming each setting with its old and new value). Does NOT open or close sign-up. 422 `confirm_mismatch`, `reason_required`, `validation_error`."""
    return _guard(lambda: _admin(runtime).set_signup_settings(principal.token, body))


@router.post("/open")
def launch_open(body: OpenIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Open public sign-up (owner only; confirm = LAUNCH; a reason; one audit row). Also opens the assistant to every workspace. 409 already when it is open."""
    return _guard(lambda: _admin(runtime).set_open(principal.token, True, body))


@router.post("/close")
def launch_close(body: OpenIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Close sign-ups again (owner only; confirm = CLOSE; a reason; one audit row). People who signed up keep what they have."""
    return _guard(lambda: _admin(runtime).set_open(principal.token, False, body))


__all__ = ["LaunchFacts", "LaunchService", "OpenIn", "SignupSettingsIn", "public_router", "router"]
