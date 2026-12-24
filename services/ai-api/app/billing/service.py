"""Plans and billing: what the routes and the worker call (job DI, ADR 0092). The provider is behind an interface; only the fake one exists.

Order of the two things that must agree, a subscription at the provider and its record in our database:
  * START: ask the database whether a trial may start (a cheap read), create the subscription at the provider (no charge), then record it. If the record fails the provider's subscription is cancelled at once, so
    nothing keeps running that we do not know of.
  * CANCEL: cancel at the provider FIRST (it is safe to repeat), then record the cancel. If the record fails the owner is told and tries again; no charge can happen after the provider was told.
  * EVENTS (renewals, failed payments): the provider's events are applied by the registered channel account; the database applies each event id once, so a repeated delivery changes nothing."""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from app.billing.errors import (
    NothingToCancelError,
    NotLapsedError,
    NotSupportedError,
    PackUnknownError,
    PlanLimitReachedError,
    PlanUnknownError,
    ProviderUnavailableError,
    TrialAlreadyStartedError,
    WorkspaceReadOnlyError,
    WorkspaceWaitingForWhatsAppError,
)
from app.billing.provider import BillingProvider, CreateSubscription, OneOffCharge, ProviderEvent
from app.billing.repository import BillingRepository
from app.claim_waits import put_back
from app.crm.repository import NotFoundError
from app.tenancy.repository import RepositoryError, TokenRejected

logger = logging.getLogger("app.billing")
ACCESS_TTL_SECONDS = 30.0
KINDS = ("call_minutes", "whatsapp_messages")


@dataclass(frozen=True)
class AppliedEvent:
    event_id: str
    tenant_id: str
    kind: str
    status: str | None


def _now() -> datetime:
    return datetime.now(UTC)


