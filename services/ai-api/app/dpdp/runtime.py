"""What the DPDP routes hold (job DQ part 4): the repository, the captcha, the two inbox addresses (from the environment, never in code) and the per-address limits of the two public doors."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from app.dpdp.ad_lead import AdLeadSender
from app.dpdp.captcha import CaptchaVerifier, NoCaptcha
from app.dpdp.repository import DpdpRepository
from app.errors import ApiError
from app.integrations.ratelimit import SlidingWindow

SECURITY_LOG_DAYS = 395  # audit and security rows are purged after this many days (a year plus a month's grace): the purge job in migration 20261202090200 and the privacy notice use THIS number; a test reads the migration and fails if they differ
ANSWER_WITHIN_DAYS = 30  # the database sets the same 30 days (migration 20261202090200); a test keeps the two equal
PER_ADDRESS_PER_HOUR = 5
# after a person was checked on the form itself: our web server posts every visitor's form from ITS address, so this allowance is shared by them; each one has passed the check box, and the per-contact limit and the database's daily caps stand
CHECKED_PER_ADDRESS_PER_HOUR = 120
PER_CONTACT_PER_HOUR = 3
CHECKS_PER_MINUTE = 60  # per person (the web sends the person's address), so one busy web server is not one person


@dataclass
class DpdpRuntime:
    repository: DpdpRepository
    privacy_email: str | None = None
    hello_email: str | None = None
    captcha: CaptchaVerifier = field(default_factory=NoCaptcha)
    # the check behind `POST /v1/public/turnstile/verify` (the web's sign-in after failures). A Turnstile token is single use, so one token goes to ONE place: a form's token goes to the form's own route (`captcha` above),
    # which is the only check a direct post cannot skip.
    checker: CaptchaVerifier = field(default_factory=NoCaptcha)
    ad_lead: AdLeadSender | None = None   # META_CAPI_LEAD (off): the early-access form's "Lead" event, only for a visitor who agreed
    by_check: SlidingWindow = field(default_factory=lambda: SlidingWindow(CHECKS_PER_MINUTE, 60.0))
    by_address: SlidingWindow = field(default_factory=lambda: SlidingWindow(PER_ADDRESS_PER_HOUR, 3600.0))
    by_contact: SlidingWindow = field(default_factory=lambda: SlidingWindow(PER_CONTACT_PER_HOUR, 3600.0))
    by_checked_address: SlidingWindow = field(default_factory=lambda: SlidingWindow(CHECKED_PER_ADDRESS_PER_HOUR, 3600.0))

    def new_id(self) -> str:
        return str(uuid.uuid4())

    @property
    def forms_check_a_person(self) -> bool:
        """Do the forms' own routes check that a person sends them (a captcha is on)?"""
        return self.captcha.name != "none"

    @staticmethod
    def _count(window: SlidingWindow, key: str) -> None:
        if not window.allow(key):
            raise ApiError(429, "rate_limited", "Too many requests. Please try again a little later.", retry_after=int(window.retry_after(key)))

    def guard(self, address: str, contact: str, token: str | None, person: str | None = None, open_without_proof: bool = False) -> None:
        """The API's part of the limits (the database holds its own caps behind the public key).
        A signed-in `person` (their verified token) is the proof and has their own hourly allowance. Otherwise, with a captcha on, the token is checked FIRST and only a request that passed it counts against an
        hour's allowance: a post with no token or a bad one spends nobody's (attempts have the per-minute rule of the middleware). With no captcha the address's small allowance is the only brake.
        `open_without_proof` (the privacy grievance, a legal channel): a post with neither sign-in nor token is still taken, from ONE small allowance for the whole platform, so it adds no room for abuse and
        what is posted there never uses up a signed-in or checked person's allowance."""
        if person is not None:
            self._count(self.by_address, "user:" + person)
        elif self.forms_check_a_person and open_without_proof and not token:
            self._count(self.by_address, "unproven")
        elif self.forms_check_a_person:
            if not self.captcha.ok(token, None):   # no address is sent along: ours is not the visitor's when the web posts the form
                raise ApiError(400, "captcha_failed", "We could not check that you are a person. Please try again.")
            self._count(self.by_checked_address, "addr:" + address)
        else:
            self._count(self.by_address, "addr:" + address)
        if contact:
            self._count(self.by_contact, "contact:" + contact.strip().lower())
