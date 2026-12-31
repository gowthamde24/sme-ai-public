"""The scheduler's worker process (job AW, ADR 0068): `python -m app.scheduler.worker`, `make dev-worker-local`. One process, one thread, no queue, no new account: every `interval` seconds (default 60)
it signs in as its registered principal if it must and runs one tick (tick.py). A tick that fails for any reason is logged by its class name and the next one runs on time; the process only stops when told
to (Ctrl-C, SIGTERM) or when it is started wrongly. Two workers at once are safe: the database hands each message and each reminder to exactly one of them (row locks, SKIP LOCKED, a lease, a record
per reminder).

Safe by default: the worker does nothing unless the database lists a business, which it does only while the GLOBAL outbox switch AND that business's automatic sending are on. With the local fake
channel nothing ever leaves this machine."""

from __future__ import annotations

import argparse
import logging
import signal
import sys
import threading
import time
from collections.abc import Callable
from typing import Any, Protocol

import httpx

from app.ai_team.repository import PostgrestAiTeamRepository
from app.ai_team.standup_runner import StandupRunner
from app.autoreply.runner import AutoReplyRunner
from app.autoreply.visit_words import VisitWordsRunner
from app.autoreply.wiring import build_auto_reply, build_visit_words
from app.awayreply.repository import PostgrestAwayReplyRepository
from app.awayreply.runner import AwayReplyRunner
from app.billing.alerts import UsageAlerts
from app.billing.call_charge import CallCharger
from app.billing.mail import (
    BillingReminders,
    EmailSender,
    NumberNotices,
    PendingReminders,
    PostgrestBillingMailRepository,
    PostgrestNumberNoticeRepository,
    TrialReminders,
    build_sender,
)
from app.billing.provider import BillingProvider, build_provider
from app.billing.repository import PostgrestBillingRepository
from app.billing.service import BillingService
from app.calendar_in.sync import OutlookSync
from app.calendar_in.wiring import build_outlook_sync
from app.catalogue.storage import HttpStorageClient, StorageClient
from app.commerce.wiring import CommerceRunner, build_commerce_runner
from app.config import ConfigurationError, Settings, build_auth_config
from app.credits.receipt_email import ReceiptMails
from app.crm_push.runner import CrmPushRunner
from app.crm_push.wiring import build_crm_pull_runner, build_crm_push_runner
from app.dpdp.mail import DpdpJobs
from app.dpdp.wiring import build_dpdp_jobs
from app.extra_lines.wiring import build_extra_lines_pass
from app.google_calendar.sync import GoogleCalendarSync
from app.google_calendar.wiring import build_google_calendar_sync
from app.hardening.observe import install_logging
from app.lead_finder.housekeeping import ConversationPlanExpiry, PlacesExpiry
from app.lead_profile.read_runner import LeadReadRunner
from app.lead_profile.read_wiring import build_lead_reader
from app.lead_sources.indiamart_pull import IndiaMartPuller, build_indiamart_puller
from app.lead_sources.meta_connect import MetaLeadsService
from app.lead_sources.meta_wiring import build_meta_leads
from app.lead_sources.sync import SheetSync
from app.lead_sources.wiring import build_lead_sources
from app.notifications.repository import PostgrestNotificationsRepository
from app.notifications.runner import PushRunner
from app.notifications.webpush import WebPushSender
from app.notifications.wiring import build_vapid
from app.notify_out.runner import NotifyRunner
from app.notify_out.wiring import build_notify_runner
from app.number_rent import build_number_rent_pass
from app.numbers.stock_poll import StockPoll, build_stock_poll
from app.numbers.wiring import build_number_finisher
from app.observability.sentry import capture as sentry_capture
from app.observability.sentry import init_sentry
from app.ops.alerts import GoogleCapAlerts
from app.ops.plivo_balance import PlivoBalanceCheck, build_plivo_balance
from app.ops.staff_notices import StaffNotices
from app.ops.token_expiry import TokenExpiryCheck, build_token_expiry
from app.ops.usage import TIMEOUT_S as USAGE_TIMEOUT_S
from app.ops.usage import PostgrestUsageRecorder
from app.ops.welcome_mail import WelcomeMail
from app.outbox.adapter import ChannelAdapter, build_adapter
from app.outbox.service import media_signer
from app.outbox.voice_hook import VoiceNotes
from app.outreach.runner import OutreachRunner
from app.outreach.wiring import (
    build_outreach_runner,
    build_return_calls_pass,
    build_task_calls_pass,
)
from app.phone_numbers.wiring import build_phone_numbers
from app.privacy.housekeeping import Housekeeping
from app.privacy.repository import PostgrestPrivacyRepository
from app.recurring.runner import RecurringRunner
from app.rpc_base import RpcClient
from app.scheduler.repository import PostgrestSchedulerRepository, SchedulerRepository
from app.scheduler.session import PrincipalSession, SignInError
from app.scheduler.tick import TickResult, run_tick
from app.support_visits.mail import PostgrestSupportAskRepository, SupportAskMails
from app.suppression.exit_check import ExitCheck, exit_check
from app.suppression.repository import PostgrestSuppressionRepository
from app.suppression.wiring import build_key_ring
from app.telephony.housekeeping import NumberPurge, OrphanCalls
from app.tenancy.repository import TokenRejected
from app.voice.factory import build_note_voice
from app.voicelink_supply import build_voicelink_supply
from app.webhooks_out.runner import WebhookRunner
from app.webhooks_out.wiring import build_webhook_runner
from app.whatsapp.customer_photos import CustomerPhotos, build_customer_photos, photo_storage
from app.whatsapp.metered import metered
from app.whatsapp.status_sync import TemplateStatusSync, build_template_sync
from app.workspace_secrets_wiring import build_workspace_secrets