class BillingService:
    def __init__(self, repository: BillingRepository, provider: BillingProvider, *, clock: Callable[[], datetime] = _now) -> None:
        self._repo = repository
        self._provider = provider
        self._clock = clock
        self._access_cache: dict[uuid.UUID, tuple[float, str, str]] = {}

    @property
    def provider(self) -> BillingProvider:
        return self._provider

    # ------------------------------------------------------------------ reads
    def plans(self, token: str) -> dict[str, Any]:
        return self._repo.plans(token)

    def billing(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._repo.billing(token, tenant_id)

    def usage(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._repo.usage(token, tenant_id)

    def access(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._repo.access(token, tenant_id)

    def entitlements(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        """The plan as feature switches (owner decision 4 Nov 2026): AI Workforce or Lead Desk, and each feature on or off. No price."""
        return self._repo.entitlements(token, tenant_id)

    def forget(self, tenant_id: uuid.UUID | str) -> None:
        """Drop the remembered access state of a workspace (after its plan changed, and in tests)."""
        self._access_cache.pop(uuid.UUID(str(tenant_id)), None)

    def ensure(self, token: str, tenant_id: uuid.UUID, kind: str) -> None:
        """The gate of every request that is not a plain read (app/billing/gate.py decides the `kind`): `change` is held in a read-only workspace; `spend` (send, AI, call, campaign, outside service) is held in a
        read-only workspace AND in one that is still waiting for WhatsApp. The answer is kept for 30 seconds per workspace; a failure to ask lets the request through (a billing hiccup must never lock a
        business out: the database holds the sending anyway)."""
        now = time.monotonic()
        cached = self._access_cache.get(tenant_id)
        if cached is None or cached[0] < now:
            try:
                row = self._repo.access(token, tenant_id)
            except RepositoryError as exc:
                logger.warning("billing: the access state could not be read (%s); the request goes through", exc.__class__.__name__)
                return
            cached = (now + ACCESS_TTL_SECONDS, str(row.get("access")), "waiting" if row.get("waiting_for") else "")
            self._access_cache[tenant_id] = cached
        if cached[1] == "read_only":
            raise WorkspaceReadOnlyError(str(tenant_id))
        if kind == "spend" and cached[2]:
            raise WorkspaceWaitingForWhatsAppError(str(tenant_id))

    # ------------------------------------------------------------------ the owner's two actions
    def start_trial(self, token: str, tenant_id: uuid.UUID, plan_id: str, checkout_ref: str) -> dict[str, Any]:
        catalogue = self._repo.plans(token)
        plan = next((p for p in catalogue["plans"] if p["id"] == plan_id and p["kind"] in ("main", "calls")), None)
        if plan is None:
            raise PlanUnknownError(plan_id)
        if not self._repo.billing(token, tenant_id)["can_start_trial"]:
            raise TrialAlreadyStartedError(str(tenant_id))
        created = self._provider.create_subscription(
            CreateSubscription(
                tenant_id=str(tenant_id),
                plan_id=plan_id,
                checkout_ref=checkout_ref,
                trial_days=int(catalogue["trial"]["days"]),
                price_paise=plan["price_paise_monthly"],
                started_at=self._clock(),
            )
        )
        self.forget(tenant_id)
        try:
            return self._repo.start_trial(token, tenant_id, plan_id, created.provider, created.reference)
        except RepositoryError:
            self._provider.cancel_subscription(created.reference, at_period_end=False, now=self._clock())
            raise

    def checkout(self, token: str, tenant_id: uuid.UUID, plan_id: str) -> dict[str, Any]:
        """Step 1 of a start with a real provider: the subscription the browser's checkout will authorise (nothing is charged). The fake provider has no such step: its answer carries no key and no subscription."""
        catalogue = self._repo.plans(token)
        plan = next((p for p in catalogue["plans"] if p["id"] == plan_id and p["kind"] in ("main", "calls")), None)
        if plan is None:
            raise PlanUnknownError(plan_id)
        state = self._repo.billing(token, tenant_id)
        if not state["can_start_trial"] and not state.get("can_resume"):
            raise TrialAlreadyStartedError(str(tenant_id))
        out: dict[str, Any] = {"provider": self._provider.name, "key_id": None, "subscription_id": None, "plan_id": plan_id, "amount_paise": plan["price_paise_monthly"], "currency": "INR"}
        begin = getattr(self._provider, "begin_checkout", None)
        if begin is None:
            return out
        trial_days = int(catalogue["trial"]["days"]) if state["can_start_trial"] else 0
        try:
            session = begin(CreateSubscription(tenant_id=str(tenant_id), plan_id=plan_id, checkout_ref="", trial_days=trial_days, price_paise=plan["price_paise_monthly"], started_at=self._clock()))
        except NotSupportedError:
            raise ProviderUnavailableError(self._provider.name) from None
        return {**out, "key_id": session.key_id, "subscription_id": session.subscription_id}

    def resume(self, token: str, tenant_id: uuid.UUID, plan_id: str, checkout_ref: str) -> dict[str, Any]:
        """Pay again after the trial ended unpaid or the plan was cancelled: a paid plan starts at once, with NO new trial. Registered at the provider first (the fake one charges nothing real); its next charge
        is set one month ahead, the first month being paid now. If the record fails the provider's subscription is cancelled at once, like a start."""
        catalogue = self._repo.plans(token)
        plan = next((p for p in catalogue["plans"] if p["id"] == plan_id and p["kind"] in ("main", "calls")), None)
        if plan is None:
            raise PlanUnknownError(plan_id)
        if not self._repo.billing(token, tenant_id).get("can_resume"):
            raise NotLapsedError(str(tenant_id))
        now = self._clock()
        created = self._provider.create_subscription(
            CreateSubscription(
                tenant_id=str(tenant_id),
                plan_id=plan_id,
                checkout_ref=checkout_ref,
                trial_days=0,
                price_paise=plan["price_paise_monthly"],
                started_at=now,
            )
        )
        self._provider.set_trial_end(created.reference, now + timedelta(days=30))   # the first month is paid now: the provider's next charge is one month ahead
        self.forget(tenant_id)
        try:
            return self._repo.resume(token, tenant_id, plan_id, created.provider, created.reference)
        except RepositoryError:
            self._provider.cancel_subscription(created.reference, at_period_end=False, now=now)
            raise

    def cancel(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        sub = self._repo.subscription_ref(token, tenant_id)
        if sub is None or sub["status"] == "cancelled":
            raise NothingToCancelError(str(tenant_id))
        self._provider.cancel_subscription(str(sub["provider_ref"]), at_period_end=sub["status"] == "active", now=self._clock())
        self.forget(tenant_id)
        return self._repo.cancel(token, tenant_id)

    # ------------------------------------------------------------------ night 4, job DS part E2: top-ups, settings, invoices, the upgrade
    def topups(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._repo.topups(token, tenant_id)

    def buy_topup(self, token: str, tenant_id: uuid.UUID, purchase_id: uuid.UUID, pack_code: str, checkout_ref: str) -> dict[str, Any]:
        """The FAKE payment first, then the record. A retry with the same purchase id charges nothing again: the pack is looked up and the purchase id checked BEFORE the charge, the provider keeps the
        idempotency key, and the database answers the purchase it already has. A refusal (an unknown pack, a purchase id used for another pack, no plan) comes from the database; nothing is taken when the
        pack is unknown or the purchase is already there."""
        catalogue = self._repo.topups(token, tenant_id)
        pack = next((p for p in catalogue["packs"] if p["code"] == pack_code), None)
        if pack is None:
            raise PackUnknownError(pack_code)
        existing = next((h for h in catalogue["history"] if h["id"] == str(purchase_id)), None)
        if existing is None:
            self._provider.charge_once(OneOffCharge(tenant_id=str(tenant_id), checkout_ref=checkout_ref, amount_paise=int(pack["total_paise"]), description=f"Top-up {pack_code}", idempotency_key=f"topup:{purchase_id}"))
        return self._repo.buy_topup(token, tenant_id, purchase_id, pack_code)

    def topup_settings(self, token: str, tenant_id: uuid.UUID, settings: dict[str, Any]) -> dict[str, Any]:
        return self._repo.topup_settings(token, tenant_id, settings)

    def invoices(self, token: str, tenant_id: uuid.UUID, limit: int, after_at: datetime | None, after_id: uuid.UUID | None) -> list[dict[str, Any]]:
        return self._repo.invoices(token, tenant_id, limit, after_at, after_id)

    def invoice(self, token: str, tenant_id: uuid.UUID, invoice_id: uuid.UUID) -> dict[str, Any]:
        return self._repo.invoice(token, tenant_id, invoice_id)

    def upgrade_preview(self, token: str, tenant_id: uuid.UUID, plan_id: str) -> dict[str, Any]:
        return self._repo.upgrade_preview(token, tenant_id, plan_id)

    def upgrade(self, token: str, tenant_id: uuid.UUID, plan_id: str, checkout_ref: str) -> dict[str, Any]:
        """The preview is asked first, so a refusal (not an upgrade, no plan) comes before any payment. The pro-rata is taken at the (fake) provider, the plan and the invoice are recorded, then the monthly
        price at the provider is changed. During the trial nothing is charged and the provider is not touched."""
        preview = self._repo.upgrade_preview(token, tenant_id, plan_id)
        sub = self._repo.subscription_ref(token, tenant_id)
        amount = int(preview.get("total_paise") or 0)
        trialing = sub is None or sub["status"] != "active"   # a trial, or a plan chosen and waiting for WhatsApp: nothing is charged yet
        if amount > 0 and not trialing:
            self._provider.charge_once(OneOffCharge(tenant_id=str(tenant_id), checkout_ref=checkout_ref, amount_paise=amount, description=f"Upgrade to {plan_id}", idempotency_key=f"upgrade:{tenant_id}:{plan_id}:{sub['provider_ref'] if sub else ''}"))
        result = self._repo.upgrade(token, tenant_id, plan_id)
        if sub is not None and not trialing:
            plan = next((p for p in self._repo.plans(token)["plans"] if p["id"] == plan_id), None)
            self._provider.change_plan(str(sub["provider_ref"]), plan["price_paise_monthly"] if plan else None)
        self.forget(tenant_id)
        return result

    # ------------------------------------------------------------------ the worker's: provider events -> our records
    def apply(self, worker_token: str, event: ProviderEvent) -> AppliedEvent:
        result = self._repo.apply_event(worker_token, uuid.UUID(event.tenant_id), event.event_id, event.kind, event.amount_paise, event.occurred_at)
        return AppliedEvent(event.event_id, event.tenant_id, event.kind, result.get("status"))

    def sync_trial_clocks(self, worker_token: str, limit: int = 50) -> int:
        """Tell the provider the day each trial ends. The 14 days count from the day the workspace's WhatsApp was connected (owner decision 25 Oct 2026), so a subscription is created at the provider WITHOUT an end
        date and the date is given here, once the database knows it. Safe to run again: a date already given is not given twice (the database marks it) and the provider ignores a repeat."""
        done = 0
        for row in self._repo.trial_clocks_due(worker_token, limit):
            try:
                self._provider.set_trial_end(str(row["provider_ref"]), datetime.fromisoformat(str(row["trial_ends_at"])))
                self._repo.trial_clock_mark(worker_token, uuid.UUID(str(row["tenant_id"])))
                done += 1
            except TokenRejected:
                raise
            except Exception as exc:   # one shop never stops the next (NotSupportedError, the provider did not answer, is no RepositoryError)
                logger.warning("billing: a trial end date could not be passed on (%s)", exc.__class__.__name__)   # tried again after a wait
                if row.get("tenant_id"):
                    put_back(self._repo, worker_token, "trial_clock", uuid.UUID(str(row["tenant_id"])))
        return done

    def advance(self, worker_token: str, now: datetime | None = None) -> list[AppliedEvent]:
        """Apply every event the provider says has fallen due (the fake provider's schedule; a real provider uses a webhook instead). Safe to run again: an applied event changes nothing."""
        self.sync_trial_clocks(worker_token)
        applied: list[AppliedEvent] = []
        for event in self._provider.events_until(now or self._clock()):
            try:
                applied.append(self.apply(worker_token, event))
            except NotFoundError:
                # an event for a subscription we have no record of (a start whose record failed and was cancelled again): nothing to apply, and no reason to stop the others
                logger.warning("billing: an event for an unknown subscription was skipped (%s)", event.kind)
        return applied


class UsageGate:
    """The enforcement hook for the places that START a metered thing. A call about to begin asks `ensure_allowed(token, tenant, "call_minutes")`; the answer comes from the database meter, which already
    knows the plan, the top-ups and the platform switch. When a kind is stopped it raises PlanLimitReachedError (the API says `plan_limit_reached`). Quotes, orders, follow-ups and customers never ask.
    Business-initiated WhatsApp messages need no call here: the outbox's claim holds them in the database (migration 20261127090200). The call provider's seconds are recorded with `record_call_seconds`."""

    def __init__(self, repository: BillingRepository) -> None:
        self._repo = repository

    def ensure_allowed(self, token: str, tenant_id: uuid.UUID, kind: str) -> dict[str, Any]:
        if kind not in KINDS:
            raise ValueError("kind must be call_minutes or whatsapp_messages")
        answer = self._repo.check_usage(token, tenant_id, kind)
        if not answer["allowed"]:
            raise PlanLimitReachedError(kind)
        return answer

    def record_call_seconds(self, channel_token: str, tenant_id: uuid.UUID, call_id: uuid.UUID, seconds: int) -> dict[str, Any]:
        return self._repo.record_usage(channel_token, tenant_id, "call_minutes", call_id, seconds)
