import re
from datetime import date
from functools import lru_cache
from typing import Any, Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Supabase Auth signs access tokens with ES256 (JWKS) by default; legacy projects use HS256.
SUPPORTED_JWT_ALGORITHMS = frozenset({"ES256", "RS256", "HS256"})
ASYMMETRIC_JWT_ALGORITHMS = frozenset({"ES256", "RS256"})
MIN_HS256_SECRET_LENGTH = 32

# The Supabase CLI local stack. Used as a default ONLY when API_ENV is exactly "development".
LOCAL_SUPABASE_URL = "http://127.0.0.1:54321"


_ORIGIN = re.compile(r"https?://[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?(:[0-9]{1,5})?")


class ConfigurationError(RuntimeError):
    """Required configuration is missing or unsafe. Raised at startup outside development."""


class Settings(BaseSettings):
    """Server-side settings. Secrets live here only, never in browser code.

    There is deliberately no service-role key: the API acts only with the caller's own JWT so
    row-level security always applies.
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    api_env: str = "development"
    # Browser origins allowed to call the API, comma separated. NONE by default: the web app calls
    # the API from its SERVER, so the browser needs no CORS access at all. Explicit origins only
    # (scheme://host[:port], no path, no "*"); https outside development.
    api_cors_origins: str = ""
    # Job CB (ADR 0082): hardening and operations.
    rate_limit_enabled: bool = True
    # Calls first, pages second (docs-private/plans/call-capacity-and-instances.md, Phase 1;
    # owner 12 Nov 2026). All 0 = off (the default); the deployment sets them.
    # PAGE_MAX_INFLIGHT: how many page requests run at once (the next gets 503 busy
    # at once; calls are never limited), with a breaker on slow reads.
    page_max_inflight: int = 0
    # PAGE_QUEUE_WAIT_S: how long a page request over the limit waits for a slot
    # before it is refused (0 = refused at once); PAGE_QUEUE_MAX: how many may wait.
    page_queue_wait_s: float = 0.0
    page_queue_max: int = 60
    # PAGE_READ_CACHE_S: seconds the polled and layout reads are kept per caller.
    # MEMBERSHIP_CACHE_S / POLICY_CACHE_S: seconds the membership lookup and the
    # accepted-terms check are kept (reads only).
    page_read_cache_s: float = 0.0
    membership_cache_s: float = 0.0
    policy_cache_s: float = 0.0
    # how many proxies in front of the API may write X-Forwarded-For (0: the header is ignored)
    trusted_proxy_hops: int = 0
    # SERVER_TIMING_HEADERS: a Server-Timing header on every answer (where the time went); off
    server_timing_headers: bool = False
    # COMPRESS_RESPONSES: gzip for answers over 1 KB (never event streams)
    compress_responses: bool = True
    # /metrics answers 404 unless this is set, and then only to `Authorization: Bearer <it>`
    metrics_token: SecretStr | None = None
    # job DT (security): when set, the API answers only requests that carry this secret in
    # X-Stack19-Origin (the Cloudflare Worker adds it), except /health and /ready; unset = no
    # lock (docs/runbooks/origin-lock.md)
    origin_lock_secret: SecretStr | None = None
    # Job DP part 6: error reporting. Unset (the default) = nothing is imported or sent.
    # The DSN is a project address with a public key, set per environment; never logged.
    sentry_dsn: SecretStr | None = None
    sentry_environment: str | None = None
    sentry_release: str | None = None
    log_format: str = "text"  # text | json
    # /docs, /redoc and /openapi.json: on in development, off elsewhere unless this is true
    expose_api_docs: bool = False

    # Supabase (T002). The publishable key (formerly "anon") is public by design: it identifies
    # the project to PostgREST and grants nothing without a user JWT. Use SUPABASE_PUBLISHABLE_KEY;
    # the legacy SUPABASE_ANON_KEY is still accepted (the new name wins when both are set).
    supabase_url: str | None = None
    supabase_publishable_key: str | None = None
    supabase_anon_key: str | None = None
    supabase_jwt_issuer: str | None = None
    supabase_jwt_audience: str | None = None
    supabase_jwks_url: str | None = None
    supabase_jwt_algorithms: str | None = None
    # Legacy HS256 shared secret. Only used if HS256 is explicitly listed in the algorithms.
    supabase_jwt_secret: SecretStr | None = None

    # Agents (T006). OFF unless switched on here; the platform and tenant switches live in the
    # database.
    agents_enabled: bool = False
    # "fake" is a scripted model for development only; it is refused outside development.
    llm_provider: str = "fake"
    # The real adapter (provider "anthropic"). No default model: the owner chooses it. The key
    # comes ONLY from the environment. Prices are per million tokens, in millionths of the
    # billing currency, set by the owner from the provider's price list; the spend cap must be
    # set at the provider and confirmed here before the first real call.
    llm_model: str | None = None
    anthropic_api_key: SecretStr | None = None
    # Other providers behind the same port (job AK / K3). Each is enabled ONLY by its own
    # key and by LLM_PROVIDER naming it; the model, the two prices and the spend-cap
    # confirmation are the same settings as for Anthropic. Keys: environment only.
    openai_api_key: SecretStr | None = None
    # LLM_PROVIDER=openai_compat: an OpenAI-compatible server on THIS machine (Ollama:
    # http://localhost:11434/v1). Refused unless the address is localhost / 127.0.0.1; no key, no
    # spend-cap confirmation, and the prices may be 0 (unset = 0). For free testing only.
    llm_base_url: str | None = None
    # Job AN: with LLM_PROVIDER=openai_compat the address may ALSO be one of three hosted
    # free-tier services (api.groq.com, api.cerebras.ai, openrouter.ai; an exact allow-list in
    # app.agents.llm.openai_compat), in development only, and then LLM_API_KEY is required.
    # Environment only; never logged; never sent to any other address.
    llm_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    sarvam_api_key: SecretStr | None = None
    # job voice-picker: Cartesia Sonic key (environment only; never logged)
    cartesia_api_key: SecretStr | None = None
    anthropic_base_url: str = "https://api.anthropic.com"
    llm_input_micros_per_mtok: int | None = None
    llm_output_micros_per_mtok: int | None = None
    # Night 3 (ADR 0102): the model per AI job. claude (default) = the main model as LLM_PROVIDER
    # configures it; sarvam = Sarvam's chat model, only for the jobs that allow it
    # (app.agents.llm.jobs). A wrong value, or sarvam on a job that refuses it, stops the process.
    ai_job_ask: str = "claude"
    ai_job_research: str = "claude"
    ai_job_outcome_classify: str = "claude"
    ai_job_followup_plan: str = "claude"
    ai_job_call_turn: str = "claude"
    ai_job_whatsapp_reply: str = "claude"
    sarvam_chat_model: str = "sarvam-105b"
    # Rs 15 in, Rs 60 out per million tokens (sarvam.ai/api-pricing)
    sarvam_chat_input_micros_per_mtok: int = 15_000_000
    sarvam_chat_output_micros_per_mtok: int = 60_000_000
    llm_spend_cap_confirmed: bool = False
    # The "light" model (job AK K2b, ADR 0064): a workspace that has used 100 % of its daily or
    # monthly AI allowance is served by this cheaper model until the window resets (the same
    # provider and key, prices set the same way). Unset = no light model: the main model keeps
    # serving (the hard cap at 300 % still applies). Its prices need a row in agent_model_prices
    # too (operator, runbook).
    llm_light_model: str | None = None
    llm_light_input_micros_per_mtok: int | None = None
    llm_light_output_micros_per_mtok: int | None = None
    # Job AT (ADR 0066): the channel adapter of the outbox. Only "fake" exists (a local stand-in
    # that sends nothing to anyone); anything else stops the process at start.
    outbox_adapter: str = "fake"
    # Job DI (ADR 0092): the billing provider. Only "fake" exists (no network);
    # anything else stops the process at start.
    billing_provider: str = "fake"
    # Billing v2: the owner's final pricing of 13 Nov 2026
    # (docs-private/plans/billing-v2-final-pricing.md). On in staging, off in production.
    pricing_v2: bool = False
    # Only pay per use is offered (owner, 11 Dec 2026): the other plans are left out of
    # GET /v1/pricing and nobody new can take one. Existing plan rows keep working. Off by default.
    pay_per_use_only: bool = False
    # opening sign-up (24 Nov 2026; docs/contracts/signup.md): the routes exist only when
    # SIGNUP_OPEN is on (off in production until the planner and the owner's gate). The
    # database's own switch (signup.settings.open) decides whether a credit is granted.
    # SIGNUP_PHONE_SENDER: "none" (no code can be sent), "fake" (staging, tests) or "whatsapp".
    signup_open: bool = False
    # the "Talk to us" form of the public pages (POST /v1/public/contact): off by default
    contact_form: bool = False
    # calls are charged to the wallet at their end and the wallet decides whether a call may
    # start (migration 991700). OFF at deploy; on only after a staging proof (test-mode wallet).
    billing_charge_calls: bool = False
    # BILLING_NEEDS_SELLER_DETAILS: a payment order is refused (409 seller_details_missing)
    # while the invoice seller's legal name, address, SAC or GSTIN (unless bills of supply)
    # is empty (invoices are frozen at issue). OFF by default; on with the payments go-live
    # (credits-topup.md, 997950).
    billing_needs_seller_details: bool = False
    # more than one API instance (24 Nov 2026): the live-call count and whisper / hang-up
    # go through the database; leave off while the API has one instance (max-instances 1)
    call_coordination: bool = False
    signup_phone_sender: str = "none"   # none | fake | whatsapp | sms
    # SMS (app/sms): off | fake. No real gateway yet (India's DLT sender id and
    # templates come first).
    sms_provider: str = "off"
    # the WhatsApp sender (SIGNUP_PHONE_SENDER=whatsapp): Stack19's OWN number id, an approved
    # Authentication template and a token (secret) that may send from it
    signup_whatsapp_phone_number_id: str | None = None
    signup_whatsapp_template: str = "stack19_signup_code"
    signup_whatsapp_token: SecretStr | None = None
    # staging proof only: the start answer carries the code; refused in production
    signup_fake_code_echo: bool = False
    admin_console: bool = False   # the staff console API (/v1/admin); staging only
    # ADMIN_ACTIONS: the console's buttons (billing exempt, limits, archive, real-data door,
    # two-step reset, early-access delete, staff); needs ADMIN_CONSOLE; off = 404
    admin_actions: bool = False
    # ADMIN_ANALYSIS: the console's analysis pages (sign-ups, funnel, usage per day, health,
    # support numbers); needs ADMIN_CONSOLE; off = 404
    admin_analysis: bool = False
    # STAFF_NOTICES (worker): e-mail the staff owner(s) a count-only notice when a support
    # request arrives or is close to its answer-by time (app/ops/staff_notices.py)
    staff_notices: bool = False
    # WELCOME_MAIL (worker): the founder welcome mail, once per person after the account
    # setup is finished (English only; app/ops/welcome_mail.py). Off by default; the owner
    # turns it on at launch.
    welcome_mail: bool = False
    admin_environment: str = "production"   # "staging" or "production" (Overview tag)
    # C12: Razorpay Subscriptions in TEST mode only (rzp_test_ keys). The secrets come only from the
    # environment / Secret Manager.
    billing_razorpay_key_id: str | None = None
    billing_razorpay_key_secret: SecretStr | None = None
    billing_razorpay_webhook_secret: SecretStr | None = None
    # Cashfree (27 Nov 2026): BILLING_PROVIDER=cashfree; secrets from Secret Manager only
    cashfree_app_id: str | None = None
    cashfree_secret_key: SecretStr | None = None
    cashfree_webhook_secret: SecretStr | None = None   # only when it differs
    cashfree_return_url: str | None = None   # where the browser returns after paying
    cashfree_notify_url: str | None = None   # the webhook address (if not in the dashboard)
    cashfree_live_ok: bool = False   # a PRODUCTION key moves real money: off
    # STAGING only: lets a production-mode API use a TEST payment provider (never in production)
    billing_test_provider_ok: bool = False
    # the billing webhook's own account (13 Nov 2026): only it settles orders; its
    # password is generated into Secret Manager
    billing_webhook_email: str | None = None
    billing_webhook_password: SecretStr | None = None
    # The app's e-mails (reminders; ADR 0092 addendum, job RESEND): "fake" sends nothing,
    # "resend" uses Resend's HTTP API with RESEND_API_KEY (from Secret Manager). Anything else
    # stops the process at start.
    billing_email_sender: str = "fake"
    # RECEIPT_EMAIL: the worker e-mails a receipt after each payment (off until go-live)
    receipt_email: bool = False
    # SUPPORT_ASK_EMAIL: the worker e-mails the Owner once when support asks to look at the account
    # (only a workspace that turned Require my OK on; off until the Owner switches it on)
    support_ask_email: bool = False
    resend_api_key: SecretStr | None = None
    # The address app e-mails are sent from, and where a reply goes (addresses live in the
    # environment, never in code). Needed when the sender is "resend".
    mail_from: str | None = None
    mail_reply_to: str | None = None
    # Job DQ (DPDP): where a privacy grievance and a waitlist entry are e-mailed (addresses live in
    # the environment, never in code), and the captcha of the two public doors (none | turnstile)
    privacy_email: str | None = None
    hello_email: str | None = None
    # STAFF_INBOX_EMAIL (worker): where the worker e-mails "a website message / a sign-up arrived"
    # (a reference and kind only). Unset: HELLO_EMAIL. The public address on the site stays
    # HELLO_EMAIL.
    staff_inbox_email: str | None = None
    captcha_provider: str = "none"
    captcha_secret: SecretStr | None = None
    # CAPTCHA_ALLOWED_HOSTS: the hostnames Cloudflare may report for a good token (the site
    # the widget was shown on); a token from any other site is refused. Empty = no check.
    captcha_allowed_hosts: str = ""
    # The "Lead" event for Meta ads (docs/contracts/ad-measurement.md): off unless the switch, the
    # dataset (pixel) id and the access token are all set. The test code sends the events to Events
    # Manager's test view.
    meta_capi_lead: bool = False
    meta_capi_dataset_id: str | None = None
    meta_capi_access_token: SecretStr | None = None
    meta_capi_test_event_code: str | None = None
    meta_capi_site_hosts: str = "stack19.com,www.stack19.com"   # the public site's names
    # Job AW (ADR 0068): the scheduler worker (`make dev-worker-local`). It signs in as ITS OWN
    # account, which the operator registered in the database (no workspace, no key of any kind).
    # The address and the password come from the environment only, are never logged, and are
    # not used by the API. The interval is in seconds.
    scheduler_email: str | None = None
    scheduler_password: SecretStr | None = None
    scheduler_interval_seconds: int = 60
    # Job BZ (ADR 0080): connectors. Every one is OFF unless named, and bound to ONE workspace
    # (INTEGRATIONS_TENANT_ID): the credentials below belong to the installation, not to a business,
    # so no other workspace may use them. Keys come from the environment only (never logged, never
    # returned, never in the database). The webhooks sign in as the registered worker account above.
    integrations_tenant_id: str | None = None
    # Job CK: packs and sign-up providers. PACKS_DIR is where packages/packs lives (unset: the
    # checkout's, then /srv/packages/packs in the image). A sign-up provider is OFFERED only when
    # its public client id is set here (the id and the SECRET are set in Supabase Auth; the API
    # never holds the secret). Environment only; unset = off.
    packs_dir: str | None = None
    auth_google_client_id: str | None = None
    auth_facebook_app_id: str | None = None
    indiamart_provider: str = "off"  # off | fake | real
    indiamart_crm_key: SecretStr | None = None
    payments_provider: str = "off"  # off | fake | razorpay | cashfree
    razorpay_key_id: str | None = None
    razorpay_key_secret: SecretStr | None = None
    razorpay_webhook_secret: SecretStr | None = None
    cashfree_client_id: str | None = None
    cashfree_client_secret: SecretStr | None = None
    cashfree_env: str = "sandbox"  # sandbox | production
    # The live-mode guard (credits top-up, 24 Nov 2026): a Razorpay LIVE key (rzp_live_...) in
    # either key setting stops the process at start unless this is true. Off everywhere (production
    # too) until the owner says live payments may start; the keys are the owner's.
    razorpay_live_ok: bool = False
    public_base_url: str | None = None  # https address of this API as providers reach it
    # Job DR / A2: lead sources. Off or unset by default (an unset door answers "not available").
    # The website form, the webhook and a public Google Sheet need no key.
    lead_inbound_domain: str | None = None  # domain of leads+TOKEN@domain; unset: no address
    lead_inbound_secret: SecretStr | None = None  # header of the one global inbound address
    # Lead e-mails received by Resend (leads.stack19.com): the key that FETCHES a received mail
    # (secret sme-resend-leads-api-key; NOT RESEND_API_KEY, the key app e-mails are SENT with)
    # and the webhook's signing secret
    lead_resend_api_key: SecretStr | None = None
    lead_resend_webhook_secret: SecretStr | None = None
    lead_dnd_provider: str = "off"  # off | fake (no real Do-Not-Disturb lookup is chosen yet)
    meta_lead_provider: str = "off"  # off | fake | graph (graph only after Meta's app verification)
    meta_app_secret: SecretStr | None = None
    meta_page_token: SecretStr | None = None
    # "Connect with Facebook" (docs/contracts/meta-lead-ads.md): off (default; the routes answer
    # 404, the worker does nothing and the Facebook card says "coming soon") | on.
    meta_leads_connect: Literal["off", "on"] = "off"
    # "Connect Instagram" (docs/contracts/instagram-dm.md): off | on. On needs META_LEADS_CONNECT=on
    # (the same Meta app, secret store, webhook and workspace list) and, in the API, its own
    # sign-in configuration (META_INSTAGRAM_CONFIG_ID: the Instagram permissions).
    instagram_connect: Literal["off", "on"] = "off"
    meta_instagram_config_id: str | None = None
    # who may connect Facebook / Instagram (lead_sources/meta_gate.py): unset = NONE; ids; "all"
    meta_connect_tenants: str | None = None
    # the SEPARATE Meta app of Connect with Facebook; never the WhatsApp app's settings. The API
    # needs all four; the worker needs the app id and secret. Values only from the secret store.
    meta_leads_app_id: str | None = None
    meta_leads_app_secret: SecretStr | None = None
    meta_leads_config_id: str | None = None
    meta_leads_verify_token: SecretStr | None = None
    google_sheets_service_account_email: str | None = None  # shown to share a private sheet with
    google_sheets_service_account_key: SecretStr | None = None   # key file (JSON), a secret
    calls_provider: str = "off"  # off | fake | exotel
    exotel_sid: str | None = None
    exotel_api_key: str | None = None
    exotel_api_token: SecretStr | None = None
    exotel_subdomain: str = "api.in.exotel.com"
    # The whole REST base: https://api.exotel.com (Singapore) or https://api.in.exotel.com
    # (Mumbai). Set, it wins over EXOTEL_SUBDOMAIN. Staging: https://api.exotel.com, the
    # cluster the owner's account authenticates on (4 Nov 2026; ADR 0080 addendum).
    exotel_api_base: str | None = None
    exotel_caller_id: str | None = None  # the ExoPhone shown to the customer
    exotel_agent_number: str | None = None  # the shop's own phone, rung first
    exotel_webhook_token: SecretStr | None = None  # the secret in the webhook addresses
    missed_call_reply_language: str = "en"
    # Job BD (ADR 0071): voice. OFF unless a provider is named: VOICE_STT_PROVIDER and
    # VOICE_TTS_PROVIDER = off | fake | sarvam | bhashini | google | ai4bharat. Each provider
    # needs its own key(s) from the environment only (never logged, never returned, never in
    # code). Sarvam's key is SARVAM_API_KEY (above).
    voice_stt_provider: str = "off"
    voice_tts_provider: str = "off"
    sarvam_stt_model: str = "saaras:v4"
    # the one-shot voice path only: spoken answers, voice notes, samples (calls use the
    # catalogue's voices). v4 Flash since 1 Dec 2026: Rs 2 against Rs 3 per 1,000 characters
    sarvam_tts_model: str = "bulbul:v4-flash"
    sarvam_tts_speaker: str | None = None
    # Night 3 (ADR 0101): ONE switch for the whole speech stack. "" = as before (each
    # VOICE_*_PROVIDER decides; off unless named), "fake" = the fake provider everywhere
    # (development and tests only), "sarvam" = Sarvam for speech-to-text, text-to-speech and
    # WhatsApp voice notes (needs SARVAM_API_KEY). A VOICE_STT_PROVIDER / VOICE_TTS_PROVIDER /
    # VOICE_NOTE_TTS_PROVIDER named explicitly still wins over it.
    speech_provider: str = ""
    # Night 4 (ADR 0108): who makes the calls of speed to lead. "" = nobody (calls wait; new leads
    # and hand-off reminders still run), "fake" = a table-driven fake that dials nobody (staging
    # and development, chosen explicitly). No real telephony exists yet.
    outreach_dialer: str = ""
    # 1 Dec 2026: the test dialer writes made-up call results, so where API_ENV=production
    # (staging says so too) it also needs this second word, "allowed". Only staging sets it.
    outreach_test_dialer: str = ""
    # 16 Dec 2026 (owner: outbound calls at launch): OUTREACH_DIALER=voicelink makes the worker ask
    # the API to place each speed-to-lead call (the API runs the same gate as every call). The
    # worker needs the API's own https address (OUTREACH_API_URL) and STARTS at most
    # OUTREACH_CALLS_PER_RUN calls per pass (the worker never waits for a call: the database writes
    # each result from the call's row). The API answers only with OUTREACH_DIAL_ROUTE=true, and the
    # opening of a call lives in the API process's memory, so it needs exactly ONE API instance
    # (production and staging run max_instances=1; do not raise it with this route on).
    outreach_api_url: str = ""
    outreach_calls_per_run: int = 5
    outreach_dial_route: bool = False
    # Job 3 step 3 (10 Nov 2026): who places the calls of an APPROVED Lead Desk task.
    # "" or "fake" = a fake that dials nobody; "plivo" = real calls through Plivo to sandbox
    # numbers only (needs TELEPHONY_OUTBOUND and the Plivo Auth ID and Token, else the fake
    # stays). The gate decides every dial; the task's own cap stops the spending.
    tasks_dialer: str = ""
    # Job DJ (ADR 0093): the speech of WhatsApp VOICE NOTES (the worker). auto = Sarvam when
    # SARVAM_API_KEY is set, else VOICE_TTS_PROVIDER when it names one, else the fake provider in
    # development and none elsewhere (the text then goes alone); off | fake (development only) |
    # sarvam (needs the key AND ffmpeg). VOICE_NOTE_FFMPEG: the program that codes OGG/Opus.
    voice_note_tts_provider: str = "auto"
    voice_note_ffmpeg: str = "ffmpeg"
    bhashini_api_key: SecretStr | None = None
    bhashini_asr_service_id: str | None = None
    bhashini_tts_service_id: str | None = None
    google_api_key: SecretStr | None = None
    ai4bharat_stt_url: str | None = None
    ai4bharat_tts_url: str | None = None
    ai4bharat_token: SecretStr | None = None
    agents_max_workers: int = 2
    agents_max_queue: int = 8
    # The Research Agent (T007) reads web pages. Until a real fetcher and a real model are approved
    # (M4), it runs ONLY in development, with the scripted model, on the synthetic fixture sites in
    # this directory (a path; no network). Unset = the research agent cannot start.
    research_fixture_dir: str | None = None
    # Suppression keys (T010, ADR 0020). The key of the HMAC that recognises an erased or opted-out
    # contact when it arrives again. A secret: ONLY from the environment, no default,
    # never logged or returned. Outside development the process refuses to start without it. A
    # rotation sets the new key and keeps the old one as PREVIOUS (matching only).
    suppression_hmac_key: SecretStr | None = None
    suppression_hmac_key_version: int = 1
    suppression_hmac_key_previous: SecretStr | None = None
    suppression_hmac_key_previous_version: int | None = None
    # Job BI (ADR 0073): the versions of the terms and the privacy notice that a person accepts.
    # A new version is a new value here (and the new text on the web); the API refuses to record
    # an acceptance of any other.
    terms_version: str = "2026-10-01"
    privacy_version: str = "2026-12-02"   # docs/releases/privacy-version-2026-12-02.md
    # Job BN (ADR 0075): the date a new version binds (empty = at once), and whether a person who
    # has not accepted the binding version is stopped at the workspace routes (403
    # policy_acceptance_required). Off by default: switch it on when the first real version change
    # is published.
    terms_effective_from: date | None = None
    privacy_effective_from: date | None = None
    policy_enforce: bool = False

    @model_validator(mode="after")
    def _a_production_cashfree_key_needs_an_explicit_yes(self) -> "Settings":
        """A Cashfree PRODUCTION key is refused at start unless CASHFREE_LIVE_OK is true."""
        secret = self.cashfree_secret_key
        key = secret.get_secret_value() if secret is not None else ""
        if key.startswith("cfsk_ma_prod_") and not self.cashfree_live_ok:
            raise ValueError(
                "CASHFREE_SECRET_KEY is a Cashfree PRODUCTION key: set CASHFREE_LIVE_OK=true "
                "to allow live payments, or use a cfsk_ma_test_ key"
            )
        return self

    @model_validator(mode="after")
    def _a_live_razorpay_key_needs_an_explicit_yes(self) -> "Settings":
        """A live key moves real money: refused at start unless RAZORPAY_LIVE_OK is true."""
        for name in ("billing_razorpay_key_id", "razorpay_key_id"):
            key = getattr(self, name)
            live = isinstance(key, str) and key.strip().startswith("rzp_live_")
            if live and not self.razorpay_live_ok:
                raise ValueError(
                    f"{name.upper()} is a Razorpay LIVE key: set RAZORPAY_LIVE_OK=true to allow "
                    "live payments, or use a rzp_test_ key"
                )
        return self

    @field_validator("voicelink_renewals", mode="before")
    @classmethod
    def _renewals_mode_is_closed(cls, value: Any) -> Any:
        """off | alert | renew: anything else stops the start (a typo must not turn a payment on)."""  # noqa: E501
        text = str(value or "off").strip().lower()
        if text not in ("off", "alert", "renew"):
            raise ValueError("VOICELINK_RENEWALS must be off, alert or renew")
        return text

    @field_validator("voicelink_ws_token", mode="before")
    @classmethod
    def _ws_token_has_no_edge_whitespace(cls, value: Any) -> Any:
        """The token is compared byte for byte with the one in VoiceLink's bot address: a stray
        newline in the stored secret (28 Nov 2026) made every call bad_token."""
        return value.strip() if isinstance(value, str) else value

    @field_validator("voicelink_username", "voicelink_password", mode="before")
    @classmethod
    def _login_has_no_line_ending(cls, value: Any) -> Any:
        """Only a trailing line ending is removed: a username can hold spaces (a full name), and a
        password can start or end with one."""
        return value.rstrip("\r\n") if isinstance(value, str) else value

    @field_validator("terms_effective_from", "privacy_effective_from", mode="before")
    @classmethod
    def _empty_date_is_none(cls, value: Any) -> Any:
        return None if isinstance(value, str) and not value.strip() else value

    # Job BR (ADR 0076): WhatsApp (Meta's Cloud API). All of it is off until the owner sets
    # these: OUTBOX_ADAPTER=whatsapp turns real sending on; the webhook answers only with the app
    # secret and the verify token set. Secrets come ONLY from the environment (or the host's
    # secret manager); none is stored in the database, logged or returned.
    # C10 (owner yes, 13 Nov 2026): the owner opens an approved message in their own WhatsApp and
    # says "I sent it" (POST /outbox/messages/{id}/mark-sent). Off in production, on in staging.
    outbox_whatsapp: bool = False
    whatsapp_api_base: str = "https://graph.facebook.com"
    whatsapp_graph_version: str = "v25.0"
    whatsapp_app_secret: SecretStr | None = None
    whatsapp_verify_token: SecretStr | None = None
    # a JSON object {"<WhatsApp account id>": "<app secret>"}: a business with its OWN Meta app
    # has its webhooks signed with THAT app's secret, not ours. Empty: only WHATSAPP_APP_SECRET
    # counts. A payload is accepted by one of these only when EVERY account it names is listed.
    whatsapp_app_secrets: SecretStr | None = None
    # the access token used for every business unless WHATSAPP_ACCESS_TOKENS names its own
    whatsapp_access_token: SecretStr | None = None
    # a JSON object {"token_ref": "token", ...}; a business's token_ref names its entry
    whatsapp_access_tokens: SecretStr | None = None
    # TEST FENCE (staging): the only numbers a message may go to (; or , between them, digits with
    # the country code). Unset = no fence (production). Set but empty = nothing goes out at all.
    whatsapp_allowed_recipients: str | None = None
    # Meta's ids of the number and the account (not secrets)
    whatsapp_phone_number_id: str | None = None
    # W3: Embedded Signup (Tech Provider). Public ids, not secrets: the app id and the Embedded
    # Signup configuration id the web SDK opens with.
    whatsapp_app_id: str | None = None
    whatsapp_embedded_config_id: str | None = None
    # WHATSAPP_EMBEDDED_VERSION: the Embedded Signup version of the owner's configuration (v4 or v5)
    whatsapp_embedded_version: str = "v5"
    # After "Connect WhatsApp" worked: our templates go to that account for review. False: off.
    whatsapp_auto_templates: bool = True
    # A shop keeps the WhatsApp Business app on the same number
    # (docs/contracts/whatsapp-coexistence.md).
    # Off: Connect does not offer it, and Meta's echoes and account events are ignored.
    whatsapp_coexistence: bool = False
    # CONFIRM_WITHOUT_AUTHENTICATOR (owner, 21 Nov 2026: no 2FA by default): a person without the
    # authenticator sends templates to WhatsApp only with confirm=true; off until the web sends it
    confirm_without_authenticator: bool = False
    whatsapp_waba_id: str | None = None
    # the account the API signs in as to hand a webhook to the database (registered by the
    # operator; belongs to no workspace)
    channel_agent_email: str | None = None
    channel_agent_password: SecretStr | None = None

    # Job DV: "talk to your assistant" in the browser (a WebSocket). Off until
    # BROWSER_VOICE_ENABLED=true and the keys it speaks with are set (SARVAM_API_KEY,
    # CARTESIA_API_KEY, ANTHROPIC_API_KEY for the default turn model). Caps are per workspace.
    browser_voice_enabled: bool = False
    # VOICE_TALK_PRIMARY: Live talk speaks with Cartesia, the main voice (owner, 13 Nov 2026; the
    # default stays off, and production keeps it off until the owner says; staging declares true)
    voice_talk_primary: bool = False
    browser_voice_session_seconds: int = 3600
    # Live conversation standard (owner, 31 Oct 2026): an unfinished thought is not
    # answered (A1/A2);
    # a sound while the assistant speaks pauses it and a cough or a "hmm" lets it go on (B1/B2).
    # Both default on.
    browser_voice_semantic_turns: bool = True
    browser_voice_barge_in_ms: int = 450   # the phone's number
    browser_voice_verify_barge_in: bool = True
    # options beside each voice and the sample-of-a-call preview (voice-options-preview.md)
    voice_options: bool = False
    usage_overview: Literal["off", "on"] = "off"   # GET usage/overview
    # minutes between reads of a linked Google Sheet (owner, 2 Dec 2026: 15 was too late);
    # a link whose last read failed waits four times as long
    sheet_sync_every_min: int = Field(default=5, ge=2, le=60)
    voice_credits_total: int = Field(default=0, ge=0)   # owner's total voice credits; 0 = unknown
    # the most quiet (ms) that ends a turn once the speaker pauses mid-sentence
    browser_voice_pause_cap_ms: int = Field(default=600, ge=350, le=900)
    # Casual Live turns (small talk, general help) on the fast tier, written into the same thread.
    browser_voice_fast_smalltalk: bool = True
    # Audio pacing: at most this many ms of audio are sent ahead of what the browser has played.
    # 0: as fast as the voice makes it.
    browser_voice_audio_ahead_ms: int = 300
    # Speculative start (A3): the model starts on a stable, finished-looking partial.
    browser_voice_speculative: bool = True
    # Fillers only when the wait is real: after this many ms without answer audio;
    # never on small talk.
    # (owner, 14 Dec 2026: 1000, was 800; the same number is in browser_voice/limits.py
    # and conversation/fillers.py)
    browser_voice_filler_after_ms: int = 1000
    browser_voice_filler_on_casual: bool = False
    # The audio turn model (Indic Smart Turn, ONNX, BSD-2): off | shadow (measured and
    # recorded, changes nothing) | on (moves the text reading of "finished" by one step).
    # No file or a load failure means the text rules alone, in every mode.
    # A finished-looking command waits this long for more (0: off); questions and chat never wait.
    browser_voice_command_wait_ms: int = 900
    # Barge-in only (while the assistant speaks) and only with the language pill set: speech
    # clearly in another language is background. Stop words always interrupt;
    # BROWSER_VOICE_STOP_WORDS replaces the built-in list (comma separated).
    browser_voice_language_gate: bool = False
    browser_voice_stop_words: str = ""
    # Speaker check (browser Live talk only): off | shadow (measured, decides nothing) |
    # on (a voice that is not this session's speaker does not interrupt; stop words still
    # do). The voice signature lives in memory for one session and is never stored.
    # Phone calls: never, until the lawyer review.
    browser_voice_speaker_check: str = "off"
    browser_voice_speaker_model: str = (
        "/srv/models/campplus_zh_en_fp32.onnx"
    )
    browser_voice_audio_turn: str = "shadow"
    browser_voice_audio_turn_model: str = "/srv/models/indic-smart-turn-base-int8.onnx"
    # AI phone calls (job phone-calls): off | sandbox | live. `live` is refused by the gate
    # until TELEPHONY_LIVE_CONFIRMED is true (set after the legal answers). In sandbox only the
    # numbers in TELEPHONY_SANDBOX_NUMBERS (comma separated, +91...) can be rung.
    telephony_mode: str = "off"
    # Lead Finder (ADR 0119): off | fixture | places. `fixture` = synthetic businesses only
    # (demo workspaces, tests). `places` uses Google Places API (New) Text Search ONLY in a
    # workspace whose real-data gate is open AND only when GOOGLE_PLACES_API_KEY is set (Secret
    # Manager: sme-google-places-api-key, the owner's step); elsewhere it falls back to the
    # fixture. The cost per search is an ESTIMATE in paise.
    # The key is the one setting below (google_places_api_key), shared with the web-search lane.
    # DEFAULT OFF (16 Dec 2026): a missing setting must never show invented businesses to
    # customers; staging, demos and tests ask for `fixture` or `places` explicitly. In
    # production `fixture` is refused (app/main.py).
    lead_finder: str = "off"
    lead_finder_places_cost_paise: int = 300
    # Google Places route 1 (owner, 12 Nov 2026) without a key or a cost: invented businesses
    # in Google shape, only where the real-data gate is open. ON in staging, OFF in production.
    lead_finder_places_mock: bool = False
    telephony_live_confirmed: bool = False
    telephony_sandbox_numbers: str = ""
    # The shop's own mobile number(s), comma separated (a Secret Manager value). A call showing
    # one of them (or our own line) as the caller is a forward that hid the real number: no lead,
    # and the record says so (app/telephony/caller_guard.py).
    telephony_shop_numbers: str = ""
    # A workspace's own keys (owner, 5 Nov 2026; app/workspace_secrets.py): off (default) | fake |
    # gcp = Secret Manager in WORKSPACE_SECRETS_PROJECT, one secret per workspace and kind
    # (sme-ws-<workspace>-<kind>), the instance's own identity; fingerprint: SUPPRESSION_HMAC_KEY.
    workspace_secrets: str = "off"
    workspace_secrets_project: str | None = None
    # Google Calendar 2-way sync (appointment booking slice 4, app/google_calendar): the OAuth
    # client the owner creates (Secret Manager sme-google-oauth-client-id / -secret). Missing:
    # the feature answers not_configured (409). GOOGLE_CALENDAR_FAKE=true: the in-memory fake
    # Google (development and tests only). PUBLIC_WEB_BASE_URL: where the callback sends the
    # browser back (default: the first API_CORS_ORIGINS entry).
    google_oauth_client_id: SecretStr | None = None
    google_oauth_client_secret: SecretStr | None = None
    # GOOGLE_CALENDAR: the Google client alone never switches the calendar on (S0, 7 Dec 2026)
    google_calendar: Literal["off", "on"] = "off"
    google_calendar_fake: bool = False
    # Google Contacts import (connectors v2, app/google_contacts): ONE read of the person's own
    # contacts (contacts.readonly, no refresh token, revoked at once), handed to the Files import.
    # Off by default; needs the same OAuth client as Google Calendar, WORKSPACE_SECRETS,
    # PUBLIC_BASE_URL (https) and the web address.
    google_contacts_import: Literal["off", "on"] = "off"
    public_web_base_url: str | None = None
    telephony_max_concurrent: int = 2
    # CAPACITY_WARN_AT: the e-mail "phone lines nearly full" from this many calls at once.
    # None (default) = two below the limit, as before.
    capacity_warn_at: int | None = Field(default=None, ge=1, le=1000)
    # REFUSED_CALLS_RECORD (23 Dec 2026): an incoming call refused because every line was busy is
    # written as a missed call with the caller's number. Off (default): nothing about it is written.
    # Turn on only after the public privacy text says that such a number is kept.
    refused_calls_record: bool = False
    # HUNG_UP_CALL_BACK (25 Dec 2026): a caller who hung up before they were helped, or whom we
    # could not take, is one entry in "Needs you" with the number, 7 days or until done, for a
    # person to call back (migration 20261231998838). Nothing is dialled. Off (default): nothing
    # about it is written. Turn on only after the public privacy text says so.
    hung_up_call_back: bool = False
    # CALL_HISTORY_MATCH (27 Dec 2026, migration 20261231998852; does nothing before the operator's
    # app.operator_set_call_history_match(true) in the database): at the end of an incoming call
    # the caller's number is compared with the business's saved contacts, so that the call is in
    # that person's history. The number is not stored. Off (default): only a call whose number is
    # kept for a call back is in the history. Turn on only after the public privacy text says so.
    call_history_match: bool = False
    # CALLER_MEMORY (27 Dec 2026, migration 20261231998854; docs/contracts/caller-memory.md): at the
    # start of an incoming call the assistant may know who rings: the name, visits still to come,
    # open quotes and orders as a word, the days of the last three calls or chats, never what
    # they were about. No sentence anybody wrote or said. Each shop can switch it off.
    # Off (default): nothing is read and the instructions are byte for byte those of before.
    # Turn on only after the public privacy text says so.
    caller_memory: bool = False
    # CALL_VISIT_CHANGES (27 Dec 2026, migration 20261231998855;
    # docs/contracts/call-visit-changes.md): a caller can move or cancel a visit they already have
    # on an incoming call, and a new time agreed with them never becomes a second visit. Off
    # (default): nothing is read, and the instructions and the end of a call are those of before.
    call_visit_changes: bool = False
    # HUNG_UP_AUTO_CALL (25 Dec 2026; docs/contracts/hung-up-auto-call.md; migration
    # 20261231998839): the assistant calls such a person back ONCE by itself, within two hours,
    # for a business whose Owner switched it on. It also needs HUNG_UP_CALL_BACK, everything a
    # real outgoing call needs (OUTBOUND_REAL and the rest of the gate), VoiceLink, and the same
    # value in the worker, which asks the API over OUTREACH_API_URL. Off (default): the kind of
    # call does not exist.
    hung_up_auto_call: bool = False
    # CALL_HAND_OVER (26 Dec 2026): a shop can choose that a caller who asks for a person is
    # connected to the owner's own phone (VoiceLink's `transfer`; not yet seen on a real call).
    # Off (default): no shop sees the setting, nothing is read, everybody is called back.
    call_hand_over: bool = False
    # TELEPHONY_FAKE_PROVIDERS (23 Dec 2026): a load test's switch (scripts/voicelink_load.py).
    # Calls are answered by a pretend recogniser, voice and model (no provider is asked) and no call
    # is placed. Off by default; refused at start with TELEPHONY_MODE=live.
    telephony_fake_providers: bool = False
    # the longest an inbound call may run, in seconds (never above 300);
    # owner, 6 Nov 2026: 180 on staging's own number
    telephony_max_call_s: int = 300
    # The assistant does the work (chat files, plan cards, the router, Settings > Activity): which
    # workspaces have it. Unset = every workspace (local, tests); ids separated by ; or , = only
    # those (staging: the owner's test workspaces, 5 Nov 2026); set but empty or "none" = none.
    assistant_work_tenants: str | None = None
    # The developer API (ADR 0121; docs/contracts/developer-api.md): off (default) |
    # test (test-mode keys and the sandbox; no live keys exist)
    developer_api: Literal["off", "test"] = "off"
    # Live developer keys (sk_live_; docs/developer/sandbox-and-live.md): off (default; every live
    # key answers 422 live_not_available and creating one is refused: the kill switch, next to the
    # database switch `developer_live`) | on. Staging only until the owner's gate; production off.
    developer_live: Literal["off", "on"] = "off"
    # Outbound webhooks (docs/contracts/webhooks-out.md): off (default; the routes answer 404 and
    # the worker sends nothing: the kill switch) | on. Needs WORKSPACE_SECRETS (the signing
    # secrets live in Secret Manager). Production stays off until the owner's gate.
    webhooks_out: Literal["off", "on"] = "off"
    # "Have us set it up" (a shop asks our team to connect a tool for it;
    # docs/contracts/support-requests.md): off (default; the routes answer 404) | on.
    # Nothing is sent: it makes a ticket in the admin queue.
    support_requests: Literal["off", "on"] = "off"
    # "Get help" (docs/contracts/help-tickets.md): off (default; the routes answer 404) | on
    help_tickets: Literal["off", "on"] = "off"
    # The worker pulls IndiaMART leads by itself for every business that saved its OWN key
    # (app/lead_sources/indiamart_pull.py). Off by default: nothing is asked of IndiaMART and
    # nothing is read from Secret Manager.
    indiamart_pull: Literal["off", "on"] = "off"
    # A web-address lead source also reads IndiaMART's Push API body
    # (app/lead_sources/indiamart_push.py). Off by default.
    indiamart_push: Literal["off", "on"] = "off"
    # Results into the business's own CRM or sheet (docs/contracts/crm-push.md): off (default;
    # the routes answer 404 and the worker pushes nothing: the kill switch) | on. Needs
    # WORKSPACE_SECRETS (the keys live in Secret Manager). Zoho CRM and Salesforce stay "needs
    # setup by us" until the owner registers our client with each vendor and these are set.
    # Production stays off until the owner's gate.
    crm_push: Literal["off", "on"] = "off"
    crm_push_zoho_client_id: str | None = None
    crm_push_zoho_client_secret: SecretStr | None = None
    crm_push_salesforce_client_id: str | None = None
    crm_push_salesforce_client_secret: SecretStr | None = None
    # "Also bring new leads from my CRM" (the lead pull, docs/contracts/crm-push.md): off | on.
    # Needs CRM_PUSH. Staging first.
    crm_pull: Literal["off", "on"] = "off"
    # HubSpot and Pipedrive 'sign in and allow' (the apps Stack19 registered): the client id and
    # secret of each; without them the key way is the only way
    crm_push_hubspot_client_id: str | None = None
    crm_push_hubspot_client_secret: SecretStr | None = None
    crm_push_pipedrive_client_id: str | None = None
    crm_push_pipedrive_client_secret: SecretStr | None = None
    # Jobs (jobs contract 1.0, 1.1): off (default) | on. Off: every /jobs route is a 404.
    # JOBS_GET_PAID: off (default) hides the "get paid" job templates (Get paid ships in v1.1).
    jobs: Literal["off", "on"] = "off"
    jobs_get_paid: Literal["off", "on"] = "off"
    # Qualification (docs/contracts/qualification.md): a job's own questions (at most 8) and a
    # rule that decides qualified, rejected or unclear BY CODE. False (default): the job page
    # shows no questions and refuses them, a call asks nothing extra and stores no result.
    # Needs JOBS. Production stays off until the planner turns it on.
    qualification: bool = False
    # Commerce and notifications (docs/contracts/commerce-notify.md). Each switch is off by
    # default; production stays off until the owner's gate.
    #   COMMERCE      Shopify and WooCommerce orders, abandoned carts, catalogue (app/commerce)
    #   NOTIFY_OUT    Slack, Telegram, Teams messages (app/notify_out)
    #   CALENDAR_IN   Calendly and Cal.com bookings in, Outlook calendar (app/calendar_in)
    #   LEAD_FORM_TEMPLATES  Typeform, Tally, Jotform, Webflow, Google Ads, TradeIndia readers
    # The first three need WORKSPACE_SECRETS (their keys live in Secret Manager).
    commerce: Literal["off", "on"] = "off"
    notify_out: Literal["off", "on"] = "off"
    calendar_in: Literal["off", "on"] = "off"
    lead_form_templates: Literal["off", "on"] = "off"
    # Outlook calendar: the OAuth app Stack19 registers (commerce-notify.md section D). Missing:
    # the card says "needs setup by us".
    microsoft_oauth_client_id: SecretStr | None = None
    microsoft_oauth_client_secret: SecretStr | None = None
    # Who speaks on a call: haiku (default, steady) | sarvam (Sarvam 105B first, ~320 ms faster
    # to the first word, behind a first-token deadline that falls back to Haiku).
    # Measured 31 Oct 2026: docs/runbooks/phone-model.md.
    telephony_llm: str = "haiku"
    telephony_first_token_ms: int = 1200
    # A caller who speaks another language than the line's (app/telephony/language_ear.py): for the
    # first N caller turns, and N after each switch, a second recogniser hears which language it is.
    # 0 = off (the call's own recogniser only). Its audio is billed a second time.
    telephony_language_listen_turns: int = Field(default=0, ge=0, le=50)
    # What a started minute of a call costs, in paise: a configurable ESTIMATE (the owner asks
    # Exotel for the real price), shown as an estimate everywhere.
    telephony_cost_paise_per_minute: int = 100
    # The line's billing pulse in seconds: 60 (a started minute, the Exotel placeholder above) or 30
    # (Plivo India lists Rs 0.38 a minute in 30-second pulses, before GST; staging sets 38 and 30).
    telephony_cost_pulse_s: int = 60
    # INBOUND calls only, when the line charges differently by direction (VoiceLink reseller: Rs
    # 0.25 a minute in, Rs 0.50 out, 60 s pulses from the answer). Unset: one rate for both.
    telephony_cost_paise_per_minute_inbound: int | None = None
    # Inbound on the Exotel sandbox (job phone-calls part 5). Outbound stays refused by the gate
    # until TELEPHONY_OUTBOUND is true (there is no dialer yet). The stream secret signs the
    # per-call token of the Voicebot URL (Secret Manager: sme-exotel-stream-secret).
    telephony_outbound: bool = False
    # SANDBOX ONLY, for testing (owner, 28 Nov 2026): a sandbox-list number ignores the
    # calling hours. Ignored in live mode. Remove before the 2 Dec real-data gate.
    telephony_sandbox_ignores_hours: bool = False
    # the global kill switch in front of every real (non-sandbox) outbound call; off until the
    # telecom provider has answered (lawyer's opinion, 25 Nov 2026)
    outbound_real: bool = False
    # VISIT_CALLS (RC-VISIT1, 21 Dec 2026): people a shop uploads as "visited or spoke to us and
    # agreed to a call" may be called from that upload's own list, 7 days. Off: the routes are 404.
    visit_calls: bool = False
    # The named lists of "What you sell" (28 Nov 2026): off until the planner turns it on.
    what_you_sell_lists: bool = False
    # Recurring reminders (9 Dec 2026): a reminder that repeats (rent or a fee on a day, a
    # yearly renewal, a check-up every six months) for a list of customers, by WhatsApp or as
    # a call task. Off: the routes answer 404 and the worker makes nothing.
    recurring_reminders: bool = False
    employees: bool = False   # EMPLOYEES: AI employees
    employee_copy: bool = False   # EMPLOYEE_COPY: copies of the main assistant (needs EMPLOYEES)
    employee_questions: bool = False   # EMPLOYEE_QUESTIONS: asks what the job needs; off = 404
    send_on_request: bool = False   # SEND_ON_REQUEST (1 Dec 2026): send on request; 404 while off
    could_not_answer: bool = False   # COULD_NOT_ANSWER (25 Dec 2026): app/not_answered; off = 404
    wa_providers: bool = False   # WA_PROVIDERS (2 Dec 2026): provider connections; off = 404
    wa_provider_interakt: bool = False
    wa_provider_aisensy: bool = False
    setup_flow: bool = False   # SETUP_FLOW (2 Dec 2026): Tell, Review, Approve; needs EMPLOYEES
    signup_bounces: bool = False   # SIGNUP_BOUNCES (2 Dec 2026): bounce events; off = 404
    resend_webhook_secret: SecretStr | None = None   # Svix secret of the Resend webhook
    # The number picker (28 Nov 2026): a business picks its own VoiceLink number; we buy it with OUR
    # money. Off until the planner turns it on (and the database switch is on too).
    phone_picker: bool = False
    number_finisher: bool = False  # NUMBER_FINISHER: the worker finishes bought numbers
    # Extra lines (26 Nov 2026; migration 20261231992500): a workspace's "calls at once" is
    # its own count (2 for each number + the extra lines it bought from its credits), not
    # the deployment's. OFF until the planner turns it on (the database switch is off too).
    # TELEPHONY_MAX_CONCURRENT stays as the hard cap above every workspace.
    extra_lines: bool = False
    # Never sell more extra lines than the server can carry (24 Dec 2026, migration 998815): the
    # extra lines of ALL shops together stay within TELEPHONY_MAX_CONCURRENT minus this reserve.
    extra_lines_reserve: int = Field(default=3, ge=0, le=100)
    extra_lines_warn_at: int = Field(default=4, ge=1, le=1000)   # EXTRA_LINES_WARN_AT: tell the team when this many are sold  # noqa: E501
    # NUMBER_RENT (9 Dec 2026): the worker's monthly pass that takes the rent of a phone number
    # from the credits (the database has its own platform switch too). Off by default.
    number_rent: bool = False
    # NUMBER_RENEWAL (16 Dec 2026): the worker tells an Owner once when mobile numbers are for
    # sale again (the "Tell me" tick, app/numbers/stock_poll.py). Off by default.
    number_renewal: bool = False
    # STAFF_STOCK_TELL_SEND (19 Dec 2026, staff console P1 PR-12): the console's "Tell waiting
    # businesses now" sends the stock e-mail ONLY when this is true. Off (default) = a dry run:
    # the console sees who WOULD be told (counts, masked addresses); nothing is sent or changed.
    # Not declared anywhere; real sends need the owner's typed line.
    staff_stock_tell_send: bool = False
    # Buying the channel at VoiceLink for an extra line. OFF = the fake provider (nothing is
    # bought, nothing is called); ON needs the VoiceLink login, never without the planner.
    voicelink_channel_buy: bool = False
    voicelink_channel_buy_max_inr: float = 200.0           # the most one channel purchase may cost in all (a hard cap, rupees)  # noqa: E501
    voicelink_channel_wallet_floor_inr: float = 500.0      # never buy with less than this left in our VoiceLink wallet afterwards  # noqa: E501
    # The worker's automatic VoiceLink supply (18 Dec 2026, app/voicelink_supply.py): ALL OFF by default.  # noqa: E501
    #   VOICELINK_RENEWALS=off|alert|renew  alert = read the auto_renew flags and the wallet and tell the team; renew = also pay the renewal of what expires within 3 days and is not set to renew (guarded)  # noqa: E501
    #   VOICELINK_CHANNEL_SUPPLY            buy channels (needs VOICELINK_CHANNEL_BUY too) when the free pool is low or a business waited more than 15 minutes for one  # noqa: E501
    voicelink_renewals: str = "off"
    voicelink_renew_max_inr: float = 1000.0                # the most one renewal payment may cost in all (rupees)  # noqa: E501
    voicelink_renew_wallet_floor_inr: float = 500.0        # the renewal must leave at least this in our VoiceLink wallet  # noqa: E501
    voicelink_renew_month_max_inr: float = 0.0             # all renewal payments of one month (India) together; 0 = none is paid (the owner's yes sets it)  # noqa: E501
    voicelink_channel_supply: bool = False
    voicelink_channel_min_free: int = 2                    # buy when fewer free channels than this are left  # noqa: E501
    voicelink_channel_monthly_max: int = 3                 # at most this many channels bought by the job in one calendar month  # noqa: E501
    voicelink_channel_buys_per_day: int = Field(default=1, ge=0, le=10)   # purchases (of 1 to 3 channels each) in one day; the monthly limit above still holds  # noqa: E501
    # business KYC per VoiceLink client (Model B, 24 Nov 2026; docs/contracts/business-kyc.md):
    # off in production. ON: a number is bought under the workspace's OWN client once its KYC
    # is complete (else `kyc_required`); KYC_RETURN_URL is the page DigiLocker returns to.
    kyc_per_client: bool = False
    kyc_return_url: str | None = None
    picker_client_id: int | None = None      # OUR VoiceLink client the bought numbers are given to
    picker_bot_id: int | None = None         # OUR WebSocket bot the numbers are pointed at
    picker_wallet_floor_inr: int = 1000      # never buy with less than this in our VoiceLink wallet
    picker_max_total_inr: int = 500          # the most one number may cost a month, before GST
    # Live take-over (job TO, owner decision 10 Nov 2026): a short spoken announcement to the caller
    # when a person from the business takes over. OFF by default (the owner will choose);
    # TAKEOVER_ANNOUNCE=true turns it on.
    takeover_announce: bool = True   # a person joining a live call is announced to the caller (lawyer's opinion, 25 Nov 2026; was off)  # noqa: E501
    takeover_allowed: bool = False
    # TAKEOVER_ALLOWED: listening in on a live call is NOT available at launch (owner, 18 Nov 2026)  # noqa: E501
    exotel_stream_secret: SecretStr | None = None
    # Plivo (job 3 phase A, 10 Nov 2026): inbound calls on a Plivo number. The Auth Token (Secret
    # Manager: sme-plivo-auth-token) signs Plivo's requests to us and, with a fixed word, our
    # per-call token. With it set (and TELEPHONY_MODE sandbox or live) the Plivo addresses under
    # /v1/telephony/plivo answer; without it they answer "off". The Auth ID is only for calls WE
    # place (phase B).
    plivo_auth_token: SecretStr | None = None
    plivo_auth_id: str | None = None
    # VoiceLink (24 Nov 2026; app/telephony/voicelink_routes.py): the secret in our WebSocket
    # bot's address, at least 32 characters, from Secret Manager. Without it the VoiceLink
    # address answers nothing. Inbound only.
    voicelink_ws_token: SecretStr | None = None
    # VoiceLink is the only telephony provider (owner, 24 Nov 2026). Its reseller login (a username
    # and a password, from Secret Manager; the password never in a log) is used to place outbound
    # calls (`add_lead`), to read the wallet for the daily low-balance check and to list numbers.
    # TELEPHONY_PROVIDER: "" (the provider whose login is given; Plivo's wins when both are) |
    # "voicelink" | "plivo". The API base is VoiceLink's own; a setting only so a test can use
    # a fake.
    telephony_provider: str = ""
    voicelink_username: SecretStr | None = None
    voicelink_password: SecretStr | None = None
    voicelink_api_base: str = "https://app.voicelink.co.in/api/v1"
    # Call recording is ON on purpose (owner decision 28 Nov 2026, option B: in the first weeks
    # VoiceLink records calls so the owner can review quality). True: inbound calls open with "This
    # call may be recorded to improve the service" and the daily check raises an item only when
    # VoiceLink shows recording OFF. False (default): no notice; the check raises an item when ON.
    voicelink_recording_expected: bool = False
    # in-app KYC of a business's phone number (owner, 14 Nov 2026). OFF until the owner says so:
    # the form is checked and nothing is sent to Plivo. ON files the application with Plivo.
    plivo_kyc_live: bool = False
    # The daily Plivo balance check (owner, 19 Nov 2026; app/ops/plivo_balance.py), run by the
    # scheduler worker. OFF until the owner switches it on. Plivo's Account API reports
    # `cash_credits` in USD (its documentation), the limit is in rupees: the credits are converted
    # at PLIVO_BALANCE_INR_PER_UNIT (rupees for one unit of PLIVO_BALANCE_CURRENCY; required unless
    # that is INR). Below PLIVO_BALANCE_MIN_INR a "Needs you" item is raised for the platform owner
    # and ONE WhatsApp message goes to PLIVO_BALANCE_ALERT_TO (the owner's own number): an approved
    # utility template PLIVO_BALANCE_TEMPLATE with one variable, from the platform's own WhatsApp
    # number (WHATSAPP_PHONE_NUMBER_ID).
    plivo_balance_check: bool = False
    # The WhatsApp platform token's expiry, read once a day (app/ops/token_expiry.py).
    # Off by default; the worker's own WHATSAPP_ACCESS_TOKEN is the token asked about.
    token_expiry_check: bool = False
    # WhatsApp's decision on our templates, read every few minutes (status_sync.py). Off by default.
    template_sync: bool = False
    plivo_balance_min_inr: int = 300
    plivo_balance_currency: str = "USD"
    plivo_balance_inr_per_unit: float = 0.0
    plivo_balance_alert_to: str | None = None
    plivo_balance_template: str = "platform_alert"
    plivo_balance_template_language: str = "en"
    phone_numbers_provider: str = "off"   # off | fake | plivo (app/phone_numbers)
    telephony_inbound_language: str = "en"
    telephony_inbound_business: str = "the business"
    # how the Voicebot URL answers: json ({"url": "wss://..."}) | text (the bare address)
    exotel_stream_url_format: str = "json"
    # Exotel's SHARED trial number (sandbox only; owner 4 Nov 2026): its calls are recorded under
    # Exotel's trial host account, so the call lookup cannot confirm them. All three set, a call
    # to EXOTEL_TRIAL_NUMBER is admitted when the token, the one caller, the start message's
    # account_sid (= EXOTEL_SID) and app id all match: one call at a time, N a day, a short cut.
    exotel_trial_number: str = ""
    exotel_trial_caller: str = ""
    exotel_trial_app_id: str = ""
    exotel_trial_calls_per_day: int = 10
    exotel_trial_max_call_s: int = 180
    browser_voice_day_seconds: int = 7200
    # "hi=transcribe,ml=verbatim": the recogniser mode per language, over the built-in defaults
    browser_voice_stt_modes: str = ""
    # search by the words said on calls (POST /calls/search): off until migration 996300 is applied
    call_search: bool = False
    # the Sarvam realtime recogniser (STT_REALTIME_MODEL); the default is the old one
    # Sarvam's docs call v3-realtime legacy and name v4 (2 Dec 2026): flip on staging only
    stt_realtime_model: Literal["saaras:v3-realtime", "saaras:v4"] = "saaras:v3-realtime"
    # tell the recogniser of a call the words of the business (STT_WORD_HINTS,
    # app/telephony/word_hints.py); only saaras:v3-realtime is sent any
    stt_word_hints: bool = False

    # calls over an 8 kHz telephone line only (STT_PHONE_REQUEST), never talk in the browser:
    # "today" = the settings above; "v4-line-codemix" = saaras:v4 hears the line's own 8 kHz A-law
    # and writes English words in Latin letters (mode codemix); no words are sent
    stt_phone_request: Literal["today", "v4-line-codemix"] = "today"

    @field_validator("stt_phone_request", mode="before")
    @classmethod
    def _empty_phone_request_is_today(cls, value: Any) -> Any:
        return "today" if isinstance(value, str) and not value.strip() else value

    @field_validator("stt_word_hints", mode="before")
    @classmethod
    def _empty_word_hints_are_off(cls, value: Any) -> Any:
        return False if isinstance(value, str) and not value.strip() else value

    browser_voice_day_tts_chars: int = 12000
    # spend limits for free workspaces (app/spend_limits.py): 0 = none; opening sign-up needs both
    browser_voice_free_day_seconds: int = Field(default=0, ge=0)
    # talking day of a workspace with a top-up and money left (14 Dec 2026); 0: the free day
    browser_voice_payer_day_seconds: int = Field(default=0, ge=0)
    # free talk of all free workspaces together, a day (23 Dec 2026, browser_voice/free_talk.py):
    # 600 minutes = Rs 1,800 a day at Rs 3 a minute; 0: none. Off while the free day above is 0
    free_talk_platform_day_seconds: int = Field(default=36_000, ge=0)
    voice_preview_day_renders: int = Field(default=0, ge=0)
    spend_limit_exempt_tenants: str = ""
    # PUT /whatsapp/account (ids typed by hand): off; connecting asks Meta whose number it is
    whatsapp_manual_account: bool = False
    # AUTO_REPLY_LISTS (9 Dec 2026): the automatic WhatsApp reply may state what the catalogue and
    # the owner's lists hold (names, categories, availability; never a price). Off by default.
    auto_reply_lists: bool = False
    # PERCENT_GUARD (9 Dec 2026): a percent figure the owner never wrote (notes, FAQ answers,
    # approved facts) is never spoken on a call and holds a WhatsApp reply for the Owner. Off.
    percent_guard: bool = False
    # CALL_SAMPLES (25 Dec 2026): a caller who asks for photos gets them on WhatsApp during the
    # call, for the businesses whose Owner chose it. Needs migration 20261231998826. Off.
    call_samples: bool = False
    # VISIT_CONFIRM_WHATSAPP (25 Dec 2026): after a visit is booked (chat, call or by a person of
    # the business) the customer gets a WhatsApp confirmation. Needs migration 20261231998828 in
    # the database, and the same value on the API and the worker. Off.
    visit_confirm_whatsapp: bool = False
    # CUSTOMER_PHOTOS (29 Dec 2026): the photos customers send on WhatsApp are kept 90 days and
    # shown in the chat (docs/contracts/customer-photos.md). Needs migration 20261231998890 and the
    # same value on the API and the worker. Off.
    customer_photos: bool = False
    spend_limit_plans: str = ""   # the plan ids the shorter talking day applies to; empty: all
    browser_voice_sessions_per_minute: int = 6
    # who answers the short turns: claude (the approved model, LLM_MODEL) or sarvam (105b:
    # needs its price row and LLM_SPEND_CAP_CONFIRMED, ADR 0102)
    browser_voice_turn_model: str = "claude"

    # Job DY: the assistant answers a customer's WhatsApp message on its own, in the worker, for the
    # workspaces whose Owner switched it on (public.auto_reply_set). Off until AUTO_REPLY_ENABLED=
    # true and ANTHROPIC_API_KEY and a model (AUTO_REPLY_MODEL, else LLM_MODEL) are set in the
    # WORKER's environment.
    auto_reply_enabled: bool = False
    auto_reply_model: str | None = None
    # A message received before this moment is never answered by itself (a time with its zone,
    # "2026-12-28T16:00:00+05:30"). Needed: without it, or when it cannot be read, the automatic
    # replies stay off (the database hands out everything of the last 24 hours).
    auto_reply_since: str | None = None

    # The AI lead reader (owner decision, 31 Oct 2026): the worker reads the first WhatsApp message
    # of a new lead (and later ones while need/quantity are empty) with a light model and stores
    # what it understood with LOW confidence. Off until LEAD_READER_ENABLED=true and
    # ANTHROPIC_API_KEY and a model (LEAD_READER_MODEL, else AUTO_REPLY_MODEL, else LLM_MODEL) are
    # set in the WORKER's environment.
    lead_reader_enabled: bool = False
    lead_reader_model: str | None = None

    # Job BY (ADR 0077): web-push to the team's browsers. Off until BOTH are set. The private
    # key is a secret: only from the environment, entered hidden, never logged or returned.
    vapid_private_key: SecretStr | None = None
    vapid_subject: str | None = None
    vapid_public_key: str | None = None

    # Job BP (ADR 0078): web research tools for the Main agent and, opt-in, the Research agent.
    # EVERYTHING is off until the owner sets these; keys come only from the environment (entered
    # hidden), are never logged, returned or stored. A provider named without its key stops the
    # process at start.
    web_search_provider: str = "off"  # off | fake | tavily | brave
    tavily_api_key: SecretStr | None = None
    brave_search_api_key: SecretStr | None = None
    places_provider: str = "off"  # off | fake | google
    google_places_api_key: SecretStr | None = None
    places_field_tier: str = "pro"  # pro (name, address, link) | ids (place ids only: free)
    metals_provider: str = "off"  # off | fake | metals_dev
    metals_dev_api_key: SecretStr | None = None
    # reading a page: off | fake (fixture pages, no network) | real (the guarded fetcher:
    # robots.txt, no private addresses, size and time limits)
    web_fetch: str = "off"

    @property
    def cors_origins(self) -> list[str]:
        """The validated list. A wildcard, a path, a trailing slash or (outside development) a
        non-https origin stops the process."""
        origins = [o.strip() for o in self.api_cors_origins.split(",") if o.strip()]
        for origin in origins:
            if not _ORIGIN.fullmatch(origin):
                raise ConfigurationError(
                    "API_CORS_ORIGINS holds an entry that is not an origin "
                    "(scheme://host[:port], no wildcard, no path)"
                )
            if not self.is_development and not origin.startswith("https://"):
                raise ConfigurationError("API_CORS_ORIGINS must be https outside development")
        return origins

    @property
    def is_development(self) -> bool:
        # Exact match: "prod", "production", "staging", "" and typos are all NOT development.
        return self.api_env == "development"


class AuthConfig:
    """Fully resolved, validated auth settings. Immutable once built."""

    def __init__(
        self,
        *,
        supabase_url: str,
        anon_key: str,
        issuer: str,
        audience: str,
        jwks_url: str | None,
        algorithms: tuple[str, ...],
        hs256_secret: str | None,
    ) -> None:
        self.supabase_url = supabase_url
        self.anon_key = anon_key
        self.issuer = issuer
        self.audience = audience
        self.jwks_url = jwks_url
        self.algorithms = algorithms
        self.hs256_secret = hs256_secret

    @property
    def rest_url(self) -> str:
        return f"{self.supabase_url}/rest/v1"


def _csv(value: str) -> tuple[str, ...]:
    return tuple(part.strip() for part in value.split(",") if part.strip())


def build_auth_config(settings: Settings) -> AuthConfig:
    """Resolve auth settings, or raise ConfigurationError.

    Development fills gaps from the local Supabase stack. Everything else must be explicit:
    missing issuer, audience, key material, or anon key means the process refuses to start.
    """
    dev = settings.is_development
    problems: list[str] = []

    url = (settings.supabase_url or (LOCAL_SUPABASE_URL if dev else "")).rstrip("/")
    if not url:
        problems.append("SUPABASE_URL is required")
    anon_key = settings.supabase_publishable_key or settings.supabase_anon_key or ""
    if not anon_key:
        problems.append("SUPABASE_PUBLISHABLE_KEY (or the legacy SUPABASE_ANON_KEY) is required")

    issuer = settings.supabase_jwt_issuer or (f"{url}/auth/v1" if dev and url else "")
    if not issuer:
        problems.append("SUPABASE_JWT_ISSUER is required")
    audience = settings.supabase_jwt_audience or ("authenticated" if dev else "")
    if not audience:
        problems.append("SUPABASE_JWT_AUDIENCE is required")

    algorithms = _csv(settings.supabase_jwt_algorithms or ("ES256" if dev else ""))
    if not algorithms:
        problems.append("SUPABASE_JWT_ALGORITHMS is required (e.g. ES256)")
    unsupported = [a for a in algorithms if a not in SUPPORTED_JWT_ALGORITHMS]
    if unsupported:
        problems.append(f"unsupported JWT algorithm(s): {', '.join(unsupported)}")

    jwks_url = settings.supabase_jwks_url or (
        f"{issuer}/.well-known/jwks.json" if dev and issuer else None
    )
    if any(a in ASYMMETRIC_JWT_ALGORITHMS for a in algorithms) and not jwks_url:
        problems.append("SUPABASE_JWKS_URL is required for asymmetric algorithms")

    secret = (
        settings.supabase_jwt_secret.get_secret_value() if settings.supabase_jwt_secret else None
    )
    if "HS256" in algorithms:
        if not secret:
            problems.append("SUPABASE_JWT_SECRET is required when HS256 is enabled")
        elif len(secret) < MIN_HS256_SECRET_LENGTH:
            problems.append("SUPABASE_JWT_SECRET is too short")

    if not dev:
        for name, value in (
            ("SUPABASE_URL", url),
            ("SUPABASE_JWT_ISSUER", issuer),
            ("SUPABASE_JWKS_URL", jwks_url or ""),
        ):
            if value and not value.startswith("https://"):
                problems.append(f"{name} must use https outside development")

    if problems:
        raise ConfigurationError("invalid auth configuration: " + "; ".join(problems))

    return AuthConfig(
        supabase_url=url,
        anon_key=anon_key,
        issuer=issuer,
        audience=audience,
        jwks_url=jwks_url,
        algorithms=algorithms,
        hs256_secret=secret if "HS256" in algorithms else None,
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