logger = logging.getLogger("app.scheduler.worker")

MIN_INTERVAL = 5
MAX_INTERVAL = 3600


class TokenSource(Protocol):
    """What the worker needs from its sign-in: a token that is good now, and a way to say it was refused."""

    def token(self) -> str: ...
    def invalidate(self) -> None: ...


class Worker:
    def __init__(
        self,
        repository: SchedulerRepository,
        adapter: ChannelAdapter,
        session: TokenSource,
        *,
        interval_seconds: int = 60,
        visit_confirm: bool = False,
        monotonic: Callable[[], float] = time.monotonic,
        storage: StorageClient | None = None,
        housekeeping: Housekeeping | None = None,
        push: PushRunner | None = None,
        lead_sheets: SheetSync | None = None,
        voice: VoiceNotes | None = None,
        billing_mail: BillingReminders | None = None,
        billing_clocks: BillingService | None = None,
        billing_pending_mail: PendingReminders | None = None,
        billing_trial_mail: TrialReminders | None = None,
        number_notice_mail: NumberNotices | None = None,
        receipt_mail: ReceiptMails | None = None,
        dpdp_jobs: DpdpJobs | None = None,
        outreach: OutreachRunner | None = None,
        task_calls: Any = None,
        return_calls: Any = None,
        phone_numbers: Any = None,
        usage_alerts: UsageAlerts | None = None,
        call_reconcile: Callable[[str], int] | None = None,
        extra_lines: Callable[[str], int] | None = None,
        number_rent: Callable[[str], int] | None = None,
        number_finisher: Callable[[str], Any] | None = None,
        number_stock: StockPoll | None = None,
        voicelink_supply: Callable[[str], int] | None = None,
        kyc_refresh: Callable[[str], int] | None = None,
        google_alerts: GoogleCapAlerts | None = None,
        staff_notices: StaffNotices | None = None,
        support_ask_mail: SupportAskMails | None = None,
        welcome_mail: WelcomeMail | None = None,
        auto_reply: AutoReplyRunner | None = None,
        visit_words: VisitWordsRunner | None = None,
        away_reply: AwayReplyRunner | None = None,
        lead_reader: LeadReadRunner | None = None,
        places_expiry: PlacesExpiry | None = None,
        plan_expiry: PlacesExpiry | None = None,
        orphan_calls: OrphanCalls | None = None,
        number_purge: NumberPurge | None = None,
        standups: StandupRunner | None = None,
        google_calendar: GoogleCalendarSync | None = None,
        outlook: OutlookSync | None = None,
        plivo_balance: PlivoBalanceCheck | None = None,
        token_expiry: TokenExpiryCheck | None = None,
        template_sync: TemplateStatusSync | None = None,
        customer_photos: CustomerPhotos | None = None,
        webhooks: WebhookRunner | None = None,
        indiamart_pull: IndiaMartPuller | None = None,
        crm_push: CrmPushRunner | None = None,
        crm_pull: Any = None,
        notify: NotifyRunner | None = None,
        commerce: CommerceRunner | None = None,
        meta_leads: MetaLeadsService | None = None,
        recurring: RecurringRunner | None = None,
        do_not_contact: ExitCheck | None = None,
    ) -> None:
        if not MIN_INTERVAL <= interval_seconds <= MAX_INTERVAL:
            raise ValueError("the interval must be between 5 and 3600 seconds")
        self._repository = repository
        self._adapter = adapter
        self._do_not_contact = do_not_contact   # asked before every message leaves; None = nothing is sent (fail closed)
        self._session = session
        self.interval_seconds = interval_seconds
        self._monotonic = monotonic
        # the worker signs the photos of a message it has CLAIMED with its own token: the database lets the registered worker read exactly those files (job BB), and no service key exists
        self._sign_media = media_signer(storage)
        self._housekeeping = housekeeping
        self._push = push
        # job DR / A2: the Google Sheets of leads that are kept in sync
        self._lead_sheets = lead_sheets
        # job CV: the spoken copy of a campaign message, made at send time by the text-to-speech provider (None = voice notes are not available in this process)
        self._voice = voice
        # job DI: the e-mails of a workspace that went read-only (day 1, 30, 60, 83); the FAKE sender sends nothing; only while the platform's billing switch is on
        self._billing_mail = billing_mail
        # job DM: the trial is 14 days from the day WhatsApp is connected; the provider is told the day the trial ends once it is known
        self._billing_clocks = billing_clocks
        # job DM: the reminder e-mails to a workspace still waiting for WhatsApp (fake sender)
        self._billing_pending_mail = billing_pending_mail
        # job RESEND: the reminders on day 11 and day 13 of the trial
        self._billing_trial_mail = billing_trial_mail
        self._number_notice_mail = number_notice_mail
        self._receipt_mail = receipt_mail
        # job DQ (DPDP): the e-mails of the public privacy doors, the lapse warnings and erasures, the purge of old logs
        self._dpdp_jobs = dpdp_jobs
        # job DR A3: new leads for the standing rules, the calls that are due (fake dialer only), the hand-off reminders
        self._outreach = outreach
        self._return_calls = return_calls   # HUNG_UP_AUTO_CALL: the API calls back, once, people who hung up (app/telephony/return_calls.py)
        self._task_calls = task_calls   # "Call people": the API starts the next calls of the approved lists (app/tasks/worker_calls.py)
        self._phone_numbers = phone_numbers   # gives back the numbers of closed workspaces (app/phone_numbers)
        # job DS part E2: the 80 and 100 percent alerts (e-mail and a FAKE WhatsApp message to the owner) and the close of a period (one overage invoice); only while the platform's billing switch is on
        self._usage_alerts = usage_alerts
        self._kyc_refresh = kyc_refresh   # KYC_PER_CLIENT: businesses VoiceLink has approved since the last tick are marked verified (their number goes live)
        self._voicelink_supply = voicelink_supply   # VOICELINK_RENEWALS / VOICELINK_CHANNEL_SUPPLY (app/voicelink_supply.py): renewal alerts and channel supply, both off by default
        self._number_stock = number_stock   # NUMBER_RENEWAL: the "Tell me when mobile numbers are available" mail (app/numbers/stock_poll)
        self._number_rent = number_rent   # NUMBER_RENT: the monthly rent of a phone number (app/number_rent)
        self._number_finisher = number_finisher   # NUMBER_FINISHER: carries a bought number that did not finish its set-up to the end (app/numbers/finisher)
        self._extra_lines = extra_lines   # EXTRA_LINES: the monthly pass of the extra lines (app/extra_lines): renew, grace, pause, end
        self._call_reconcile = call_reconcile   # BILLING_CHARGE_CALLS: charges answered calls that ended without a charge row (app/billing/call_charge.py)
        # admin console (14 Nov 2026): the e-mail to the owner at 80 percent of a Google Maps free monthly cap
        self._google_alerts = google_alerts
        self._support_ask_mail = support_ask_mail   # SUPPORT_ASK_EMAIL: the Owner is told once when support asks to look
        self._staff_notices = staff_notices   # STAFF_NOTICES: the count-only e-mail to the staff owner(s) when a ticket arrives or is close to its answer-by time
        self._welcome_mail = welcome_mail   # WELCOME_MAIL: the founder welcome mail, once per person after the account setup (count-only logs)
        # job DY: the assistant's automatic answers to customers' WhatsApp messages (workspaces whose Owner switched it on); runs BEFORE the dispatch so an answer goes in the same tick
        self._auto_reply = auto_reply
        self._visit_words = visit_words   # RESCHEDULE / CANCEL after our own visit message, whatever the business's reply switches are
        # the "assistant is away" reply (migration 20261231997901): for a workspace whose Owner switched it on, a saved text to a customer nothing will answer by itself; after the automatic reply, before the dispatch
        self._away_reply = away_reply
        # owner decision 31 Oct 2026: the AI lead reader fills the profile of a new WhatsApp lead (and of one whose key fields are still empty), low confidence; the database decides who may be read
        self._lead_reader = lead_reader
        # Lead Finder (ADR 0119): Google Maps fields other than place_id are kept at most 30 days
        self._places_expiry = places_expiry
        # plans and questions made in a conversation and never answered are cancelled after 30 minutes
        self._plan_expiry = plan_expiry
        self._orphan_calls = orphan_calls
        self._number_purge = number_purge
        # owner decision 9 Nov 2026: the morning stand-up (text only, real numbers, made once a day at each business's opening time)
        self._standups = standups
        # appointment booking slice 4: our appointments to the Owner's Google Calendar, its busy times back, the push channel (None: not configured)
        self._google_calendar = google_calendar
        # Outlook / Microsoft 365: appointments out as events, busy times back (None unless CALENDAR_IN=on and the Microsoft app is registered)
        self._outlook = outlook
        # owner decision 19 Nov 2026: Plivo's balance read once a day (None unless PLIVO_BALANCE_CHECK is on); a Needs-you item and a WhatsApp message to the owner's own number when it is low
        self._plivo_balance = plivo_balance
        # planner 20 Nov 2026: the WhatsApp platform token's expiry read from Meta once a day (None unless TOKEN_EXPIRY_CHECK is on)
        self._token_expiry = token_expiry
        # planner 20 Nov 2026: WhatsApp's decision on our templates read every few minutes (None unless TEMPLATE_SYNC is on)
        self._template_sync = template_sync
        self._customer_photos = customer_photos
        # connectors plan C1 item 2: outbound webhooks (None unless WEBHOOKS_OUT=on and the secret store exists)
        self._webhooks = webhooks
        # connectors plan C1 item 5: IndiaMART leads pulled for businesses with their own key (None unless INDIAMART_PULL=on and the secret store exists)
        self._indiamart_pull = indiamart_pull
        # results into a business's own CRM or sheet (None unless CRM_PUSH=on and the secret store exists)
        self._crm_push = crm_push
        # new leads brought in from a business's CRM (None unless CRM_PUSH=on, CRM_PULL=on and the secret store exists)
        self._crm_pull = crm_pull
        # commerce-notify section C: Slack, Telegram and Teams messages (None unless NOTIFY_OUT=on and the secret store exists)
        self._notify = notify
        # commerce-notify section B: abandoned-cart call-backs and the old-row clean-up (None unless COMMERCE=on and the secret store exists)
        self._commerce = commerce
        # Connect with Facebook (None unless META_LEADS_CONNECT is on): announced leads still to be fetched, tokens still to be deleted
        self._meta_leads = meta_leads
        # recurring reminders (None unless RECURRING_REMINDERS is on): the campaign of each due date that has come up is made BEFORE the campaign steps of the tick run
        self._recurring = recurring
        self._visit_confirm = visit_confirm   # VISIT_CONFIRM_WHATSAPP: every booking gets its WhatsApp confirmation (app/scheduler/tick.py); off: only the assistant's, as before

    def tick_once(self) -> TickResult | None:
        """One tick. Never raises: a failed tick is logged (by class name only) and answered with None."""
        try:
            token = self._session.token()
            self._visit_words_pass(token)   # first: what it answers, the usual reply leaves alone
            self._auto_reply_pass(token)
            self._away_reply_pass(token)
            self._lead_reader_pass(token)
            self._recurring_pass(token)
            result = run_tick(
                self._repository,
                self._adapter,
                token,
                interval_seconds=self.interval_seconds,
                sign_media=self._sign_media,
                voice=self._voice.clip_for if self._voice is not None else None,
                do_not_contact=self._do_not_contact,
                visit_confirm=self._visit_confirm,
            )
            self._privacy_housekeeping(token)
            if self._places_expiry is not None:
                self._places_expiry.run_if_due(token)
            if self._plan_expiry is not None:
                self._plan_expiry.run_if_due(token)
            if self._orphan_calls is not None:
                self._orphan_calls.run(token)   # every tick: the live-calls bar never shows a call nobody is on
            if self._number_purge is not None:
                self._number_purge.run(token)   # once an hour: no caller's number is kept past 14 days
            self._standup_pass(token)
            self._push_to_the_team(token)
            self._lead_sheet_sync(token)
            self._billing_reminders(token)
            self._receipts(token)
            self._billing_trial_clocks(token)
            self._dpdp(token)
            self._meta_leads_pass(token)   # before the outreach step: a lead fetched now is followed up in this tick
            self._outreach_pass(token)
            self._task_calls_pass(token)
            self._return_calls_pass(token)
            self._closed_lines_pass(token)
            self._usage_alerts_pass(token)
            self._call_reconcile_pass(token)
            self._extra_lines_pass(token)
            self._number_rent_pass(token)
            self._number_finisher_pass(token)
            self._number_stock_pass(token)
            self._voicelink_supply_pass(token)
            self._kyc_refresh_pass(token)
            self._google_alerts_pass(token)
            self._staff_notices_pass(token)
            self._support_ask_pass(token)
            self._welcome_mail_pass(token)
            self._plivo_balance_pass(token)
            self._token_expiry_pass(token)
            self._template_sync_pass(token)
            self._customer_photos_pass(token)
            self._google_calendar_pass(token)
            self._outlook_pass(token)
            self._webhooks_pass(token)
            self._indiamart_pass(token)
            self._crm_push_pass(token)
            self._crm_pull_pass(token)
            self._commerce_pass(token)
            self._notify_pass(token)
            return result
        except TokenRejected:
            logger.error("scheduler: the data layer refused the token; signing in again")
            self._session.invalidate()
        except SignInError as exc:
            logger.error("scheduler: %s", exc)
        except Exception as exc:  # a crashed tick must not stop the next one
            logger.error("scheduler tick crashed: %s", exc.__class__.__name__)
            sentry_capture(exc)   # job DP part 6: a no-op unless SENTRY_DSN is set; class name and stack only
        return None

    def _privacy_housekeeping(self, token: str) -> None:
        """Job BN: deletions whose cooling-off ended, expired export files, the retention clean-up. Independent of the outbox switches; a failure here never fails the tick (a refused token does, so we sign in again)."""
        if self._housekeeping is None:
            return
        try:
            self._housekeeping.run_if_due(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("privacy housekeeping crashed: %s", exc.__class__.__name__)

    def _standup_pass(self, token: str) -> None:
        """The morning stand-up of each workspace whose opening time has passed (text only). A failure here never fails the tick (a refused token does, so we sign in again)."""
        if self._standups is None:
            return
        try:
            self._standups.run(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("stand-up pass crashed: %s", exc.__class__.__name__)

    def _push_to_the_team(self, token: str) -> None:
        """Job BY: tell opted-in members what newly waits for them (web-push; off unless VAPID keys are set). Independent of the outbox switches; a failure here never fails the tick."""
        if self._push is None:
            return
        try:
            self._push.run(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("push pass crashed: %s", exc.__class__.__name__)

    def _lead_sheet_sync(self, token: str) -> None:
        """Job DR / A2: pull the Google Sheets of leads that are due. A failure here never fails the tick (a refused token does)."""
        if self._lead_sheets is None:
            return
        try:
            self._lead_sheets.run(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("lead sheet sync crashed: %s", exc.__class__.__name__)

    def _receipts(self, token: str) -> None:
        if self._receipt_mail is None:
            return
        try:
            self._receipt_mail.run(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("receipt e-mails crashed: %s", exc.__class__.__name__)

    def _billing_reminders(self, token: str) -> None:
        if self._billing_mail is None:
            return
        try:
            self._billing_mail.run(token)
            if self._billing_pending_mail is not None:
                self._billing_pending_mail.run(token)
            if self._billing_trial_mail is not None:
                self._billing_trial_mail.run(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("billing reminders crashed: %s", exc.__class__.__name__)
        if self._number_notice_mail is not None:   # number renewal notices (31 Dec 2026): nothing is due while rent is off (the database says so)
            try:
                self._number_notice_mail.run(token)
            except TokenRejected:
                raise
            except Exception as exc:
                logger.error("number notices crashed: %s", exc.__class__.__name__)

    def _dpdp(self, token: str) -> None:
        if self._dpdp_jobs is None:
            return
        try:
            self._dpdp_jobs.run(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("dpdp jobs crashed: %s", exc.__class__.__name__)

    def _meta_leads_pass(self, token: str) -> None:
        """Facebook leads that are due are fetched, and its tokens that must go are deleted (app/lead_sources/meta_connect.py). A failure here never fails the tick (a refused token does, so we sign in again)."""
        if self._meta_leads is None:
            return
        try:
            self._meta_leads.run(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("facebook leads pass crashed: %s", exc.__class__.__name__)

    def _outreach_pass(self, token: str) -> None:
        if self._outreach is None:
            return
        try:
            self._outreach.run(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("outreach pass crashed: %s", exc.__class__.__name__)

    def _task_calls_pass(self, token: str) -> None:
        if self._task_calls is None:
            return
        try:
            self._task_calls.run(token)
        except Exception as exc:
            logger.error("task calls pass crashed: %s", exc.__class__.__name__)

    def _return_calls_pass(self, token: str) -> None:
        if self._return_calls is None:
            return
        try:
            self._return_calls.run(token)
        except Exception as exc:
            logger.error("return calls pass crashed: %s", exc.__class__.__name__)

    def _closed_lines_pass(self, token: str) -> None:
        if self._phone_numbers is None:
            return
        try:
            done = self._phone_numbers.release_closed(token)
            if done["released"] or done["failed"]:
                logger.info("closed lines: %s released, %s waiting for the next tick", done["released"], done["failed"])
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("closed lines pass crashed: %s", exc.__class__.__name__)

    def _visit_words_pass(self, token: str) -> None:
        if self._visit_words is None:
            return
        try:
            self._visit_words.run(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("visit-words pass crashed: %s", exc.__class__.__name__)

    def _auto_reply_pass(self, token: str) -> None:
        if self._auto_reply is None:
            return
        try:
            self._auto_reply.run(token)
        except TokenRejected:
            raise
        except Exception as exc:   # a failed pass never fails the tick: the dispatch of what is already queued must still happen
            logger.error("auto-reply pass crashed: %s", exc.__class__.__name__)

    def _recurring_pass(self, token: str) -> None:
        if self._recurring is None:
            return
        try:
            self._recurring.run(token)
        except TokenRejected:
            raise
        except Exception as exc:   # a failed pass never fails the tick: what is already planned must still go out
            logger.error("recurring reminders pass crashed: %s", exc.__class__.__name__)

    def _away_reply_pass(self, token: str) -> None:
        if self._away_reply is None:
            return
        try:
            self._away_reply.run(token)
        except TokenRejected:
            raise
        except Exception as exc:   # a failed pass never fails the tick
            logger.error("away-reply pass crashed: %s", exc.__class__.__name__)

    def _lead_reader_pass(self, token: str) -> None:
        if self._lead_reader is None:
            return
        try:
            self._lead_reader.run(token)
        except TokenRejected:
            raise
        except Exception as exc:   # a failed pass never fails the tick
            logger.error("lead reader pass crashed: %s", exc.__class__.__name__)

    def _commerce_pass(self, token: str) -> None:
        """Shopify checkouts whose wait is over become a call-back lead (app/commerce/wiring.py). A failure here never fails the tick (a refused token does, so we sign in again)."""
        if self._commerce is None:
            return
        try:
            self._commerce.run(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("commerce pass crashed: %s", exc.__class__.__name__)

    def _webhooks_pass(self, token: str) -> None:
        """Outbound webhooks: the due deliveries are sent and recorded (app/webhooks_out/runner.py). A failure here never fails the tick (a refused token does, so we sign in again)."""
        if self._webhooks is None:
            return
        try:
            self._webhooks.run(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("webhooks pass crashed: %s", exc.__class__.__name__)

    def _indiamart_pass(self, token: str) -> None:
        """IndiaMART leads for the businesses with their own key (app/lead_sources/indiamart_pull.py). The database says who is due, so most ticks do nothing. A failure here never fails the tick (a refused token does, so we sign in again)."""
        if self._indiamart_pull is None:
            return
        try:
            self._indiamart_pull.run(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("indiamart pass crashed: %s", exc.__class__.__name__)

    def _crm_push_pass(self, token: str) -> None:
        """Results into the business's own CRM or sheet: the due pushes are sent and recorded (app/crm_push/runner.py). A failure here never fails the tick (a refused token does, so we sign in again)."""
        if self._crm_push is None:
            return
        try:
            self._crm_push.run(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("crm push pass crashed: %s", exc.__class__.__name__)

    def _crm_pull_pass(self, token: str) -> None:
        """New leads from a business's own CRM ('Also bring new leads from Zoho'; app/crm_push/puller.py): no consent, no proof. A failure here never fails the tick (a refused token does)."""
        if self._crm_pull is None:
            return
        try:
            self._crm_pull.run(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("crm pull pass crashed: %s", exc.__class__.__name__)

    def _notify_pass(self, token: str) -> None:
        """Notifications out: the due messages are sent and recorded (app/notify_out/runner.py). A failure here never fails the tick (a refused token does, so we sign in again)."""
        if self._notify is None:
            return
        try:
            self._notify.run(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("notify pass crashed: %s", exc.__class__.__name__)

    def _google_calendar_pass(self, token: str) -> None:
        """Appointments to Google Calendar and busy times back (app/google_calendar/sync.py). A failure here never fails the tick (a refused token does, so we sign in again)."""
        if self._google_calendar is None:
            return
        try:
            self._google_calendar.run(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("google calendar pass crashed: %s", exc.__class__.__name__)

    def _outlook_pass(self, token: str) -> None:
        """Appointments to Outlook and busy times back (app/calendar_in/sync.py). A failure here never fails the tick (a refused token does, so we sign in again)."""
        if self._outlook is None:
            return
        try:
            self._outlook.run(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("outlook pass crashed: %s", exc.__class__.__name__)

    def _plivo_balance_pass(self, token: str) -> None:
        """The daily Plivo balance check (app/ops/plivo_balance.py). The database says whether a read is due, so most ticks do nothing. A failure here never fails the tick (a refused token does, so we sign in again)."""
        if self._plivo_balance is None:
            return
        try:
            self._plivo_balance.run(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("plivo balance check crashed: %s", exc.__class__.__name__)

    def _customer_photos_pass(self, token: str) -> None:
        """The photos customers sent: files to remove (always), then the ones to fetch (CUSTOMER_PHOTOS)."""
        if self._customer_photos is None:
            return
        try:
            self._customer_photos.run(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("customer photos: the pass failed (%s)", exc.__class__.__name__)

    def _template_sync_pass(self, token: str) -> None:
        """WhatsApp's decision on the submitted templates (app/whatsapp/status_sync.py). A failure here never fails the tick (a refused token does, so we sign in again)."""
        if self._template_sync is None:
            return
        try:
            self._template_sync.run(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("template sync crashed: %s", exc.__class__.__name__)

    def _token_expiry_pass(self, token: str) -> None:
        """The daily read of the WhatsApp platform token's expiry (app/ops/token_expiry.py). A failure here never fails the tick (a refused token does, so we sign in again)."""
        if self._token_expiry is None:
            return
        try:
            self._token_expiry.run(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("token expiry check crashed: %s", exc.__class__.__name__)

    def _usage_alerts_pass(self, token: str) -> None:
        if self._usage_alerts is None:
            return
        try:
            self._usage_alerts.run(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("usage alerts crashed: %s", exc.__class__.__name__)

    def _call_reconcile_pass(self, token: str) -> None:
        if self._call_reconcile is None:
            return
        try:
            self._call_reconcile(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("call charge reconcile crashed: %s", exc.__class__.__name__)

    def _extra_lines_pass(self, token: str) -> None:
        if self._extra_lines is None:
            return
        try:
            self._extra_lines(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("extra lines pass crashed: %s", exc.__class__.__name__)

    def _number_stock_pass(self, token: str) -> None:
        if self._number_stock is None:
            return
        try:
            self._number_stock.run(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("number stock pass crashed: %s", exc.__class__.__name__)

    def _voicelink_supply_pass(self, token: str) -> None:
        if self._voicelink_supply is None:
            return
        try:
            self._voicelink_supply(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("voicelink supply pass crashed: %s", exc.__class__.__name__)

    def _number_rent_pass(self, token: str) -> None:
        if self._number_rent is None:
            return
        try:
            self._number_rent(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("number rent pass crashed: %s", exc.__class__.__name__)

    def _number_finisher_pass(self, token: str) -> None:
        if self._number_finisher is None:
            return
        try:
            self._number_finisher(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("number finisher pass crashed: %s", exc.__class__.__name__)

    def _kyc_refresh_pass(self, token: str) -> None:
        if self._kyc_refresh is None:
            return
        try:
            self._kyc_refresh(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("kyc refresh crashed: %s", exc.__class__.__name__)

    def _google_alerts_pass(self, token: str) -> None:
        if self._google_alerts is None:
            return
        try:
            self._google_alerts.run(token)
            self._google_alerts.purge_unparsed(token)   # the same tick: unparsed lead e-mails lose their words after 14 days
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("google cap alerts crashed: %s", exc.__class__.__name__)

    def _support_ask_pass(self, token: str) -> None:
        if self._support_ask_mail is None:
            return
        try:
            self._support_ask_mail.run(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("support ask e-mails crashed: %s", exc.__class__.__name__)

    def _staff_notices_pass(self, token: str) -> None:
        if self._staff_notices is None:
            return
        try:
            self._staff_notices.run(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("staff notices crashed: %s", exc.__class__.__name__)

    def _welcome_mail_pass(self, token: str) -> None:
        if self._welcome_mail is None:
            return
        try:
            self._welcome_mail.run(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("welcome mail crashed: %s", exc.__class__.__name__)

    def _billing_trial_clocks(self, token: str) -> None:
        if self._billing_clocks is None:
            return
        try:
            self._billing_clocks.sync_trial_clocks(token)
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("billing trial clocks crashed: %s", exc.__class__.__name__)

    def run_forever(self, stop: threading.Event) -> None:
        """Tick, then wait for the next deadline (not `interval` after the tick ended: a slow tick does not push the schedule back). Returns when `stop` is set."""
        deadline = self._monotonic()
        while not stop.is_set():
            self.tick_once()
            deadline += self.interval_seconds
            wait = deadline - self._monotonic()
            if (
                wait < 0
            ):  # the tick overran its slot: start the next one now and keep going from here
                deadline = self._monotonic()
                wait = 0
            stop.wait(wait)


def _kyc_refresh_for(settings: Settings, config: Any) -> Callable[[str], int] | None:
    """KYC_PER_CLIENT: the worker asks VoiceLink about the businesses still waiting (needs the VoiceLink login and KYC_RETURN_URL, like the API)."""
    from app.business_kyc.wiring import build_business_kyc

    service = build_business_kyc(settings, config.rest_url, config.anon_key)
    if service is None:
        return None
    rpc = RpcClient(config.rest_url, config.anon_key)
    return lambda token: service.refresh_pending(token, rpc)


def _billing_sender(settings: Settings, blocked: Callable[[str], bool] | None = None) -> EmailSender:
    try:
        key = settings.resend_api_key.get_secret_value() if settings.resend_api_key is not None else None
        return build_sender(settings.billing_email_sender, key, settings.mail_from, settings.mail_reply_to, blocked=blocked)
    except ValueError as exc:
        raise ConfigurationError(str(exc)) from None


def _billing_provider(settings: Settings) -> BillingProvider:
    try:
        return build_provider(settings.billing_provider)
    except ValueError as exc:
        raise ConfigurationError(str(exc)) from None


def build_worker(settings: Settings) -> Worker:
    """Wire the worker from settings, or raise ConfigurationError (the process then refuses to start)."""
    problems: list[str] = []
    if not settings.scheduler_email:
        problems.append("SCHEDULER_EMAIL is required (the scheduler's registered account)")
    if settings.scheduler_password is None or not settings.scheduler_password.get_secret_value():
        problems.append("SCHEDULER_PASSWORD is required")
    if not MIN_INTERVAL <= settings.scheduler_interval_seconds <= MAX_INTERVAL:
        problems.append("SCHEDULER_INTERVAL_SECONDS must be between 5 and 3600")
    if problems:
        raise ConfigurationError("invalid scheduler configuration: " + "; ".join(problems))
    config = build_auth_config(settings)
    try:
        adapter = build_adapter(settings.outbox_adapter, settings)
    except ValueError as exc:
        raise ConfigurationError(str(exc)) from None
    assert settings.scheduler_email is not None and settings.scheduler_password is not None  # noqa: S101
    session = PrincipalSession(
        f"{config.supabase_url}/auth/v1",
        config.anon_key,
        settings.scheduler_email,
        settings.scheduler_password.get_secret_value(),
        client=httpx.Client(timeout=httpx.Timeout(10.0, connect=5.0)),
    )
    from app.signup_bounces.block import for_worker

    hmac_key = settings.suppression_hmac_key
    secret_key = hmac_key.get_secret_value().encode() if hmac_key else None
    block_check = for_worker(settings.signup_bounces, secret_key, config.rest_url, config.anon_key, session.token)   # SIGNUP_BOUNCES
    adapter = metered(adapter, PostgrestUsageRecorder(RpcClient(config.rest_url, config.anon_key, timeout=USAGE_TIMEOUT_S), session))   # each WhatsApp send Meta accepted is a line of the provider usage ledger
    reply_usage = PostgrestUsageRecorder(RpcClient(config.rest_url, config.anon_key, timeout=USAGE_TIMEOUT_S), session)   # the tokens of the automatic replies; its own recorder: a refused line here does not silence the one above
    storage = HttpStorageClient(f"{config.supabase_url}/storage/v1", config.anon_key)
    vapid = build_vapid(settings)
    repository = PostgrestSchedulerRepository(config.rest_url, config.anon_key)
    lead_sources = build_lead_sources(settings, config.rest_url, f"{config.supabase_url}/auth/v1", config.anon_key, build_key_ring(settings))
    # Connect with Facebook (META_LEADS_CONNECT): the worker reads leads, so it needs the app id and secret and the secret store, not the sign-in settings
    lead_sources.attach_meta_leads(build_meta_leads(settings, config.rest_url, f"{config.supabase_url}/auth/v1", config.anon_key, for_api=False))
    return Worker(
        repository,
        adapter,
        session,
        do_not_contact=exit_check(PostgrestSuppressionRepository(config.rest_url, config.anon_key), build_key_ring(settings)),
        interval_seconds=settings.scheduler_interval_seconds,
        visit_confirm=settings.visit_confirm_whatsapp,
        billing_mail=BillingReminders(PostgrestBillingMailRepository(config.rest_url, config.anon_key), _billing_sender(settings, block_check)),
        billing_pending_mail=PendingReminders(PostgrestBillingMailRepository(config.rest_url, config.anon_key), _billing_sender(settings, block_check)),
        billing_trial_mail=TrialReminders(PostgrestBillingMailRepository(config.rest_url, config.anon_key), _billing_sender(settings, block_check)),
        number_notice_mail=NumberNotices(PostgrestNumberNoticeRepository(config.rest_url, config.anon_key), _billing_sender(settings, block_check)),
        receipt_mail=ReceiptMails(PostgrestBillingMailRepository(config.rest_url, config.anon_key), _billing_sender(settings, block_check), settings.public_web_base_url, support_email=settings.mail_reply_to) if settings.receipt_email else None,
        billing_clocks=BillingService(PostgrestBillingRepository(config.rest_url, config.anon_key), _billing_provider(settings)),
        dpdp_jobs=build_dpdp_jobs(settings, config.rest_url, config.anon_key, _billing_sender(settings, block_check)),
        outreach=build_outreach_runner(settings, config.rest_url, config.anon_key),
        task_calls=build_task_calls_pass(settings),
        return_calls=build_return_calls_pass(settings),
        phone_numbers=build_phone_numbers(settings, config.rest_url, config.anon_key, build_workspace_secrets(settings, config.rest_url, config.anon_key)),
        auto_reply=build_auto_reply(settings, config.rest_url, config.anon_key, reply_usage),
        visit_words=build_visit_words(settings, config.rest_url, config.anon_key),
        away_reply=AwayReplyRunner(PostgrestAwayReplyRepository(config.rest_url, config.anon_key)),
        lead_reader=build_lead_reader(settings, config.rest_url, config.anon_key),
        places_expiry=PlacesExpiry.over_rpc(config.rest_url, config.anon_key),
        plan_expiry=ConversationPlanExpiry.over_rpc(config.rest_url, config.anon_key),
        orphan_calls=OrphanCalls.over_rpc(config.rest_url, config.anon_key, int(settings.telephony_max_call_s)),
        number_purge=NumberPurge.over_rpc(config.rest_url, config.anon_key),
        standups=StandupRunner(PostgrestAiTeamRepository(config.rest_url, config.anon_key)),
        google_calendar=build_google_calendar_sync(settings, config.rest_url, config.anon_key),
        outlook=build_outlook_sync(settings, config.rest_url, config.anon_key),
        plivo_balance=build_plivo_balance(settings, config.rest_url, config.anon_key, adapter),
        token_expiry=build_token_expiry(settings, config.rest_url, config.anon_key),
        template_sync=build_template_sync(settings, config.rest_url, config.anon_key),
        customer_photos=build_customer_photos(settings, config.rest_url, config.anon_key, photo_storage(f"{config.supabase_url}/storage/v1", config.anon_key)),
        webhooks=build_webhook_runner(settings, config.rest_url, config.anon_key),
        crm_push=build_crm_push_runner(settings, config.rest_url, config.anon_key),
        crm_pull=build_crm_pull_runner(settings, config.rest_url, config.anon_key),
        notify=build_notify_runner(settings, config.rest_url, config.anon_key),
        commerce=build_commerce_runner(settings, config.rest_url, f"{config.supabase_url}/auth/v1", config.anon_key, lead_sources),
        kyc_refresh=_kyc_refresh_for(settings, config),
        usage_alerts=UsageAlerts(PostgrestBillingRepository(config.rest_url, config.anon_key), _billing_sender(settings, block_check), None),
        call_reconcile=(lambda tok: CallCharger(RpcClient(config.rest_url, config.anon_key), lambda: tok).reconcile()) if settings.billing_charge_calls else None,
        extra_lines=build_extra_lines_pass(settings, config.rest_url, config.anon_key),
        number_rent=build_number_rent_pass(settings, config.rest_url, config.anon_key),
        number_finisher=build_number_finisher(settings, config.rest_url, config.anon_key),
        number_stock=build_stock_poll(settings, config.rest_url, config.anon_key, _billing_sender(settings, block_check)),
        voicelink_supply=build_voicelink_supply(settings, config.rest_url, config.anon_key, _billing_sender(settings, block_check)),
        google_alerts=GoogleCapAlerts(RpcClient(config.rest_url, config.anon_key), _billing_sender(settings, block_check)),
        support_ask_mail=SupportAskMails(PostgrestSupportAskRepository(config.rest_url, config.anon_key), _billing_sender(settings, block_check), settings.public_web_base_url) if settings.support_ask_email else None,
        staff_notices=StaffNotices(RpcClient(config.rest_url, config.anon_key), _billing_sender(settings, block_check)) if settings.staff_notices else None,
        welcome_mail=WelcomeMail(RpcClient(config.rest_url, config.anon_key), _billing_sender(settings, block_check)) if settings.welcome_mail else None,
        storage=storage,
        housekeeping=Housekeeping(PostgrestPrivacyRepository(config.rest_url, config.anon_key), storage),
        push=PushRunner(PostgrestNotificationsRepository(config.rest_url, config.anon_key), WebPushSender(vapid)) if vapid is not None else None,
        lead_sheets=SheetSync(lead_sources),
        indiamart_pull=build_indiamart_puller(settings, config.rest_url, config.anon_key, lead_sources),
        voice=VoiceNotes(repository, *build_note_voice(settings)),
        meta_leads=lead_sources.meta_leads,
        recurring=RecurringRunner(RpcClient(config.rest_url, config.anon_key)) if settings.recurring_reminders else None,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.scheduler.worker", description=__doc__)
    parser.add_argument("--once", action="store_true", help="run one tick and exit")
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)  # its request lines are noise here
    try:
        settings = Settings()
        # LOG_FORMAT=json (production and staging): one JSON line with a `severity`, like the API. A plain text line has none in Cloud Logging, so the alert "Worker errors" (severity>=ERROR) never saw a worker's ERROR line
        install_logging(settings.log_format)
        init_sentry(
            settings.sentry_dsn.get_secret_value() if settings.sentry_dsn is not None else None,
            environment=settings.sentry_environment or settings.api_env,
            release=settings.sentry_release or "worker",
        )
        worker = build_worker(settings)
    except ConfigurationError as exc:
        print(f"scheduler: {exc}", file=sys.stderr)  # noqa: T201
        return 2
    if args.once:
        return 0 if worker.tick_once() is not None else 1
    stop = threading.Event()

    def _stop(_signum: int, _frame: object) -> None:
        stop.set()

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)
    logger.info("scheduler started: one tick every %d seconds", worker.interval_seconds)
    worker.run_forever(stop)
    logger.info("scheduler stopped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
