"""Builds the DPDP collaborators from settings (job DQ part 4): the API's runtime and the worker's jobs. A bad captcha configuration stops the process at start, like the other providers."""

from __future__ import annotations

from app.billing.mail import EmailSender, FakeEmailSender
from app.config import Settings
from app.dpdp.ad_lead import build_sender
from app.dpdp.captcha import build_captcha
from app.dpdp.mail import DpdpJobs, IntakeMail, LapseErasure
from app.dpdp.repository import PostgrestDpdpRepository
from app.dpdp.runtime import DpdpRuntime
from app.lead_sources.meta_graph import GRAPH_VERSION


def build_dpdp(settings: Settings, rest_url: str, anon_key: str) -> DpdpRuntime:
    secret = settings.captcha_secret.get_secret_value() if settings.captcha_secret else None
    verifier = build_captcha(settings.captcha_provider, secret, settings.captcha_allowed_hosts)
    return DpdpRuntime(
        PostgrestDpdpRepository(rest_url, anon_key),
        privacy_email=settings.privacy_email,
        hello_email=settings.hello_email,
        # the forms check their own token: a post straight to the API is checked like one from our web (1 Dec 2026; before, with turnstile, the form routes checked nothing)
        captcha=verifier,
        checker=verifier,
        ad_lead=build_sender(
            on=settings.meta_capi_lead,
            dataset_id=settings.meta_capi_dataset_id,
            access_token=settings.meta_capi_access_token.get_secret_value() if settings.meta_capi_access_token else None,
            graph_version=GRAPH_VERSION,
            test_event_code=settings.meta_capi_test_event_code,
            site_hosts=settings.meta_capi_site_hosts,
        ),
    )


def build_dpdp_jobs(settings: Settings, rest_url: str, anon_key: str, sender: EmailSender) -> DpdpJobs:
    repository = PostgrestDpdpRepository(rest_url, anon_key)
    # the fake sender says yes and sends nothing: with it a shop would count as warned and be erased without a warning, so nobody is warned or erased
    lapse = None if isinstance(sender, FakeEmailSender) else LapseErasure(repository, sender)
    return DpdpJobs(IntakeMail(repository, sender, settings.privacy_email, settings.staff_inbox_email or settings.hello_email), lapse, repository)
