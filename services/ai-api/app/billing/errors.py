"""The refusals of plans and billing (SQLSTATE SM821 to SM824 of the database, and two of our own). Each carries NO text from the data layer: the API maps it to a fixed sentence (app/main.py)."""

from __future__ import annotations

from app.tenancy.repository import RepositoryError


class PlanUnknownError(RepositoryError):
    """SM821: no such plan in the catalogue, or a plan one cannot subscribe to (the trial plan)."""


class TrialAlreadyStartedError(RepositoryError):
    """SM822: this workspace already started its trial (a trial is started once)."""


class PlanHasNoPriceError(RepositoryError):
    """The plan has no monthly price yet (the owner of the product has not set one), so the payment provider cannot start a subscription for it. Nothing was created."""


class ProviderUnavailableError(RepositoryError):
    """The payment provider did not answer (network, a refusal): nothing was created; try again."""


class PaymentCheckUnavailableError(RepositoryError):
    """The payment provider could not be asked (it did not answer, answered with an error, refused the read, or sent something that is not an order): the payment is neither confirmed nor refused. Nothing was settled or recorded; try again."""


class NothingToCancelError(RepositoryError):
    """SM823: there is no subscription to cancel, or it is cancelled already."""


class PaymentMethodDeclinedError(RepositoryError):
    """The provider refused the payment method when the trial was to start. Nothing was created."""


class PlanLimitReachedError(RepositoryError):
    """The kind (call minutes or business-initiated WhatsApp messages) is stopped for this workspace until a top-up or the next period. `kind` is one of the two closed words."""

    def __init__(self, kind: str) -> None:
        super().__init__(kind)
        self.kind = kind


class WorkspaceReadOnlyError(RepositoryError):
    """The workspace is read-only (its trial or paid period ended unpaid): viewing and exporting stay, every change stops."""


class WorkspaceWaitingForWhatsAppError(RepositoryError):
    """The workspace chose a plan but has not connected WhatsApp: it can be set up, but sending, AI and calls stay off until it is connected."""


class NotLapsedError(RepositoryError):
    """SM824: the plan has not lapsed, so there is nothing to resume (a trial is running, a plan is active, or the workspace waits for WhatsApp)."""


class PurchaseIdUsedError(RepositoryError):
    """SM831: that purchase id was used for another pack."""


class PackUnknownError(RepositoryError):
    """SM832: no such top-up pack (or it is for the other kind)."""


class NoSubscriptionError(RepositoryError):
    """SM833: the workspace has no plan (trial, pending or active) to attach this to."""


class CapRequiredError(RepositoryError):
    """SM834: automatic top-up and overage need a monthly cap above zero."""


class NotAnUpgradeError(RepositoryError):
    """SM835: the plan asked for is not above the one in force."""


class NotSupportedError(Exception):
    """A provider does not do this (the fake provider receives no webhooks)."""


class RefundPendingError(NotSupportedError):
    """The provider took the refund but it is not final yet (Cashfree: PENDING or ONHOLD): the money may still go out, so the unused balance stays out and no credit note is made until it is SUCCESS."""

    def __init__(self, provider_ref: str) -> None:
        super().__init__("refund pending")
        self.provider_ref = provider_ref
