import asyncio
import hashlib
import logging
import secrets
import uuid
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app import spend_limits
from app.activity.repository import PostgrestActivityRepository
from app.activity.routes import router as activity_log_router
from app.admin.console_accounts import router as admin_console_accounts_router
from app.admin.console_defaults import router as admin_defaults_router
from app.admin.console_more import router as admin_console_more_router
from app.admin.console_numbers import build_console_numbers
from app.admin.console_numbers import router as admin_console_numbers_router
from app.admin.console_pack import router as admin_pack_router
from app.admin.console_pauses import router as admin_pauses_router
from app.admin.console_platform import router as admin_platform_router
from app.admin.console_profile import router as admin_profile_router
from app.admin.console_staff import router as admin_console_staff_router
from app.admin.console_stop import router as admin_console_stop_router
from app.admin.plus import AdminPlusRepository, AdminPlusService
from app.admin.plus import api_flags as admin_api_flags
from app.admin.plus import router as admin_plus_router
from app.admin.routes import router as admin_router
from app.admin.routes import tenant_router as admin_tenant_router
from app.admin.service import AdminService, PostgrestAdminRepository
from app.admin_numbers.routes import router as admin_numbers_router
from app.admin_outbound.routes import router as admin_outbound_router
from app.agent_runs import pause
from app.agent_runs import repository as runs_repo
from app.agent_runs.repository import PostgrestAgentRunsRepository
from app.agent_runs.routes import router as agent_runs_router
from app.agent_runs.wiring import build_agents_runtime
from app.ai_team.repository import PostgrestAiTeamRepository
from app.ai_team.routes import router as ai_team_router
from app.assistant.routes import router as assistant_router
from app.assistant_activity.routes import router as activity_router
from app.assistant_context.repository import PostgrestContextRepository
from app.assistant_context.routes import router as assistant_context_router
from app.assistant_context.service import ContextService
from app.assistant_context.setup_routes import router as assistant_setup_router
from app.assistant_knows.repository import PostgrestKnowsRepository
from app.assistant_knows.routes import router as assistant_knows_router
from app.assistant_settings.repository import PostgrestAssistantSettingsRepository
from app.assistant_settings.routes import router as assistant_settings_router
from app.assistant_settings.service import AssistantSettingsService
from app.assistant_status.routes import router as assistant_status_router
from app.assistant_status.service import AssistantStatusService, PostgrestStatusRepository
from app.assistant_tools.routes import router as assistant_tools_router
from app.assistant_work.enabled import parse_tenants
from app.assistant_work.extract import FileReader, LocalTools
from app.assistant_work.routes import router as assistant_work_router
from app.assistant_work.store import PostgrestWorkStore
from app.auth import lookup_cache
from app.auth.deps import Runtime
from app.auth.jwt import TokenVerifier
from app.autoreply.repository import PostgrestAutoReplySwitch
from app.autoreply.routes import router as auto_reply_router
from app.awayreply.repository import PostgrestAwayReplyRepository
from app.awayreply.routes import router as away_reply_router
from app.billing import errors as billing_errors
from app.billing.mail import EmailSender, build_sender
from app.billing.provider import BillingProvider, ClosedBilling, build_provider
from app.billing.repository import PostgrestBillingRepository
from app.billing.routes import plans_router as billing_plans_router
from app.billing.routes import router as billing_router
from app.billing.service import BillingService
from app.billing.webhook import router as billing_webhook_router
from app.bootstrap.routes import router as bootstrap_router
from app.bootstrap.today_summary import router as today_summary_router
from app.browser_voice.free_talk import FreeTalk, PlatformAlarm, PostgrestCountStore
from app.browser_voice.limits import Ledger, Limits
from app.browser_voice.routes import parse_stt_modes
from app.browser_voice.routes import router as browser_voice_router
from app.browser_voice.runtime import BrowserVoice
from app.browser_voice.store import PostgrestUsageStore
from app.business_kyc.routes import router as business_kyc_router
from app.business_kyc.wiring import build_business_kyc
from app.businessprofile.repository import PostgrestBusinessProfileRepository
from app.businessprofile.routes import router as business_profile_router
from app.calendar_in import links as booking_links
from app.calendar_in.routes import member_router as calendar_in_member_router
from app.calendar_in.routes import public_router as calendar_in_public_router
from app.calendar_in.wiring import build_calendar_in
from app.callsettings.repository import PostgrestCallSettingsRepository
from app.callsettings.routes import router as call_settings_router
from app.callsettings.service import CallSettingsService
from app.campaigns import errors as campaign_errors
from app.campaigns.repository import PostgrestCampaignsRepository
from app.campaigns.routes import router as campaigns_router
from app.catalogue import errors as catalogue_errors
from app.catalogue.repository import PostgrestCatalogueRepository
from app.catalogue.routes import prices_router
from app.catalogue.routes import router as catalogue_router
from app.catalogue.storage import HttpStorageClient
from app.categories.repository import CategoryRepository
from app.categories.routes import router as categories_router
from app.commerce import facts as commerce_facts
from app.commerce.routes import public_router as commerce_public_router
from app.commerce.routes import router as commerce_router
from app.commerce.wiring import build_commerce
from app.compliance.routes import admin_router as compliance_admin_router
from app.compliance.routes import router as compliance_router
from app.compliance.service import build_compliance_service
from app.config import AuthConfig, ConfigurationError, Settings, build_auth_config, get_settings
from app.connectors.repository import PostgrestConnectorsRepository
from app.connectors.routes import router as connectors_router
from app.connectors.webhooks import router as webhooks_router
from app.connectors.wiring import build_connectors
from app.connectors_overview.routes import router as connectors_overview_router
from app.conversation import audio_turn, speaker
from app.conversation.engines import real_engine_factory
from app.conversation.fillers import FillerBank
from app.conversation.picker import public_router as voice_samples_router
from app.conversation.picker import router as voice_picker_router
from app.conversation.picker import style_public_router as voice_style_samples_router
from app.conversation.preview import CallVoicePreview
from app.conversation.voices import default_config as voice_catalogue
from app.credits.routes import admin_router as credits_admin_router
from app.credits.routes import router as credits_router
from app.credits.service import CreditsService, PostgrestCreditsRepository
from app.crm import repository as crm_repo
from app.crm.repository import PostgrestCrmRepository
from app.crm.routes import router as crm_router
from app.crm_push.routes import public_router as crm_push_public_router
from app.crm_push.routes import router as crm_push_router
from app.crm_push.wiring import build_crm_push
from app.customfields.errors import CustomFieldLimitError, CustomValueInvalidError
from app.customfields.repository import PostgrestCustomFieldsRepository
from app.customfields.routes import router as custom_fields_router
from app.deliveries import errors as delivery_errors
from app.deliveries.repository import PostgrestDeliveriesRepository
from app.deliveries.routes import router as deliveries_router
from app.developer_api.routes import api_router as developer_api_router
from app.developer_api.routes import router as developer_router
from app.developer_api.v1 import v1_router as developer_v1_router
from app.developer_api.wiring import build_developer_api
from app.dpdp.routes import me_router as dpdp_me_router
from app.dpdp.routes import public_router as dpdp_public_router
from app.dpdp.wiring import build_dpdp
from app.dues import errors as dues_errors
from app.dues.ledger_routes import router as ledger_router
from app.dues.repository import PostgrestDuesRepository
from app.dues.routes import router as dues_router
from app.education import errors as education_errors
from app.education.repository import PostgrestEducationRepository
from app.education.routes import router as education_router
from app.education.school_sending import router as school_sending_router
from app.employees.copy_routes import router as employee_copy_router
from app.employees.lookup import task_employee_lookup
from app.employees.own_routes import router as employee_own_router
from app.employees.question_routes import router as employee_question_router
from app.employees.repository import EmployeeRepository
from app.employees.routes import channels_router
from app.employees.routes import router as employees_router
from app.enhance.routes import router as enhance_router
from app.enquiries import repository as enquiries_repo
from app.enquiries.repository import PostgrestEnquiriesRepository
from app.enquiries.routes import router as enquiries_router
from app.erasure import repository as erasure_repo
from app.erasure.repository import PostgrestErasureRepository
from app.erasure.routes import router as erasure_router
from app.errors import ApiError, error_body, install_error_handlers, mfa_required, request_id_of
from app.evidence.repository import PostgrestEvidenceRepository
from app.evidence.routes import router as evidence_router
from app.extra_lines.routes import router as extra_lines_router
from app.extra_lines.wiring import build_extra_lines
from app.followups import errors as followup_errors
from app.followups.messages import FOLLOWUP_REFUSALS
from app.followups.repository import PostgrestFollowupsRepository
from app.followups.routes import router as followups_router
from app.glance.routes import PostgrestGlance
from app.glance.routes import router as glance_router
from app.google_calendar.routes import member_router as google_calendar_member_router
from app.google_calendar.routes import public_router as google_calendar_public_router
from app.google_calendar.wiring import build_google_calendar
from app.google_contacts.routes import member_router as google_contacts_member_router
from app.google_contacts.routes import public_router as google_contacts_public_router
from app.google_contacts.wiring import build_google_contacts
from app.hardening.admission import PageGuardMiddleware
from app.hardening.compress import CompressResponses
from app.hardening.headers import SecurityHeadersMiddleware
from app.hardening.observe import Metrics, ObserveMiddleware, install_logging
from app.hardening.ops_routes import build_router as build_ops_router
from app.hardening.originlock import OriginLockMiddleware
from app.hardening.ratelimit import RateLimitMiddleware
from app.how_speaks.me_style import MeStyleRepository
from app.how_speaks.me_style import router as me_style_router
from app.how_speaks.routes import router as how_speaks_router
from app.insights.routes import PostgrestInsights
from app.insights.routes import router as insights_router
from app.instant_leads.routes import router as instant_leads_router
from app.instant_leads.wiring import build_instant_leads
from app.integrations import errors as integration_errors
from app.integrations.policy import PolicyVersions
from app.integrations.repository import PostgrestIntegrationsRepository
from app.integrations.routes_accounting import router as accounting_export_router
from app.integrations.routes_calendar import member_router as calendar_member_router
from app.integrations.routes_calendar import public_router as calendar_public_router
from app.integrations.routes_contacts import router as contacts_by_phone_router
from app.integrations.routes_import import router as spreadsheet_import_router
from app.integrations.routes_policy import router as policy_router
from app.jobs.describe_routes import router as jobs_describe_router
from app.jobs.detail_routes import router as job_detail_router
from app.jobs.plan_routes import router as job_plan_router
from app.jobs.routes import ops_router as job_samples_ops_router
from app.jobs.routes import router as jobs_router
from app.jobs.routes import samples_router as job_samples_router
from app.jobs.sell_routes import router as sell_router
from app.jobs.trust_routes import dnc_router as do_not_call_router
from app.jobs.trust_routes import faq_router as job_faq_router
from app.jobs.wiring import build_jobs
from app.knowledge import errors as knowledge_errors
from app.knowledge.repository import PostgrestKnowledgeRepository
from app.knowledge.routes import router as knowledge_router
from app.knowledge.service import KnowledgeService
from app.launch import LaunchFacts, LaunchService
from app.launch import public_router as launch_public_router
from app.launch import router as launch_router
from app.lead_finder import errors as lead_finder_errors
from app.lead_finder.repository import PostgrestLeadFinderRepository
from app.lead_finder.routes import router as lead_finder_router
from app.lead_finder.service import LeadFinderService
from app.lead_profile.repository import PostgrestLeadProfileRepository
from app.lead_profile.routes import router as lead_profile_router
from app.lead_profile.service import LeadProfileService
from app.lead_sources import form_templates
from app.lead_sources.form_template_routes import public_router as form_template_intake_router
from app.lead_sources.form_template_routes import router as form_template_router
from app.lead_sources.instagram_routes import callback_router as instagram_callback_router
from app.lead_sources.instagram_routes import member_router as instagram_member_router
from app.lead_sources.meta_routes import callback_router as meta_leads_callback_router
from app.lead_sources.meta_routes import connect_router as meta_connect_router
from app.lead_sources.meta_routes import member_router as meta_leads_member_router
from app.lead_sources.meta_routes import webhook_router as meta_leads_webhook_router
from app.lead_sources.meta_wiring import build_meta_leads
from app.lead_sources.routes import public_router as lead_intake_router
from app.lead_sources.routes import router as lead_sources_router
from app.lead_sources.wiring import build_lead_sources
from app.leads.repository import PostgrestLeadsRepository
from app.leads.routes import router as leads_router
from app.leadspack.repository import PostgrestPlaybookRepository
from app.leadspack.routes import public_router as lead_templates_router
from app.leadspack.routes import router as lead_playbook_router
from app.leadspack.service import LeadPlaybookService
from app.leadspack.templates import default_templates
from app.leadtools.repository import PostgrestLeadSearchRepository
from app.leadtools.routes import router as leadtools_router
from app.logging_safety import install_log_redaction
from app.marksmessages.repository import PostgrestMarksSendRepository
from app.marksmessages.routes import router as marks_messages_router
from app.marksmessages.sender import FakeGuardianSender
from app.marksmessages.service import MarksSendService
from app.materials import errors as material_errors
from app.materials.repository import PostgrestMaterialsRepository
from app.materials.routes import public_router as materials_public_router
from app.materials.routes import router as materials_router
from app.not_answered.repository import PostgrestNotAnsweredRepository
from app.not_answered.routes import router as not_answered_router
from app.notices.routes import admin_router as notices_admin_router
from app.notices.routes import public_router as notices_public_router
from app.notices.routes import tenant_router as notices_tenant_router
from app.notifications.routes import me_router as notifications_me_router
from app.notifications.routes import router as notifications_router
from app.notifications.wiring import build_notifications
from app.notify_out.routes import router as notify_out_router
from app.notify_out.wiring import build_notify_out
from app.numbers.routes import router as numbers_router
from app.numbers.wiring import build_number_listing, build_numbers
from app.observability.sentry import init_sentry
from app.opening.routes import router as opening_router
from app.ops.usage import build_usage_recorder
from app.orders import errors as order_errors
from app.orders.repository import PostgrestOrdersRepository
from app.orders.routes import router as orders_router
from app.outbox import errors as outbox_errors
from app.outbox.adapter import ChannelAdapter, build_adapter
from app.outbox.repository import PostgrestOutboxRepository
from app.outbox.routes import router as outbox_router
from app.outcomes.repository import PostgrestOutcomesRepository
from app.outcomes.routes import customers_router as outcomes_customers_router
from app.outcomes.routes import router as outcomes_router
from app.outgoing.routes import router as outgoing_router
from app.outreach import errors as outreach_errors
from app.outreach.internal_routes import router as outreach_internal_router
from app.outreach.routes import router as outreach_router
from app.outreach.wiring import build_outreach
from app.ownvoice import repository as own_voice_repo
from app.ownvoice.repository import PostgrestOwnVoiceRepository
from app.ownvoice.routes import router as own_voice_router
from app.ownvoice.service import OwnVoiceService
from app.packs.errors import (
    ExampleAlreadyLoadedError,
    ModuleOffError,
    NotAvailableYetError,
    PackUnavailableError,
)
from app.packs.providers import providers_from_settings
from app.packs.registry import PackRegistry, default_directory
from app.packs.repository import PostgrestPacksRepository
from app.packs.routes import public_router as packs_public_router
from app.packs.routes import router as packs_router
from app.phone_kyc.routes import router as phone_kyc_router
from app.phone_kyc.wiring import build_phone_kyc
from app.phone_numbers.routes import router as phone_numbers_router
from app.phone_numbers.wiring import build_phone_numbers
from app.price_asks.repository import PostgrestPriceAsksRepository
from app.price_asks.routes import router as price_asks_router
from app.pricelists.repository import PostgrestPriceListRepository
from app.pricelists.routes import router as pricelists_router
from app.pricing.routes import public_router as pricing_public_router
from app.pricing.routes import router as pricing_router
from app.pricing.service import PostgrestPricingRepository, PricingService
from app.privacy import errors as privacy_errors
from app.privacy.policy_gate import PolicyGate
from app.privacy.repository import PostgrestPrivacyRepository
from app.privacy.routes import me_router as privacy_me_router
from app.privacy.routes import router as privacy_router
from app.privacy_requests.routes import router as privacy_requests_router
from app.pronunciation.routes import router as pronunciation_router
from app.quotes import errors as quote_errors
from app.quotes.repository import PostgrestQuotesRepository
from app.quotes.routes import router as quotes_router
from app.real_data_door import router as real_data_door_router
from app.recurring.repository import PostgrestRecurringRepository
from app.recurring.routes import router as recurring_router
from app.reports.repository import PostgrestReportsRepository
from app.reports.routes import router as reports_router
from app.rpc_base import RpcClient
from app.scheduler.repository import PostgrestSchedulerRepository
from app.scheduler.routes import router as scheduler_router
from app.search.routes import PostgrestSearch
from app.search.routes import router as search_router
from app.sell_lists.repository import ListRepository
from app.sell_lists.routes import router as sell_lists_router
from app.send_on_request.repository import PostgrestSendOnRequestRepository
from app.send_on_request.routes import router as send_on_request_router
from app.server_calls import server_token_of
from app.setup_flow.routes import router as setup_flow_router
from app.signup.routes import claim_router as signup_claim_router
from app.signup.routes import router as signup_router
from app.signup.sender import FakeSender, NoSender, PhoneCodeSender, WhatsAppCodeSender
from app.signup.service import SignupRepository, SignupService
from app.signup_bounces.block import BlockCheck
from app.signup_bounces.routes import public_router as signup_bounces_public_router
from app.signup_bounces.routes import router as signup_bounces_router
from app.signup_ticket import SignupTicketService
from app.signup_ticket import public_router as signup_ticket_router
from app.sites import errors as site_errors
from app.sites.repository import PostgrestSitesRepository
from app.sites.routes import router as sites_router
from app.speaking.repository import PostgrestSpeakingRepository
from app.speaking.routes import router as speaking_router
from app.speaking.service import SpeakingService
from app.support_requests.help import router as help_tickets_router
from app.support_requests.routes import router as support_requests_router
from app.support_requests.wiring import build_help_tickets, build_support_requests
from app.support_visits.routes import admin_router as support_visits_admin_router
from app.support_visits.routes import tenant_router as support_visits_tenant_router
from app.suppression import service as suppression_service
from app.suppression.repository import PostgrestSuppressionRepository
from app.suppression.routes import router as suppression_router
from app.suppression.wiring import build_key_ring
from app.talk_training.repository import PostgrestTalkTraining
from app.talk_training.routes import router as talk_training_router
from app.tasks import errors as task_errors
from app.tasks.internal_routes import router as tasks_internal_router
from app.tasks.repository import PostgrestTasksRepository
from app.tasks.routes import router as tasks_router
from app.tasks.service import TasksService
from app.team import errors as team_errors
from app.team.repository import PostgrestTeamRepository
from app.team.routes import public_router as team_public_router
from app.team.routes import router as team_router
from app.telephony.background_samples import router as background_samples_router
from app.telephony.cross import RpcCommandStore, run_worker
from app.telephony.inbound_routes import router as phone_inbound_router
from app.telephony.lines_routes import router as phone_lines_router
from app.telephony.live import LiveCalls
from app.telephony.plivo_routes import router as plivo_router
from app.telephony.repository import (
    AlreadyBookedError,
    CallStateError,
    DoNotCallError,
    NoNumberError,
    PostgrestCallsRepository,
    SandboxCallError,
    VisitCancelledError,
)
from app.telephony.return_calls_routes import router as return_calls_router
from app.telephony.routes import router as calls_router
from app.telephony.service import CallsService
from app.telephony.settings import gate_settings
from app.telephony.voicelink_routes import router as voicelink_router
from app.telephony.wiring import (
    build_named_dialer,
    build_phone_inbound,
    build_tasks_dialer,
    call_greeting_lookup,
    call_tone_lookup,
)
from app.tenancy import repository as repo
from app.tenancy.repository import PostgrestTenantRepository
from app.tenancy.routes import router as tenancy_router
from app.timeline.routes import PostgrestTimeline
from app.timeline.routes import router as timeline_router
from app.today.repository import PostgrestTodayRepository
from app.today.routes import router as today_router
from app.turns.routes import router as turns_router
from app.usage_overview.routes import router as usage_overview_router
from app.visit_lists.routes import router as visit_lists_router
from app.visits import errors as visit_errors
from app.visits.repository import PostgrestVisitsRepository
from app.visits.routes import router as visits_router
from app.voice.factory import build_voice
from app.voice.fake import FakeVoiceCloner
from app.voice.routes import router as voice_router
from app.voice.transcribe import router as transcribe_router
from app.voice_notes.repository import PostgrestVoiceNotesRepository
from app.voice_notes.routes import router as voice_notes_router
from app.voicesample.routes import router as voice_sample_router
from app.voicesample.service import VoiceSampleService
from app.wa_providers.routes import router as wa_providers_router
from app.webhooks_out.routes import router as webhooks_out_router
from app.webhooks_out.wiring import build_webhooks_out
from app.websearch.repository import PostgrestResearchUsageRepository
from app.websearch.routes import router as research_router
from app.websearch.wiring import build_research_web
from app.whatsapp.graph import GraphClient
from app.whatsapp.metered import metered
from app.whatsapp.repository import (
    HasBusinessRecordsError,
    KeyNotRecordedError,
    NoNumberToIgnoreError,
    WhatsAppStateError,
)
from app.whatsapp.routes import public_router as whatsapp_public_router
from app.whatsapp.routes import router as whatsapp_router
from app.whatsapp.wiring import build_whatsapp
from app.workspace.business import router as workspace_business_router
from app.workspace.repository import PostgrestWorkspaceRepository
from app.workspace.routes import router as workspace_router
from app.workspace_secrets_wiring import build_workspace_secrets

SERVICE_NAME = "ai-api"
SERVICE_VERSION = "0.1.0"

logger = logging.getLogger("app.main")


class HealthResponse(BaseModel):
    """Mirrors packages/contracts/health.schema.json."""

    status: str
    service: str
    version: str
    environment: str


def _outbox_adapter(settings: Settings) -> ChannelAdapter:
    """The outbox's channel adapter: only the local fake exists; any other name stops us."""
    try:
        return build_adapter(settings.outbox_adapter, settings)
    except ValueError as exc:
        raise ConfigurationError(str(exc)) from None


def _daily_cap(config: AuthConfig) -> Any:
    """The daily allowance of a model-backed helper (migration 991300)."""
    rpc = RpcClient(config.rest_url, config.anon_key)

    def take(token: str, tenant_id: Any, feature: str, limit: int) -> bool:
        args = {"p_tenant_id": str(tenant_id), "p_feature": feature, "p_limit": limit}
        out = rpc.object(token, "daily_cap_take", args)
        return bool(out.get("ok"))

    return take


def _call_commands(settings: Settings, config: AuthConfig, phone: Any, live: LiveCalls) -> Any:
    """Calls across API instances (CALL_COORDINATION); None with one instance."""
    if not settings.call_coordination or phone is None or getattr(phone, "store", None) is None:
        return None
    return RpcCommandStore(
        RpcClient(config.rest_url, config.anon_key),
        phone.store.scheduler_token,
        per_workspace=settings.extra_lines,
    )


def _setup_flow_service(settings: Settings, config: AuthConfig) -> Any:
    """SETUP_FLOW: None unless the switch and EMPLOYEES are on."""
    if not settings.setup_flow or not settings.employees:
        return None
    from app.setup_flow.planner import AnthropicPlanner
    from app.setup_flow.repository import SetupFlowRepository
    from app.setup_flow.service import SetupFlowService

    key = settings.anthropic_api_key.get_secret_value() if settings.anthropic_api_key else ""
    model = settings.auto_reply_model or settings.llm_model or ""
    planner = AnthropicPlanner(key, model) if key and model else None
    return SetupFlowService(SetupFlowRepository(config.rest_url, config.anon_key), planner)


def _outgoing_service(settings: Settings, config: AuthConfig, key_ring: Any) -> Any:
    """EMPLOYEES: the call list of an employee that calls chosen people."""
    if not settings.employees:
        return None
    from app.outgoing.repository import OutgoingRepository
    from app.outgoing.service import OutgoingService

    repo = OutgoingRepository(config.rest_url, config.anon_key)
    return OutgoingService(repo, key_ring, bool(settings.outbound_real))


def _provider_service(settings: Settings, secrets: Any) -> Any:
    """WA_PROVIDERS: None without the switch or a secrets store."""
    if not settings.wa_providers or secrets is None:
        return None
    from app.connector_vault import ConnectorVault
    from app.wa_providers.service import ProviderService

    flags = (("interakt", settings.wa_provider_interakt), ("aisensy", settings.wa_provider_aisensy))
    on = frozenset(p for p, flag in flags if flag)
    return ProviderService(ConnectorVault(secrets), on)


def _notice_service(config: AuthConfig) -> Any:
    """The notice board: always built (no setting); an empty table shows nothing."""
    from app.notices.service import NoticeService, PostgrestNoticeRepository

    return NoticeService(PostgrestNoticeRepository(config.rest_url, config.anon_key))


def _admin_outbound_service(config: AuthConfig, settings: Settings) -> Any:
    """Staff controls for real outbound calls: always built; the database decides who may.
    The API's own telephony switches are shown beside the pause."""
    from types import SimpleNamespace

    from app.admin_outbound.service import OutboundService, PostgrestOutboundRepository

    switches = SimpleNamespace(
        mode=settings.telephony_mode,
        live_confirmed=settings.telephony_live_confirmed,
        outbound=settings.telephony_outbound,
        outbound_real=settings.outbound_real,
    )
    return OutboundService(PostgrestOutboundRepository(config.rest_url, config.anon_key), switches)
def _privacy_requests_service(config: AuthConfig) -> Any:
    """The staff side of privacy requests: always built (the database decides who may)."""
    from app.privacy_requests.service import PostgrestPrivacyRepository, PrivacyService

    return PrivacyService(PostgrestPrivacyRepository(config.rest_url, config.anon_key))


def _admin_numbers_service(config: AuthConfig, settings: Settings) -> Any:
    """Staff console: telephony stock and expiry dates (VoiceLink is read only with its login)."""
    from app.admin_numbers.service import AdminNumbersService, PostgrestRepository
    from app.ops.plivo_balance import voicelink_in_use
    from app.telephony.voicelink_api import VoicelinkApi

    user = settings.voicelink_username.get_secret_value() if settings.voicelink_username else ""
    secret = settings.voicelink_password.get_secret_value() if settings.voicelink_password else ""
    api = None
    if user and secret:
        api = VoicelinkApi(user, secret, base_url=settings.voicelink_api_base)
    return AdminNumbersService(
        PostgrestRepository(config.rest_url, config.anon_key),
        api,
        low_limit_inr=int(settings.plivo_balance_min_inr),
        wallet_provider="voicelink" if voicelink_in_use(settings) else "plivo",
    )


def _support_visit_service(config: AuthConfig) -> Any:
    """Support visit requests: always built; the database decides who may."""
    from app.support_visits.service import PostgrestVisitRepository, VisitService

    return VisitService(PostgrestVisitRepository(config.rest_url, config.anon_key))


def _bounce_service(settings: Settings, config: AuthConfig) -> Any:
    """SIGNUP_BOUNCES: None unless the switch, both secrets and the scheduler login are set."""
    wh = settings.resend_webhook_secret
    secret = wh.get_secret_value() if wh else ""
    key = settings.suppression_hmac_key
    if not settings.signup_bounces or not secret or key is None:
        return None
    sched_secret = settings.scheduler_password
    sched_password = sched_secret.get_secret_value() if sched_secret is not None else ""
    if not settings.scheduler_email or not sched_password:
        return None   # the receiver writes as the scheduler account: no login, no feature
    from app.scheduler.session import PrincipalSession
    from app.signup_bounces.repository import PostgrestMailEventRepository
    from app.signup_bounces.service import BounceService

    repo = PostgrestMailEventRepository(config.rest_url, config.anon_key)
    session = PrincipalSession(
        f"{config.supabase_url}/auth/v1",
        config.anon_key,
        settings.scheduler_email,
        sched_password,
        client=httpx.Client(timeout=httpx.Timeout(10.0, connect=5.0)),
    )
    return BounceService(repo, key.get_secret_value().encode(), secret, account=session.token)


def lead_finder_is_production(settings: Settings) -> bool:
    """The real production service (not staging, not a developer's machine)."""
    return settings.admin_environment == "production" and not settings.is_development


def lead_finder_mode(settings: Settings) -> str:
    """LEAD_FINDER as the service may use it: `fixture` (invented) is refused in production."""
    if settings.lead_finder == "fixture" and lead_finder_is_production(settings):
        logging.getLogger("app.lead_finder").error(
            "LEAD_FINDER=fixture is refused in production (invented businesses): it is OFF"
        )
        return "off"
    return settings.lead_finder


def _signup_service(
    settings: Settings, config: AuthConfig, billing_webhook: Any = None
) -> SignupService | None:
    """Opening sign-up: None unless SIGNUP_OPEN.

    The phone and code hashes are keyed with the suppression key (refused at start-up without
    it); the fake code echo is refused in production."""
    if not settings.signup_open:
        return None
    key = settings.suppression_hmac_key
    if key is None:
        raise RuntimeError("SIGNUP_OPEN needs SUPPRESSION_HMAC_KEY")
    echo = settings.signup_fake_code_echo
    fake_sender = settings.signup_phone_sender == "fake"
    if echo and (settings.admin_environment == "production" or not fake_sender):
        raise RuntimeError("SIGNUP_FAKE_CODE_ECHO needs a staging API with the fake sender")
    sender: PhoneCodeSender = NoSender()
    if fake_sender:
        sender = FakeSender(echo=echo)
    elif settings.signup_phone_sender == "sms":
        from app.sms.sender import NoSms, SmsCodeSender, build_sms_sender

        sms = build_sms_sender(settings.sms_provider)
        if isinstance(sms, NoSms):
            raise RuntimeError("SIGNUP_PHONE_SENDER=sms needs SMS_PROVIDER=fake")
        sender = SmsCodeSender(sms)
    elif settings.signup_phone_sender == "whatsapp":
        token = settings.signup_whatsapp_token
        if not settings.signup_whatsapp_phone_number_id or token is None:
            raise RuntimeError("SIGNUP_PHONE_SENDER=whatsapp needs the number id and the token")
        graph = GraphClient(settings.whatsapp_api_base, settings.whatsapp_graph_version)
        sender = WhatsAppCodeSender(
            graph,
            settings.signup_whatsapp_phone_number_id,
            token.get_secret_value(),
            settings.signup_whatsapp_template,
        )
    secret = hashlib.sha256(b"signup-opening:" + key.get_secret_value().encode()).digest()
    return SignupService(
        SignupRepository(
            config.rest_url,
            config.anon_key,
            server_token=billing_webhook.token if billing_webhook is not None else None,
        ),
        secret,
        sender,
        echo_code=echo,
        proxy_hops=settings.trusted_proxy_hops,
    )


def _signing_key(settings: Settings) -> bytes:
    """The key that signs the ids of "Here is what I understood" previews (job EB).

    Derived from the suppression key when it is set, so every instance agrees;
    otherwise one random key per process
    (a preview then lives only on the instance that made it: fine in development)."""
    import hashlib
    import secrets

    key = settings.suppression_hmac_key
    base = key.get_secret_value().encode() if key else secrets.token_bytes(32)
    return hashlib.sha256(b"assistant-context-preview:" + base).digest()


def _billing_webhook_session(settings: Settings, config: AuthConfig) -> Any:
    """The billing webhook's OWN account (never the scheduler's); None unless configured."""
    secret = settings.billing_webhook_password
    password = secret.get_secret_value() if secret is not None else ""
    if not settings.billing_webhook_email or not password:
        return None
    from app.scheduler.session import PrincipalSession

    return PrincipalSession(
        f"{config.supabase_url}/auth/v1",
        config.anon_key,
        settings.billing_webhook_email,
        password,
        client=httpx.Client(timeout=httpx.Timeout(10.0, connect=5.0)),
    )


def _billing_provider(settings: Settings) -> BillingProvider:
    """The billing provider: the fake one, or Razorpay (TEST keys); any other name stops us."""
    try:
        keys = (
            (
                settings.billing_razorpay_key_id,
                settings.billing_razorpay_key_secret.get_secret_value(),
                settings.billing_razorpay_webhook_secret.get_secret_value(),
            )
            if settings.billing_razorpay_key_id
            and settings.billing_razorpay_key_secret is not None
            and settings.billing_razorpay_webhook_secret is not None
            else None
        )
        cf = (
            (
                settings.cashfree_app_id,
                settings.cashfree_secret_key.get_secret_value(),
                settings.cashfree_webhook_secret.get_secret_value()
                if settings.cashfree_webhook_secret is not None
                else None,
                settings.cashfree_return_url,
                settings.cashfree_notify_url,
            )
            if settings.cashfree_app_id and settings.cashfree_secret_key is not None
            else None
        )
        provider = build_provider(
            settings.billing_provider,
            keys,
            live_ok=settings.razorpay_live_ok,
            cashfree=cf,
            cashfree_live_ok=settings.cashfree_live_ok,
        )
    except ValueError as exc:
        raise ConfigurationError(str(exc)) from None
    if (
        settings.api_env == "production"
        and provider.mode != "live"
        and not settings.billing_test_provider_ok
    ):
        # the fake provider and a Razorpay TEST payment are free money on a real wallet:
        # production takes payments only from a LIVE account
        logging.getLogger("app.billing").warning(
            "production has no LIVE payment account: every payment door is closed"
        )
        return ClosedBilling()
    return provider


def _signup_ticket_service(config: Any, server_token: Any) -> SignupTicketService | None:
    if not server_token:
        return None
    return SignupTicketService(RpcClient(config.rest_url, config.anon_key), server_token)


def build_runtime(settings: Settings) -> Runtime | None:
    """Wire the verifier and repository from settings.

    Outside development an invalid configuration raises ConfigurationError, so the process
    refuses to start. In development it logs and returns None, and every tenant endpoint then
    answers 503 (never "allow").
    """
    try:
        config = build_auth_config(settings)
    except ConfigurationError as exc:
        if not settings.is_development:
            raise
        logger.warning("auth disabled in development: %s", exc)
        return None
    policies = PolicyVersions(
        settings.terms_version,
        settings.privacy_version,
        settings.terms_effective_from,
        settings.privacy_effective_from,
    )
    key_ring = build_key_ring(settings)
    server_token = server_token_of(settings, config)   # app/server_calls.py
    voice_stack = build_voice(settings)
    live_calls = LiveCalls()
    block_check = BlockCheck()   # SIGNUP_BOUNCES: bound below
    billing_webhook = _billing_webhook_session(settings, config)
    kyc_server = billing_webhook.token if billing_webhook is not None else None
    business_kyc = build_business_kyc(settings, config.rest_url, config.anon_key, kyc_server)
    phone_inbound = build_phone_inbound(
        settings,
        config.rest_url,
        config.supabase_url,
        config.anon_key,
        live_calls,
        key_ring,
        mail_sender=_notice_sender(settings, block_check),
    )
    billing_provider = _billing_provider(settings)
    # the provider usage ledger, as the scheduler account; None when that account is not configured
    usage = build_usage_recorder(settings, config)
    pricing_service = (
        PricingService(
            PostgrestPricingRepository(
                config.rest_url,
                config.anon_key,
                server_token=billing_webhook.token if billing_webhook is not None else None,
            ),
            billing_provider,
            payg_only=settings.pay_per_use_only,
            require_seller_details=settings.billing_needs_seller_details,
        )
        if settings.pricing_v2
        else None
    )
    workspace_secrets = build_workspace_secrets(settings, config.rest_url, config.anon_key)
    lead_sources = build_lead_sources(
        settings, config.rest_url, f"{config.supabase_url}/auth/v1", config.anon_key, key_ring
    )
    # "Connect with Facebook" (META_LEADS_CONNECT): None while off
    lead_sources.attach_meta_leads(build_meta_leads(
        settings, config.rest_url, f"{config.supabase_url}/auth/v1", config.anon_key,
        workspace_secrets,
    ))
    runtime = Runtime(
        verifier=TokenVerifier.from_config(config),
        repository=PostgrestTenantRepository(config.rest_url, config.anon_key),
        crm=PostgrestCrmRepository(config.rest_url, config.anon_key),
        evidence=PostgrestEvidenceRepository(config.rest_url, config.anon_key),
        leads=PostgrestLeadsRepository(config.rest_url, config.anon_key),
        agents=build_agents_runtime(settings, config),
        erasure=PostgrestErasureRepository(config.rest_url, config.anon_key),
        enquiries=PostgrestEnquiriesRepository(config.rest_url, config.anon_key),
        quotes=PostgrestQuotesRepository(config.rest_url, config.anon_key),
        orders=PostgrestOrdersRepository(config.rest_url, config.anon_key),
        pricelists=PostgrestPriceListRepository(config.rest_url, config.anon_key),
        suppression=PostgrestSuppressionRepository(config.rest_url, config.anon_key),
        key_ring=key_ring,
        followups=PostgrestFollowupsRepository(config.rest_url, config.anon_key),
        today=PostgrestTodayRepository(config.rest_url, config.anon_key),
        instant_leads=build_instant_leads(settings, config.rest_url, config.anon_key),
        outbox=PostgrestOutboxRepository(config.rest_url, config.anon_key),
        outbox_adapter=metered(_outbox_adapter(settings), usage),
        usage=usage,
        outbox_whatsapp=settings.outbox_whatsapp,
        visits=PostgrestVisitsRepository(config.rest_url, config.anon_key),
        scheduler=PostgrestSchedulerRepository(config.rest_url, config.anon_key),
        catalogue=PostgrestCatalogueRepository(config.rest_url, config.anon_key),
        catalogue_storage=HttpStorageClient(f"{config.supabase_url}/storage/v1", config.anon_key),
        lead_search=PostgrestLeadSearchRepository(config.rest_url, config.anon_key),
        voice=voice_stack,
        integrations=PostgrestIntegrationsRepository(config.rest_url, config.anon_key),
        policies=policies,
        privacy=PostgrestPrivacyRepository(config.rest_url, config.anon_key),
        policy_gate=PolicyGate(policies, enforce=settings.policy_enforce),
        whatsapp=build_whatsapp(settings, config, key_ring, server_token, workspace_secrets),
        team=PostgrestTeamRepository(config.rest_url, config.anon_key),
        dpdp=build_dpdp(settings, config.rest_url, config.anon_key),
        speaking=SpeakingService(PostgrestSpeakingRepository(config.rest_url, config.anon_key)),
        lead_playbook=LeadPlaybookService(
            PostgrestPlaybookRepository(config.rest_url, config.anon_key), default_templates()
        ),
        knowledge=KnowledgeService(PostgrestKnowledgeRepository(config.rest_url, config.anon_key)),
        lead_sources=lead_sources,
        lead_profiles=LeadProfileService(
            PostgrestLeadProfileRepository(config.rest_url, config.anon_key)
        ),
        outreach=build_outreach(config.rest_url, config.anon_key),
        outreach_dial=_outreach_dial_service(settings, config, phone_inbound),
        tasks=_tasks_service(settings, config, phone_inbound, key_ring),
        task_calls=_task_calls_step(settings, config, phone_inbound),
        return_calls=_return_calls_step(settings, config, phone_inbound),
        visit_lists=_visit_lists(settings, config, phone_inbound),
        assistant_work=PostgrestWorkStore(config.rest_url, config.anon_key),
        assistant_file_reader=FileReader(LocalTools()),
        assistant_import_v2=True,
        assistant_work_tenants=parse_tenants(settings.assistant_work_tenants),
        workspace_secrets=workspace_secrets,
        calendar_in=build_calendar_in(
            settings, config.rest_url, config.supabase_url, config.anon_key, workspace_secrets
        ),
        google_calendar=build_google_calendar(
            settings, config.rest_url, config.supabase_url, config.anon_key, workspace_secrets
        ),
        phone_kyc=build_phone_kyc(
            settings, config.rest_url, config.anon_key, workspace_secrets, server_token
        ),
        phone_numbers=build_phone_numbers(
            settings, config.rest_url, config.anon_key, workspace_secrets, server_token
        ),
        talk_training=PostgrestTalkTraining(config.rest_url, config.anon_key),
        ai_team=PostgrestAiTeamRepository(config.rest_url, config.anon_key),
        activity=PostgrestActivityRepository(config.rest_url, config.anon_key),
        search=PostgrestSearch(config.rest_url, config.anon_key),
        insights=PostgrestInsights(config.rest_url, config.anon_key),
        timeline=PostgrestTimeline(config.rest_url, config.anon_key),
        glance=PostgrestGlance(config.rest_url, config.anon_key),
        jobs=build_jobs(settings, config.rest_url, config.anon_key),
        developer_api=build_developer_api(
            settings, config.rest_url, f"{config.supabase_url}/auth/v1", config.anon_key
        ),
        webhooks_out=build_webhooks_out(
            settings, config.rest_url, config.anon_key, workspace_secrets
        ),
        crm_push=build_crm_push(settings, config.rest_url, config.anon_key, workspace_secrets),
        google_contacts=build_google_contacts(settings, workspace_secrets),
        support_requests=build_support_requests(settings, config.rest_url, config.anon_key),
        help_tickets=build_help_tickets(settings, config.rest_url, config.anon_key),
        commerce=build_commerce(
            settings,
            config.rest_url,
            f"{config.supabase_url}/auth/v1",
            config.anon_key,
            workspace_secrets,
        ),
        notify_out=build_notify_out(
            settings, config.rest_url, config.anon_key, workspace_secrets
        ),
        lead_finder=LeadFinderService(
            PostgrestLeadFinderRepository(config.rest_url, config.anon_key),
            mode=lead_finder_mode(settings),
            fixture_ok=not lead_finder_is_production(settings),
            places_key=(
                settings.google_places_api_key.get_secret_value()
                if settings.google_places_api_key is not None
                else None
            ),
            places_cost_paise=settings.lead_finder_places_cost_paise,
            places_mock=settings.lead_finder_places_mock,
            usage=usage,
        ),
        calls=CallsService(
            PostgrestCallsRepository(config.rest_url, config.anon_key),
            announce_takeover=settings.takeover_announce,
            takeover_allowed=settings.takeover_allowed,
            search_enabled=settings.call_search,
            hand_over_on=settings.call_hand_over,
            return_calls_on=settings.hung_up_auto_call and settings.hung_up_call_back,
            caller_memory_on=settings.caller_memory,
        ),
        live_calls=live_calls,
        call_commands=_call_commands(settings, config, phone_inbound, live_calls),
        voice_sample=VoiceSampleService(voice_stack.tts if voice_stack is not None else None),
        call_voice=_call_voice(settings),
        browser_voice=_browser_voice(settings, config, server_token, block_check),
        usage_overview=settings.usage_overview == "on",
        phone_inbound=phone_inbound,
        auto_reply=PostgrestAutoReplySwitch(config.rest_url, config.anon_key),
        away_reply=PostgrestAwayReplyRepository(config.rest_url, config.anon_key),
        workspace=PostgrestWorkspaceRepository(config.rest_url, config.anon_key),
        mail_sender=_notice_sender(settings, block_check),
        receipt_email=settings.receipt_email,
        public_web_base_url=settings.public_web_base_url,
        mail_reply_to=settings.mail_reply_to,
        notifications=build_notifications(settings, config),
        research_web=build_research_web(settings),
        research_usage=PostgrestResearchUsageRepository(config.rest_url, config.anon_key),
        connectors=build_connectors(
            settings, config.rest_url, f"{config.supabase_url}/auth/v1", config.anon_key
        ),
        business_profile=PostgrestBusinessProfileRepository(config.rest_url, config.anon_key),
        packs=PostgrestPacksRepository(config.rest_url, config.anon_key),
        pack_registry=PackRegistry(
            Path(settings.packs_dir) if settings.packs_dir else default_directory()
        ),
        custom_fields=PostgrestCustomFieldsRepository(config.rest_url, config.anon_key),
        auth_providers=providers_from_settings(settings),
        sites=PostgrestSitesRepository(config.rest_url, config.anon_key),
        dues=PostgrestDuesRepository(config.rest_url, config.anon_key),
        materials=PostgrestMaterialsRepository(config.rest_url, config.anon_key),
        deliveries=PostgrestDeliveriesRepository(config.rest_url, config.anon_key),
        campaigns=PostgrestCampaignsRepository(config.rest_url, config.anon_key),
        recurring=(
            PostgrestRecurringRepository(config.rest_url, config.anon_key)
            if settings.recurring_reminders
            else None
        ),
        education=PostgrestEducationRepository(config.rest_url, config.anon_key),
        reports=PostgrestReportsRepository(config.rest_url, config.anon_key),
        voice_notes=PostgrestVoiceNotesRepository(config.rest_url, config.anon_key),
        own_voice=OwnVoiceService(
            PostgrestOwnVoiceRepository(config.rest_url, config.anon_key),
            HttpStorageClient(f"{config.supabase_url}/storage/v1", config.anon_key),
            FakeVoiceCloner(),
        ),
        billing=BillingService(
            PostgrestBillingRepository(config.rest_url, config.anon_key),
            billing_provider,
        ),
        call_settings=CallSettingsService(
            PostgrestCallSettingsRepository(config.rest_url, config.anon_key)
        ),
        pricing=pricing_service,
        credits=(
            CreditsService(
                PostgrestCreditsRepository(config.rest_url, config.anon_key), pricing_service
            )
            if pricing_service is not None
            else None
        ),
        signup=_signup_service(settings, config, billing_webhook),
        billing_webhook=billing_webhook,
        admin=(
            AdminService(
                PostgrestAdminRepository(config.rest_url, config.anon_key),
                settings.admin_environment,
            )
            if settings.admin_console
            else None
        ),
        admin_plus=(
            AdminPlusService(
                AdminPlusRepository(config.rest_url, config.anon_key),
                _support_sender(settings, block_check),
                flags=admin_api_flags(settings),
                versions={"terms": settings.terms_version, "privacy": settings.privacy_version},
            )
            if settings.admin_console and (settings.admin_actions or settings.admin_analysis)
            else None
        ),
        admin_actions=settings.admin_console and settings.admin_actions,
        admin_analysis=settings.admin_console and settings.admin_analysis,
        signup_ticket=_signup_ticket_service(config, server_token),
        launch=LaunchService(
            config.rest_url,
            config.anon_key,
            LaunchFacts(
                signup_open=settings.signup_open,
                phone_sender=settings.signup_phone_sender,
                pricing_v2=settings.pricing_v2,
                billing_provider=settings.billing_provider,
                cashfree_live_ok=settings.cashfree_live_ok,
                llm_provider=settings.llm_provider,
                llm_key_present=(settings.anthropic_api_key or settings.llm_api_key) is not None,
                voice_key_present=settings.cartesia_api_key is not None,
                whatsapp_sender=settings.outbox_adapter,
                whatsapp_number_set=bool(settings.whatsapp_phone_number_id),
                developer_api=settings.developer_api,
                webhooks_out=settings.webhooks_out,
                telephony_llm=settings.telephony_llm,
                supabase_url=settings.supabase_url or "",
                anon_key=config.anon_key,
            ),
        ),
        assistant_status=AssistantStatusService(
            PostgrestStatusRepository(config.rest_url, config.anon_key)
        ),
        numbers=build_numbers(
            settings,
            config.rest_url,
            config.anon_key,
            business_kyc,
            server_token=billing_webhook.token if billing_webhook is not None else None,
        ),
        number_listing=build_number_listing(
            config.rest_url,
            config.anon_key,
            business_kyc,
            server_token=billing_webhook.token if billing_webhook is not None else None,
            live=gate_settings(settings).mode == "live",
        ),
        compliance=build_compliance_service(config.rest_url, config.anon_key),
        extra_lines=build_extra_lines(
            settings,
            config.rest_url,
            config.anon_key,
            business_kyc,
            phone_inbound,
            server_token=billing_webhook.token if billing_webhook is not None else None,
        ),
        business_kyc=business_kyc,
        contact_form=settings.contact_form,
        whatsapp_manual_account=settings.whatsapp_manual_account,
        daily_cap=_daily_cap(config),
        categories=CategoryRepository(config.rest_url, config.anon_key),
        sell_lists=(
            ListRepository(config.rest_url, config.anon_key)
            if settings.what_you_sell_lists
            else None
        ),
        employees=(
            EmployeeRepository(config.rest_url, config.anon_key)
            if settings.employees
            else None
        ),
        employee_copy=settings.employee_copy,
        employee_questions=settings.employee_questions,
        signup_bounces=_bounce_service(settings, config),
        notices=_notice_service(config),
        admin_outbound=_admin_outbound_service(config, settings),
        privacy_requests=_privacy_requests_service(config),
        support_visits=_support_visit_service(config),
        admin_numbers=_admin_numbers_service(config, settings),
        console_numbers=(
            build_console_numbers(settings, _support_sender(settings, block_check))
            if settings.admin_console and settings.admin_actions
            else None
        ),
        wa_providers=_provider_service(settings, workspace_secrets),
        outgoing=_outgoing_service(settings, config, key_ring),
        setup_flow=_setup_flow_service(settings, config),
        me_style=MeStyleRepository(config.rest_url, config.anon_key),
        call_samples=settings.call_samples,
        visit_confirm=settings.visit_confirm_whatsapp,
        send_on_request=(
            PostgrestSendOnRequestRepository(config.rest_url, config.anon_key)
            if settings.send_on_request
            else None
        ),
        outcomes=PostgrestOutcomesRepository(config.rest_url, config.anon_key),
        assistant_settings=AssistantSettingsService(
            PostgrestAssistantSettingsRepository(config.rest_url, config.anon_key)
        ),
        price_asks=PostgrestPriceAsksRepository(config.rest_url, config.anon_key),
        not_answered=(
            PostgrestNotAnsweredRepository(config.rest_url, config.anon_key)
            if settings.could_not_answer
            else None
        ),
        assistant_context=ContextService(
            PostgrestContextRepository(config.rest_url, config.anon_key), _signing_key(settings)
        ),
        assistant_knows=PostgrestKnowsRepository(config.rest_url, config.anon_key),
        marks_messages=MarksSendService(
            PostgrestMarksSendRepository(config.rest_url, config.anon_key), FakeGuardianSender()
        ),
    )
    if runtime.setup_flow is not None:
        runtime.setup_flow.bind(runtime.outgoing, runtime.employees)
    if runtime.outgoing is not None and runtime.crm is not None:
        crm = runtime.crm

        def _read_contact(token: str, tenant: Any, contact_id: Any) -> dict[str, Any] | None:
            row = crm.get_row(token, "contacts", tenant, contact_id)
            if row is None:
                return None
            return {"full_name": row.full_name, "phone": row.phone}

        runtime.outgoing.bind_contacts(_read_contact)
    receiver = getattr(getattr(runtime, "connectors", None), "receiver", None)
    if runtime.signup_bounces is not None and receiver is not None:
        block_check.bind(runtime.signup_bounces, receiver.token)
    return runtime


# SM232: the lifecycle's closed refusal codes, said once in plain words
# (the code itself is returned as `reason`)
ORDER_REASON_TEXT: dict[str, str] = {
    "ILLEGAL_TRANSITION": "That cannot happen at this stage of the order.",
    "QUOTE_NOT_EXPIRED": "The quote has not expired yet.",
    "QUOTE_EXPIRED": "The quote has expired.",
    "CANCEL_WINDOW_CLOSED": "It is too late to cancel this order.",
    "ADVANCE_NOT_PAID": "The advance has not been paid.",
    "DUPLICATE_PAYMENT_ID": "That payment was already recorded.",
    "DUPLICATE_REFUND_ID": "That refund was already recorded.",
    "OVERPAYMENT": "That payment would pay more than the order's total.",
    "REFUND_EXCEEDS_PAID": "That refund is more than has been paid.",
    "CLOSED_UNPAID": "A closed order must be fully paid.",
    "INVALID_ADVANCE": "The order's advance does not fit its policy.",
    "INVALID_CANCEL_WINDOW": "The order's cancel window is not valid.",
    "INVALID_STATE": "The order is in a state the rules do not know.",
    "INVALID_EVENT": "The rules do not know that event.",
    "OUT_OF_RANGE": "A value is outside the allowed range.",
    "OTHER": "The order rules refuse this event.",
}

# SM762 / SM766: the closed reasons of a material quote that cannot be made, said once in plain
# words (the code itself is returned as `reason`)
MATERIAL_MISSING_TEXT: dict[str, str] = {
    "pick": "Choose a catalogue item for every line of the requirement.",
    "measure": "A line needs an area, a length and a width, or a quantity that a person confirmed.",
    "product_type": "A line needs its product type confirmed.",
    "price": "An item has no price yet: the Owner sets it.",
    "gst_rate": "An item has no GST rate: enter it (it is never assumed).",
    "pieces_per_area": "An item sold by area needs its pieces per sq ft or sq m.",
    "unit": "The item's unit does not match what the customer asked for.",
    "hsn": "An item's HSN code is not a valid code.",
    "policy": "The owner has not set the quoting rules yet.",
    "duplicate_item": "The same item is on two lines.",
    "other": "Something the quote needs is missing.",
}
MATERIAL_NOT_COMPUTABLE_TEXT: dict[str, str] = {
    "DISTANCE_MISSING": "Freight by distance needs the site's distance: choose a site with one.",
    "DISTANCE_BEYOND_SLABS": "The site is further than the owner's freight slabs.",
    "LAYING_RATE_MISSING": "Laying is needed but the owner has not set a laying rate.",
    "TOTAL_TOO_LARGE": "The total is larger than a single order can hold.",
    "OUT_OF_RANGE": "A quantity or an amount is outside the allowed range.",
    "other": "A quote cannot be computed from these inputs.",
}

_REPOSITORY_ERRORS: dict[type[Exception], ApiError] = {
    repo.TokenRejected: ApiError(
        401,
        "unauthorized",
        "Invalid or missing credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    ),
    repo.Forbidden: ApiError(403, "forbidden", "Your role does not allow this action."),
    repo.MfaRequired: mfa_required(),
    repo.InvalidInput: ApiError(422, "validation_error", "Invalid input."),
    repo.SlugUnavailable: ApiError(409, "slug_unavailable", "That slug is not available."),
    repo.TermsNotAccepted: ApiError(
        403, "terms_required", "Accept the terms when you sign up to continue."
    ),
    repo.EmailNotConfirmed: ApiError(
        403, "email_not_confirmed", "Confirm your email address first: use the link we sent you."
    ),
    repo.BusinessTypeUnavailable: ApiError(
        422,
        "business_type_unavailable",
        "That kind of business is not available yet. Choose one of the kinds on the sign-up page.",
    ),
    # Packs and custom fields (job CK). Fixed sentences: nothing from the data layer.
    ModuleOffError: ApiError(
        403, "module_off", "That is not part of this kind of business, so it is switched off."
    ),
    NotAvailableYetError: ApiError(
        409,
        "not_available_yet",
        "This is not available yet. In a test business it is tried out without sending anything.",
    ),
    PackUnavailableError: ApiError(
        422,
        "validation_error",
        "That kind of business is not available.",
        extra={"fields": ["pack"]},
    ),
    ExampleAlreadyLoadedError: ApiError(
        409, "example_data_loaded", "The example data is already loaded."
    ),
    CustomValueInvalidError: ApiError(
        422, "custom_value_invalid", "That value does not fit this field."
    ),
    CustomFieldLimitError: ApiError(
        409, "custom_field_limit", "This business has the most fields it can have for that."
    ),
    # Sites, dues, material quotes and deliveries (job CN). Fixed sentences: nothing from the
    # data layer.
    site_errors.SiteContactError: ApiError(
        422, "site_contact_invalid", "That site contact is not a contact of this business."
    ),
    dues_errors.InvoiceNumberUsedError: ApiError(
        409, "invoice_number_used", "That invoice number is already used."
    ),
    dues_errors.AlreadyVoidedError: ApiError(409, "already_voided", "That was already voided."),
    # Reminder campaigns (job CP). Fixed sentences: nothing from the data layer.
    # SM803 also gives a closed `reason`.
    campaign_errors.CampaignStateError: ApiError(
        409, "campaign_state", "The campaign is not in a state that allows this."
    ),
    campaign_errors.CampaignStaleError: ApiError(
        409,
        "samples_changed",
        "The campaign changed since you looked at the samples. "
        "Look at them again before approving.",
    ),
    campaign_errors.CampaignNotReadyError: ApiError(
        409, "campaign_not_ready", "The campaign is not ready to approve."
    ),
    # Speed to lead and approve once (job DR A3). Fixed sentences: nothing from the data layer.
    outreach_errors.OutreachStateError: ApiError(
        409, "outreach_state", "That is not possible in the state it is in now."
    ),
    outreach_errors.PlanChangedError: ApiError(
        409,
        "plan_changed",
        "The plan changed since you looked at it. Look at it again before approving.",
    ),
    # Education: programmes, students, admissions, fees (job CR). Fixed sentences only.
    education_errors.AdmissionNumberUsedError: ApiError(
        409, "admission_no_used", "That admission number is already used by another student."
    ),
    education_errors.AdmissionStageError: ApiError(
        409, "admission_stage", "The enquiry cannot move to that stage from where it is."
    ),
    education_errors.FeePlanInUseError: ApiError(
        409, "fee_plan_in_use", "A student has this fee plan, so it cannot change. Make a new plan."
    ),
    education_errors.FeePlanExistsError: ApiError(
        409, "fee_plan_exists", "The student already has a fee plan for that year."
    ),
    education_errors.StudentInactiveError: ApiError(
        409, "student_not_active", "The student left or was erased, so this cannot be done."
    ),
    material_errors.MaterialQuoteMismatchError: ApiError(
        409,
        "quote_mismatch",
        "This quote does not match the database's own recomputation. Nothing was changed: "
        "make a new draft.",
    ),
    material_errors.MaterialInputMissingError: ApiError(
        422, "quote_input_missing", "Something the quote needs is missing."
    ),
    material_errors.MaterialQuoteNotDraftError: ApiError(
        409, "quote_not_draft", "That quote is not a draft any more."
    ),
    material_errors.MaterialQuoteStaleError: ApiError(
        409,
        "quote_stale",
        "The inputs of this quote have changed (a price, an item, the rules, the requirement), "
        "or the quote expired: make a new draft.",
    ),
    material_errors.MaterialOwnerApprovalError: ApiError(
        403, "owner_approval_required", "This quote needs the Owner's approval."
    ),
    material_errors.MaterialNotComputableError: ApiError(
        422, "quote_not_computable", "A quote cannot be computed from these inputs."
    ),
    delivery_errors.TripStateError: ApiError(
        409,
        "trip_state",
        "That cannot be done in the state the trip is in now. Reload and look again.",
    ),
    delivery_errors.OrderNotDispatchedError: ApiError(
        409, "order_not_dispatched", "The truck cannot leave before the order is dispatched."
    ),
    delivery_errors.QuantityExceedsOrderError: ApiError(
        409,
        "quantity_exceeds_order",
        "That is more than the order holds, counting the other trips.",
    ),
    delivery_errors.OrderNotDeliverableError: ApiError(
        409,
        "order_not_deliverable",
        "This order cannot have trips: it must be an accepted materials order that is not closed.",
    ),
    delivery_errors.NoSiteContactError: ApiError(
        422, "no_site_contact", "This trip has no site contact to tell."
    ),
    delivery_errors.ProofIncompleteError: ApiError(
        422,
        "proof_incomplete",
        "A proof of delivery needs a photo and the name of the person who received the goods.",
    ),
    billing_errors.PlanUnknownError: ApiError(
        422, "plan_unknown", "That plan does not exist or cannot be chosen."
    ),
    billing_errors.PlanHasNoPriceError: ApiError(
        409, "plan_has_no_price", "That plan has no price yet, so it cannot be started."
    ),
    billing_errors.PaymentCheckUnavailableError: ApiError(
        503,
        "payment_check_unavailable",
        "We could not check your payment just now. Nothing was changed. "
        "If you paid, it will be added shortly: check again in a minute.",
    ),
    billing_errors.ProviderUnavailableError: ApiError(
        503, "billing_unavailable", "The payment page is not available. Try again in a minute."
    ),
    billing_errors.TrialAlreadyStartedError: ApiError(
        409, "trial_already_started", "This workspace has already started its trial."
    ),
    billing_errors.NothingToCancelError: ApiError(
        409, "nothing_to_cancel", "There is no active plan to cancel."
    ),
    billing_errors.PaymentMethodDeclinedError: ApiError(
        402, "payment_method_declined", "The payment method was not accepted. Nothing was charged."
    ),
    billing_errors.WorkspaceReadOnlyError: ApiError(
        403,
        "workspace_read_only",
        "This workspace is read-only because its plan has ended. "
        "You can still sign in, view and export your data. Choose a plan to continue.",
    ),
    billing_errors.WorkspaceWaitingForWhatsAppError: ApiError(
        403,
        "waiting_for_whatsapp",
        "Connect your WhatsApp to start. Until then you can set everything up, but messages, "
        "AI calls and campaigns stay off.",
    ),
    billing_errors.NotLapsedError: ApiError(
        409, "not_lapsed", "Your plan has not ended, so there is nothing to start again."
    ),
    billing_errors.PlanLimitReachedError: ApiError(
        409,
        "plan_limit_reached",
        "This plan's allowance for this is used up for now. It starts again with the next period.",
    ),
    # Running out before the month ends (job DS E2). Fixed sentences only.
    billing_errors.PurchaseIdUsedError: ApiError(
        409, "purchase_id_used", "That purchase number was already used for a different pack."
    ),
    billing_errors.PackUnknownError: ApiError(
        422, "pack_unknown", "That top-up pack does not exist or is for the other kind."
    ),
    billing_errors.NoSubscriptionError: ApiError(
        409, "no_subscription", "Choose a plan first: a top-up or an upgrade needs one."
    ),
    billing_errors.CapRequiredError: ApiError(
        422, "cap_required", "Set a monthly limit above zero for this."
    ),
    billing_errors.NotAnUpgradeError: ApiError(
        409, "not_an_upgrade", "That plan is not above the one you are on."
    ),
    own_voice_repo.VoiceExistsError: ApiError(
        409, "voice_exists", "You already have a voice. Delete it first to make another."
    ),
    own_voice_repo.RecordingMissingError: ApiError(
        422, "recording_missing", "A recording did not arrive, or it is not audio. Record again."
    ),
    own_voice_repo.SentenceMismatchError: ApiError(
        422,
        "consent_sentence_mismatch",
        "The sentence does not match the one to read. Ask for it again.",
    ),
    repo.WorkspaceLimitReached: ApiError(
        409,
        "workspace_limit_reached",
        "Your plan includes one workspace and you already have it. Ask us if you need another.",
    ),
    # CRM. Deliberately generic: none of these bodies carries a field name, a value, or a hint
    # about whether an id exists in another tenant.
    crm_repo.NotFoundError: ApiError(404, "not_found", "Not found."),
    crm_repo.ConflictError: ApiError(
        409, "conflict", "The request conflicts with an existing record."
    ),
    crm_repo.InvalidReferenceError: ApiError(
        422, "invalid_reference", "A referenced record does not exist."
    ),
    crm_repo.InvalidValueError: ApiError(422, "invalid_value", "A value was not accepted."),
    crm_repo.InvalidTransitionError: ApiError(
        409, "invalid_transition", "That status change is not allowed."
    ),
    crm_repo.ContactSuppressedError: ApiError(
        409, "contact_suppressed", "The contact is suppressed; lift the suppression first."
    ),
    crm_repo.StoppedByCustomerError: ApiError(
        409,
        "stopped_by_customer",
        "This customer asked us to stop, so this cannot be lifted. "
        "It comes off only when the customer asks to be contacted again.",
    ),
    crm_repo.RealDataGateError: ApiError(
        409,
        "real_data_gate_closed",
        "This workspace accepts synthetic data only for now: use an e-mail address on a reserved "
        "domain (such as example.test) and a phone number that starts with +00.",
    ),
    # Agent runs (T006). Fixed messages: no field name, no value, nothing from the data layer.
    runs_repo.AgentsDisabledError: ApiError(
        409, "agents_disabled", "Agents are not enabled for this workspace."
    ),
    runs_repo.RunLimitError: ApiError(
        429, "run_limit_reached", "Too many agent runs. Try again later."
    ),
    runs_repo.CostCapError: ApiError(429, pause.CODE, pause.MESSAGE),
    runs_repo.TokenExpiringError: ApiError(
        409, "token_expiring", "Your session is about to expire. Sign in again and retry."
    ),
    runs_repo.RunNotRunningError: ApiError(409, "run_not_running", "That run is not running."),
    enquiries_repo.RequirementConfirmedError: ApiError(
        409,
        "requirement_confirmed",
        "This enquiry already has a confirmed requirement. Discard it first.",
    ),
    enquiries_repo.RequirementNotDraftError: ApiError(
        409, "requirement_not_draft", "That requirement is no longer a draft."
    ),
    enquiries_repo.NotConfirmableError: ApiError(
        409,
        "not_confirmable",
        "A line needs a saree type and a quantity that a person confirmed or corrected.",
    ),
    # Quotes (T009). Fixed messages: nothing from the data layer reaches a client.
    enquiries_repo.QuoteDependsError: ApiError(
        409,
        "quote_depends",
        "A quote depends on this requirement. Reject the draft or withdraw the approved "
        "quote first.",
    ),
    quote_errors.RequirementNotConfirmedError: ApiError(
        409, "requirement_not_confirmed", "Confirm the requirement before quoting it."
    ),
    quote_errors.QuoteNotDraftError: ApiError(
        409, "quote_not_draft", "That quote is not a draft any more."
    ),
    quote_errors.QuoteStaleError: ApiError(
        409,
        "quote_stale",
        "The inputs of this quote have changed (a newer price list or policy, the picks, "
        "the requirement, or the quote expired): make a new draft.",
    ),
    quote_errors.QuoteMismatchError: ApiError(
        409,
        "quote_mismatch",
        "This quote does not match the database's own recomputation. "
        "Nothing was changed: make a new draft.",
    ),
    quote_errors.QuoteInputMissingError: ApiError(
        422,
        "quote_input_missing",
        "Something the quote needs is missing: a product for every confirmed line, a price "
        "list, a policy, or a required input such as the delivery state.",
    ),
    quote_errors.OwnerApprovalRequiredError: ApiError(
        403, "owner_approval_required", "This quote needs the Owner's approval."
    ),
    quote_errors.GstMixedError: ApiError(
        422, "gst_mixed", "One quote cannot mix prices with and without GST."
    ),
    quote_errors.EnquiryHasRequirementError: ApiError(
        409,
        "enquiry_has_requirement",
        "This enquiry already has a requirement from the line-by-line flow. Discard it "
        "before making a quote with typed prices.",
    ),
    quote_errors.PriceNotTypedByPersonError: ApiError(
        403, "price_not_typed_by_person", "Only a person can type a price."
    ),
    # Orders (ADR 0021). Fixed messages: nothing from the data layer reaches a client.
    order_errors.OrderQuoteNotApprovedError: ApiError(
        409, "quote_not_approved", "Only an approved quote can become an order."
    ),
    order_errors.OrderExistsError: ApiError(
        409, "order_exists", "This quote already has an order."
    ),
    order_errors.OrderFiguresError: ApiError(
        409,
        "order_figures_invalid",
        "This quote cannot become an order under the current order policy "
        "(a zero total, a missing advance the policy requires, or a total above the limit).",
    ),
    order_errors.OwnerRequiredError: ApiError(
        403, "owner_required", "This action needs the owner."
    ),
    order_errors.OrderClosedError: ApiError(409, "order_closed", "This order is closed."),
    order_errors.QuoteExpiredError: ApiError(409, "quote_expired", "The quote has expired."),
    order_errors.QuoteHasOrderError: ApiError(
        409, "quote_has_order", "This quote has a live order: lose or cancel the order first."
    ),
    order_errors.OrderMismatchError: ApiError(
        409,
        "order_changed",
        "The order changed while you were working on it. Reload it and try again.",
    ),
    order_errors.NoOrderPolicyError: ApiError(
        409, "no_order_policy", "No order policy is in force: the owner must publish one."
    ),
    # Outbox (job AT, ADR 0066). Fixed messages: nothing from the data layer reaches a client.
    outbox_errors.OutboxStateError: ApiError(
        409, "outbox_state", "That cannot be done in the state it is in now. Reload and look again."
    ),
    outbox_errors.CustomerStoppedError: ApiError(
        409, "customer_stopped", "This customer asked us to stop. Nothing more is sent or called."
    ),
    # Integrations (job BI, ADR 0073). Fixed messages: nothing from the data layer reaches a client.
    integration_errors.ExportTooLargeError: ApiError(
        422, "export_too_large", "That window holds too much to export at once. Choose fewer days."
    ),
    integration_errors.ImportJobStateError: ApiError(
        409, "import_state", "That import is not in a state that allows this. Check the file again."
    ),
    integration_errors.ImportMismatchError: ApiError(
        409,
        "import_file_changed",
        "This is not the file (or the column choices) that was checked. Check it again.",
    ),
    # Knowledge base (job DR / A1). A fixed message: nothing from the data layer reaches a client.
    knowledge_errors.KnowledgeLimitError: ApiError(
        409, "limit_reached", "That is the most this workspace can hold. Remove something first."
    ),
    # Privacy rights (job BN, ADR 0075). Fixed messages: no data-layer text reaches clients.
    privacy_errors.SoleOwnerError: ApiError(
        409,
        "sole_owner",
        "You are the only Owner of a workspace. Make someone else an Owner, "
        "or delete the workspace, first.",
    ),
    privacy_errors.CoolingOffError: ApiError(
        409, "cooling_off", "The waiting period has not ended yet. Try again after it."
    ),
    privacy_errors.PrivacyStateError: ApiError(
        409,
        "privacy_state",
        "That cannot be done in the state it is in now. Reload and look again.",
    ),
    privacy_errors.PrivacyRateError: ApiError(
        429, "privacy_rate_limited", "Too many requests today. Try again tomorrow."
    ),
    privacy_errors.ConfirmationError: ApiError(
        422, "confirmation_mismatch", "What you typed does not match. Check it and try again."
    ),
    # WhatsApp (job BR, ADR 0076). Fixed message: nothing from the data layer reaches a client.
    HasBusinessRecordsError: ApiError(
        409,
        "has_business_records",
        "This person has orders, quotes, money or school records,"
        " so they cannot be removed as not a customer.",
    ),
    NoNumberToIgnoreError: ApiError(
        409,
        "no_number_to_ignore",
        "This person shows no number on WhatsApp, so they cannot be ignored yet.",
    ),
    KeyNotRecordedError: ApiError(
        409,
        "erasure_key_missing",
        "This person's number or e-mail could not be put on the do-not-contact list,"
        " so nothing was removed. Try again later.",
    ),
    WhatsAppStateError: ApiError(
        409,
        "whatsapp_state",
        "That cannot be done in the state it is in now. A template under review is not edited.",
    ),
    # The team (job BY, ADR 0077). Fixed messages: no data-layer text reaches clients.
    team_errors.RoleNotAllowedError: ApiError(
        403,
        "role_not_allowed",
        "You cannot give or change that role. Owners are added by the operator.",
    ),
    team_errors.NoSuchMemberError: ApiError(404, "not_found", "Not found."),
    team_errors.KeepOwnerError: ApiError(
        409, "keep_owner", "The workspace must keep an Owner. Add another Owner first."
    ),
    team_errors.OwnRoleError: ApiError(
        409, "own_role", "You cannot change your own role. Ask another Owner or Admin."
    ),
    team_errors.TooManyPendingError: ApiError(
        409, "too_many_invitations", "Twenty invitations are waiting. Revoke one first."
    ),
    team_errors.AlreadyMemberError: ApiError(
        409, "already_member", "You are already a member of that workspace."
    ),
    team_errors.InvitationNotPendingError: ApiError(
        409, "invitation_not_pending", "That invitation was already used."
    ),
    # Tasks (job DR B1). Fixed messages: nothing from the data layer reaches a client.
    task_errors.NotForSchoolsError: ApiError(
        422,
        "not_for_schools",
        "A school's task cannot talk about fees, marks or dues, "
        "and there is no payment reminder for schools.",
    ),
    task_errors.PlanChangedError: ApiError(
        409,
        "plan_changed",
        "The plan changed since you saw it. Look at it again and approve the new one.",
    ),
    # Lead Finder (ADR 0119). Fixed sentences: nothing from the data layer.
    lead_finder_errors.NotForThisBusinessError: ApiError(
        403,
        "lead_finder_not_available",
        "Finding new customers is not available for this business.",
    ),
    lead_finder_errors.FreeSearchUsedError: ApiError(
        403,
        "free_search_used",
        "Your free search for this month is used. More searches are part of AI Workforce.",
        extra={"feature": "lead_finder", "upgrade_to": "ai_workforce"},
    ),
    lead_finder_errors.SearchCapError: ApiError(
        429, "search_cap_reached", "Today's searches are used up. Try again tomorrow."
    ),
    lead_finder_errors.ProspectStateError: ApiError(
        409, "prospect_state", "That is not possible in the state it is in now."
    ),
    task_errors.TaskStateError: ApiError(
        409,
        "task_state",
        "That cannot be done in the state the task is in now. Reload and look again.",
    ),
    CallStateError: ApiError(
        409,
        "call_state",
        "That cannot be done in the state the call is in now. Reload and look again.",
    ),
    # "Book this visit" from an incoming call (22 Dec 2026). Fixed sentences only.
    SandboxCallError: ApiError(
        409, "test_call", "This was a test call. There is no real caller to book a visit for."
    ),
    NoNumberError: ApiError(
        409,
        "no_number",
        "The caller's number is not kept for this call, so the visit can't be booked from it.",
    ),
    DoNotCallError: ApiError(
        409,
        "do_not_call",
        "This caller asked not to be contacted. No visit is booked from the call.",
    ),
    AlreadyBookedError: ApiError(
        409,
        "already_booked",
        "This call already has a visit at another time. Change it in Visits.",
    ),
    VisitCancelledError: ApiError(
        409, "visit_cancelled", "This visit was cancelled. Book again in Visits."
    ),
    # Store visits (job AS, ADR 0067). Fixed messages: nothing from the data layer reaches a client.
    visit_errors.VisitStateError: ApiError(
        409,
        "visit_state",
        "That cannot be done in the state the visit is in now. Reload and look again.",
    ),
    visit_errors.CustomerErasedError: ApiError(
        409, "customer_erased", "This customer's record was erased. No visit can be booked."
    ),
    visit_errors.ShopClosedError: ApiError(409, "shop_closed", "The business is closed that day."),
    visit_errors.SlotInvalidError: ApiError(
        409, "slot_invalid", "That is not one of the day's visit times."
    ),
    visit_errors.SlotFullError: ApiError(
        409, "slot_full", "Every place in that time is taken. Choose another time."
    ),
    visit_errors.PastDateError: ApiError(409, "date_past", "That date has already passed."),
    visit_errors.NoQuoteError: ApiError(
        409,
        "no_approved_quote",
        "This customer has no approved quote without an order yet, so no order can be made.",
    ),
    # Catalogue (job AY, ADR 0069). Fixed messages: nothing from the data layer reaches a client.
    catalogue_errors.NeedsPhotoError: ApiError(
        409,
        "needs_photo",
        "An active item needs a photo. Add one, or make the item inactive first.",
    ),
    catalogue_errors.TooManyPhotosError: ApiError(
        409, "too_many_photos", "An item can have at most 8 photos."
    ),
    catalogue_errors.PhotoFilesMissingError: ApiError(
        409, "photo_files_missing", "The photo did not finish uploading. Try again."
    ),
    runs_repo.RequirementConfirmedError: ApiError(
        409,
        "requirement_confirmed",
        "This enquiry already has a confirmed requirement. Discard it first.",
    ),
    runs_repo.DraftHasWorkError: ApiError(
        409, "discard_draft_to_rerun", "Discard the current draft to re-run."
    ),
    # Erasure (T006b, ADR 0014). Fixed messages: nothing from the data layer reaches the client.
    erasure_repo.NotPendingError: ApiError(
        409, "erasure_not_pending", "That erasure request is not pending."
    ),
    erasure_repo.WindowNotElapsedError: ApiError(
        409,
        "erasure_window_open",
        "A workspace-wide erasure can only run 24 hours after it was requested.",
    ),
    erasure_repo.AlreadyExecutedError: ApiError(
        409, "erasure_already_executed", "That erasure has already been carried out."
    ),
    erasure_repo.RequestCancelledError: ApiError(
        409, "erasure_cancelled", "That erasure request was cancelled."
    ),
    erasure_repo.KeyMissingError: ApiError(
        409,
        "erasure_key_missing",
        "This contact holds an e-mail or a phone number with no suppression key, so a later "
        "import of it could not be recognised. The keys are recorded automatically when the "
        "suppression key is configured; otherwise the owner may allow this erasure without a key.",
    ),
    erasure_repo.OwnerTransferFirstError: ApiError(
        409,
        "erasure_owner_transfer_first",
        "This contact is the workspace's only owner. Transfer ownership to someone else first; "
        "an exception needs the operator.",
    ),
}


def _call_voice(settings: Settings) -> CallVoicePreview | None:
    """The picker's preview (job voice-picker). None unless the Cartesia key is set."""
    cartesia = settings.cartesia_api_key.get_secret_value() if settings.cartesia_api_key else ""
    if not cartesia:
        return None
    sarvam = settings.sarvam_api_key.get_secret_value() if settings.sarvam_api_key else ""
    factory = real_engine_factory(cartesia_key=cartesia, sarvam_key=sarvam)
    service = CallVoicePreview(voice_catalogue(), factory)
    if settings.voice_options:   # options beside each voice and the sample-of-a-call preview
        from app.conversation.voice_options import VoiceOptionsPreview

        credits = settings.voice_credits_total
        service.options = VoiceOptionsPreview(
            voice_catalogue(),
            factory,
            credits_total=credits,
            day_renders=settings.voice_preview_day_renders,
            exempt_tenants=spend_limits.exempt(settings.spend_limit_exempt_tenants),
        )
    return service


def _free_talk(
    settings: Settings, config: AuthConfig, server_token: Callable[[], str] | None, blocked: Any
) -> FreeTalk | None:
    """The free minutes of a person over all workspaces and of the platform; None: no free day is
    set, so nothing is free or limited. Without the server's sign-in: counted in memory only."""
    free, payer = settings.browser_voice_free_day_seconds, settings.browser_voice_payer_day_seconds
    if not free:
        return None
    store, alarm = None, None
    if server_token is not None:
        rpc = RpcClient(config.rest_url, config.anon_key, timeout=4.0)
        store = PostgrestCountStore(rpc, server_token)
        alarm = PlatformAlarm(rpc, server_token, _notice_sender(settings, blocked))
    return FreeTalk(
        store,
        person_seconds=min(max(free, payer), settings.browser_voice_day_seconds),
        platform_seconds=settings.free_talk_platform_day_seconds,
        alarm=alarm,
    )


def _browser_voice(
    settings: Settings,
    config: AuthConfig,
    server_token: Callable[[], str] | None = None,
    blocked: Any = None,
) -> BrowserVoice | None:
    """Talk to the assistant in the browser (job DV). None unless BROWSER_VOICE_ENABLED and its keys
    are set; a half-set configuration stays off (the log names what is missing, never a key)."""
    if not settings.browser_voice_enabled:
        return None
    sarvam = settings.sarvam_api_key.get_secret_value() if settings.sarvam_api_key else ""
    cartesia = settings.cartesia_api_key.get_secret_value() if settings.cartesia_api_key else ""
    claude = settings.anthropic_api_key
    anthropic = claude.get_secret_value() if claude else ""
    model = settings.browser_voice_turn_model
    needs = {"SARVAM_API_KEY": sarvam, "CARTESIA_API_KEY": cartesia}
    if model == "claude":
        needs |= {"ANTHROPIC_API_KEY": anthropic, "LLM_MODEL": settings.llm_model or ""}
    elif model == "sarvam" and not settings.llm_spend_cap_confirmed:
        needs["LLM_SPEND_CAP_CONFIRMED"] = ""
    missing = [name for name, value in needs.items() if not value]
    if model not in ("claude", "sarvam") or missing:
        why = ", ".join(missing) if missing else "BROWSER_VOICE_TURN_MODEL must be claude or sarvam"
        logging.getLogger("app.main").warning("browser voice is off: %s", why)
        return None
    limits = Limits(
        session_seconds=settings.browser_voice_session_seconds,
        day_seconds=settings.browser_voice_day_seconds,
        day_tts_chars=settings.browser_voice_day_tts_chars,
        sessions_per_minute=settings.browser_voice_sessions_per_minute,
        semantic_turns=settings.browser_voice_semantic_turns,
        barge_in_ms=settings.browser_voice_barge_in_ms,
        verify_barge_in=settings.browser_voice_verify_barge_in,
        pause_cap_ms=settings.browser_voice_pause_cap_ms,
        audio_ahead_ms=settings.browser_voice_audio_ahead_ms,
        speculative=settings.browser_voice_speculative,
        filler_after_ms=settings.browser_voice_filler_after_ms,
        filler_on_casual=settings.browser_voice_filler_on_casual,
        command_wait_ms=settings.browser_voice_command_wait_ms,
        language_gate=settings.browser_voice_language_gate,
        speaker_check=settings.browser_voice_speaker_check,
        speaker_model=settings.browser_voice_speaker_model,
        stop_words=tuple(
            w.strip() for w in settings.browser_voice_stop_words.split(",") if w.strip()
        ),
        audio_turn=settings.browser_voice_audio_turn,
        audio_turn_model=settings.browser_voice_audio_turn_model,
    )
    if limits.speaker_check in ("shadow", "on"):
        speaker.load(limits.speaker_model)   # loaded at start: none, one log line, if absent
    if limits.audio_turn in ("shadow", "on"):
        audio_turn.load(limits.audio_turn_model)   # loaded at start, so no caller waits for it
    return BrowserVoice(
        config=voice_catalogue(),
        factory=real_engine_factory(cartesia_key=cartesia, sarvam_key=sarvam),
        sarvam_key=sarvam,
        anthropic_key=anthropic or None,
        fast_model=settings.llm_model or "",
        turn_model=model,
        stt_modes=parse_stt_modes(settings.browser_voice_stt_modes),
        stt_model=settings.stt_realtime_model,
        stt_word_hints=settings.stt_word_hints,
        stt_phone_request=settings.stt_phone_request,
        free_day_seconds=settings.browser_voice_free_day_seconds,
        payer_day_seconds=settings.browser_voice_payer_day_seconds,
        free_talk=_free_talk(settings, config, server_token, blocked),
        limited_plans=spend_limits.plans(settings.spend_limit_plans),
        exempt_tenants=spend_limits.exempt(settings.spend_limit_exempt_tenants),
        limits=limits,
        ledger=Ledger(limits, PostgrestUsageStore(config.rest_url, config.anon_key)),
        fillers=FillerBank.from_disk(),
        fast_smalltalk=settings.browser_voice_fast_smalltalk,
        input_micros_per_mtok=settings.llm_input_micros_per_mtok or 0,
        output_micros_per_mtok=settings.llm_output_micros_per_mtok or 0,
        allowed_origins=tuple(o.strip() for o in settings.api_cors_origins.split(",") if o.strip()),
        client=httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=10.0)),
        talk_primary=settings.voice_talk_primary,
    )


def _notice_sender(settings: Settings, blocked: Any = None) -> EmailSender | None:
    """The sender of the privacy notices (the worker's provider settings); None when it cannot be
    built: the actions still work, the notice is skipped and logged."""
    try:
        secret = settings.resend_api_key
        key = secret.get_secret_value() if secret is not None else None
        return build_sender(
            settings.billing_email_sender,
            key,
            settings.mail_from,
            settings.mail_reply_to,
            blocked=blocked,
        )
    except ValueError:
        return None


def _support_sender(settings: Settings, blocked: Any = None) -> EmailSender | None:
    """The sender of staff replies to the public inbox: the same provider, but from the SUPPORT
    address (MAIL_REPLY_TO), so a person sees support@ and answers it. None when not buildable."""
    try:
        secret = settings.resend_api_key
        key = secret.get_secret_value() if secret is not None else None
        address = settings.mail_reply_to or settings.mail_from
        return build_sender(
            settings.billing_email_sender, key, address, settings.mail_reply_to, blocked=blocked
        )
    except ValueError:
        return None


def _outreach_dial_service(settings: Settings, config: AuthConfig, phone_inbound: Any) -> Any:
    """OUTREACH_DIAL_ROUTE: the API side of the worker's speed-to-lead calls (None = 404).
    It uses the phone service's own placer, so the gate is the one of every call."""
    if not settings.outreach_dial_route:
        return None
    from app.outreach.dial_service import OutreachDialService

    return OutreachDialService(
        RpcClient(config.rest_url, config.anon_key),
        getattr(phone_inbound, "outbound", None),
        getattr(phone_inbound, "outbound_repo", None),
        say_ai_for=call_greeting_lookup(config.rest_url, config.anon_key),
        max_wait_s=float(max(30, min(int(settings.telephony_max_call_s), 300)) + 50),
    )


def _task_calls_step(settings: Settings, config: AuthConfig, phone_inbound: Any) -> Any:
    """The worker's step for approved call lists; None (404) while TASKS_DIALER is empty."""
    from app.tasks.call_step import TaskCallsStep

    dialer = build_tasks_dialer(
        settings,
        phone_inbound,
        tone_for=call_tone_lookup(config.rest_url, config.anon_key, settings.packs_dir),
        say_ai_for=call_greeting_lookup(config.rest_url, config.anon_key),
        employee_for=task_employee_lookup(config.rest_url, config.anon_key)
        if settings.employees
        else None,
    )
    if not hasattr(dialer, "start"):
        return None
    return TaskCallsStep(RpcClient(config.rest_url, config.anon_key), dialer)


def _return_calls_step(settings: Settings, config: AuthConfig, phone_inbound: Any) -> Any:
    """The worker's step for people who hung up; None (404) unless HUNG_UP_AUTO_CALL (with
    HUNG_UP_CALL_BACK) is on and this deployment places calls over VoiceLink."""
    if not (settings.hung_up_auto_call and settings.hung_up_call_back):
        return None
    placer = getattr(phone_inbound, "outbound", None)
    key_ring = getattr(phone_inbound, "key_ring", None)
    if placer is None or key_ring is None or placer.provider != "voicelink":
        logger.warning("HUNG_UP_AUTO_CALL is on but no call can be placed here: nobody is called")
        return None
    from app.telephony.return_calls import ReturnCallsStep

    return ReturnCallsStep(
        RpcClient(config.rest_url, config.anon_key),
        placer,
        key_ring,
        shop_numbers=phone_inbound.gate_settings.shop_numbers,
        say_ai_for=call_greeting_lookup(config.rest_url, config.anon_key),
    )


def _visit_lists(settings: Settings, config: AuthConfig, phone_inbound: Any) -> Any:
    """RC-VISIT1: uploads of people who visited the shop; None (404) while VISIT_CALLS is off."""
    if not settings.visit_calls:
        return None
    from app.visit_lists.service import VisitLists

    dialer = build_tasks_dialer(settings, phone_inbound)
    return VisitLists(RpcClient(config.rest_url, config.anon_key), dialer)


def _tasks_service(
    settings: Settings, config: AuthConfig, phone_inbound: Any, key_ring: Any = None
) -> TasksService:
    """The Lead Desk tasks: the ordinary dialer (simulated while TASKS_DIALER is empty) and, for ONE
    person the Owner named, the real Plivo dialer on a sandbox-list number."""
    tone_for = call_tone_lookup(config.rest_url, config.anon_key, settings.packs_dir)
    say_ai_for = call_greeting_lookup(config.rest_url, config.anon_key)
    # EMPLOYEES: the employee a task names (None: the default one)
    employee_for = (
        task_employee_lookup(config.rest_url, config.anon_key) if settings.employees else None
    )
    dialer = build_tasks_dialer(
        settings, phone_inbound, tone_for=tone_for, say_ai_for=say_ai_for, employee_for=employee_for
    )
    named = build_named_dialer(
        settings,
        phone_inbound,
        dialer,
        tone_for=tone_for,
        say_ai_for=say_ai_for,
        employee_for=employee_for,
    )
    repository = PostgrestTasksRepository(config.rest_url, config.anon_key)
    suppression_repo = PostgrestSuppressionRepository(config.rest_url, config.anon_key)

    def record_keys(token: str, contact_id: uuid.UUID, phone: str) -> None:
        suppression_service.record_for_contact(
            suppression_repo, key_ring, token, contact_id, None, phone
        )

    # the gate's rules about a person, for the card while calling is off: it never dials
    counter = None
    placer = getattr(phone_inbound, "outbound", None)
    calls = getattr(phone_inbound, "outbound_repo", None)
    if placer is not None and calls is not None:
        from app.telephony.plivo_tasks import PlivoTaskDialer

        counter = PlivoTaskDialer(placer, calls)
    return TasksService(
        repository, dialer, named_dialer=named, record_keys=record_keys, counter=counter
    )


def _signed_in(app: FastAPI) -> Callable[[str], bool]:
    """Is this a valid sign-in token? Asked by the size limit before a large body is read."""

    def check(token: str) -> bool:
        runtime = getattr(app.state, "runtime", None)
        if runtime is None or runtime.verifier is None:
            return False
        try:
            runtime.verifier.verify(token)
        except Exception:  # noqa: BLE001
            return False
        return True

    return check


def create_app(settings: Settings | None = None, *, runtime: Runtime | None = None) -> FastAPI:
    settings = settings or get_settings()
    runtime = runtime if runtime is not None else build_runtime(settings)
    form_templates.ENABLED = settings.lead_form_templates == "on"  # LEAD_FORM_TEMPLATES
    commerce_facts.ENABLED = settings.commerce == "on"  # COMMERCE: calls look up orders
    booking_links.PROVIDER = runtime.calendar_in.booking_link if runtime is not None and runtime.calendar_in is not None else None  # noqa: E501

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        # phone calls (owner, 6 Nov 2026: the first sound within 1.5 s of pickup):
        # greetings rendered and connections opened in the background, then kept warm
        stop_warm = asyncio.Event()
        warming: asyncio.Task[None] | None = None
        phone = getattr(runtime, "phone_inbound", None) if runtime is not None else None
        voice = getattr(runtime, "browser_voice", None) if runtime is not None else None
        if phone is not None and voice is not None:
            from app.telephony.greeting_audio import start_warm

            warming = asyncio.create_task(start_warm(phone, voice, stop=stop_warm))
        coordination: asyncio.Task[None] | None = None
        if runtime is not None and runtime.call_commands and runtime.live_calls is not None:
            commands, live = runtime.call_commands, runtime.live_calls
            coordination = asyncio.create_task(run_worker(live, commands, stop_warm))
        yield
        stop_warm.set()
        if coordination is not None:
            coordination.cancel()
        if warming is not None:
            warming.cancel()
        missed = getattr(phone, "missed", None)
        if missed is not None:   # a missed call being written is finished first
            stopping = asyncio.to_thread(missed.stop)
            with suppress(TimeoutError):
                await asyncio.wait_for(stopping, timeout=5.0)
        if runtime is not None:
            if runtime.agents is not None and runtime.agents.executor is not None:
                runtime.agents.executor.shutdown()
            for repository in (
                runtime.repository,
                runtime.crm,
                runtime.evidence,
                runtime.leads,
                runtime.agents.repository if runtime.agents is not None else None,
                runtime.erasure,
                runtime.enquiries,
                runtime.quotes,
                runtime.orders,
                runtime.pricelists,
                runtime.suppression,
                runtime.followups,
                runtime.today,
                runtime.outbox,
                runtime.visits,
                runtime.scheduler,
                runtime.catalogue,
                runtime.catalogue_storage,
                runtime.lead_search,
                runtime.research_usage,
                runtime.connectors.repo if runtime.connectors is not None else None,
                runtime.business_profile,
                runtime.packs,
                runtime.custom_fields,
                runtime.sites,
                runtime.dues,
                runtime.materials,
                runtime.deliveries,
                runtime.campaigns,
                runtime.education,
                runtime.reports,
                runtime.voice_notes,
            ):
                if isinstance(
                    repository,
                    PostgrestTenantRepository
                    | PostgrestCrmRepository
                    | PostgrestEvidenceRepository
                    | PostgrestLeadsRepository
                    | PostgrestAgentRunsRepository
                    | PostgrestErasureRepository
                    | PostgrestEnquiriesRepository
                    | PostgrestQuotesRepository
                    | PostgrestOrdersRepository
                    | PostgrestPriceListRepository
                    | PostgrestSuppressionRepository
                    | PostgrestFollowupsRepository
                    | PostgrestTodayRepository
                    | PostgrestOutboxRepository
                    | PostgrestVisitsRepository
                    | PostgrestSchedulerRepository
                    | PostgrestCatalogueRepository
                    | HttpStorageClient
                    | PostgrestLeadSearchRepository
                    | PostgrestIntegrationsRepository
                    | PostgrestResearchUsageRepository
                    | PostgrestConnectorsRepository
                    | PostgrestBusinessProfileRepository
                    | PostgrestPacksRepository
                    | PostgrestCustomFieldsRepository
                    | PostgrestSitesRepository
                    | PostgrestDuesRepository
                    | PostgrestMaterialsRepository
                    | PostgrestDeliveriesRepository
                    | PostgrestCampaignsRepository
                    | PostgrestEducationRepository
                    | PostgrestReportsRepository
                    | PostgrestVoiceNotesRepository,
                ):
                    repository.close()

    docs = settings.is_development or settings.expose_api_docs
    app = FastAPI(
        title="SME AI Revenue Engine API",
        version=SERVICE_VERSION,
        lifespan=lifespan,
        docs_url="/docs" if docs else None,
        redoc_url="/redoc" if docs else None,
        openapi_url="/openapi.json" if docs else None,
    )
    metrics = Metrics()
    install_logging(settings.log_format)
    init_sentry(
        settings.sentry_dsn.get_secret_value() if settings.sentry_dsn is not None else None,
        environment=settings.sentry_environment or settings.api_env,
        release=settings.sentry_release or SERVICE_VERSION,
    )
    app.state.runtime = runtime
    # the limits kept inside a route read the caller like the middleware does
    app.state.trusted_proxy_hops = settings.trusted_proxy_hops
    # private to this process: the bootstrap request marks its own sub-requests with it
    app.state.internal_token = secrets.token_hex(16)
    install_log_redaction()
    install_error_handlers(app)

    @app.exception_handler(repo.RepositoryError)
    async def _repository_error(request: Request, exc: repo.RepositoryError) -> JSONResponse:
        mapped = _REPOSITORY_ERRORS.get(type(exc))
        reason: str | None = None
        if isinstance(
            exc, order_errors.OrderRefusedError
        ):  # SM232: one closed reason, a fixed sentence
            reason = exc.reason
            mapped = ApiError(
                409,
                "order_event_refused",
                ORDER_REASON_TEXT.get(reason, ORDER_REASON_TEXT["OTHER"]),
            )
        if isinstance(
            exc, followup_errors.FollowupRefusal
        ):  # SM220-SM229: a closed reason, a fixed sentence
            status, code, texts = FOLLOWUP_REFUSALS[exc.sqlstate]
            reason = exc.reason
            mapped = ApiError(status, code, texts[reason if reason is not None else "-"])
        if isinstance(
            exc,
            material_errors.MaterialInputMissingError | material_errors.MaterialNotComputableError,
        ):
            table = (
                MATERIAL_MISSING_TEXT
                if isinstance(exc, material_errors.MaterialInputMissingError)
                else MATERIAL_NOT_COMPUTABLE_TEXT
            )
            reason = exc.detail if exc.detail in table else "other"
            mapped = ApiError(422, mapped.code if mapped else "quote_input_missing", table[reason])
        if isinstance(exc, campaign_errors.CampaignNotReadyError):  # SM803: first thing in the way
            reason = exc.detail if exc.detail in campaign_errors.NOT_READY_TEXT else "other"
            mapped = ApiError(
                409,
                "campaign_not_ready",
                campaign_errors.NOT_READY_TEXT.get(reason, "The campaign is not ready to approve."),
            )
        if isinstance(exc, crm_repo.DuplicateValueError):
            mapped = ApiError(
                409, "duplicate_value", f"That {exc.field} is already used.", headers={}
            )
        if mapped is None:
            mapped = ApiError(502, "upstream_error", "The data layer failed.")
        extra = {**mapped.extra, **({"reason": reason} if reason is not None else {})}
        return JSONResponse(
            error_body(
                mapped.code,
                mapped.message,
                retry_after=mapped.retry_after,
                request_id=request_id_of(request.scope),
                extra=extra,
            ),
            status_code=mapped.status_code,
            headers=mapped.headers,
        )

    cors_origins = settings.cors_origins  # validated: explicit origins only
    if cors_origins:  # none configured = no CORS headers at all
        app.add_middleware(
            CORSMiddleware,
            allow_origins=cors_origins,
            allow_methods=["GET", "POST", "PATCH", "PUT"],
            allow_headers=["Authorization", "Content-Type"],
            allow_credentials=False,
            max_age=600,
        )

    # job CB (ADR 0082): innermost the rate limits, then the security headers and the size limit,
    # outermost the request id, the access line and the counters
    lookup_cache.configure(
        membership_s=settings.membership_cache_s, policy_s=settings.policy_cache_s
    )
    if settings.page_max_inflight or settings.page_read_cache_s:
        app.add_middleware(
            PageGuardMiddleware,
            max_inflight=settings.page_max_inflight,
            cache_s=settings.page_read_cache_s,
            internal_token=app.state.internal_token,
            queue_wait_s=settings.page_queue_wait_s,
            queue_max=settings.page_queue_max,
        )
    if settings.rate_limit_enabled:
        app.add_middleware(
            RateLimitMiddleware,
            trusted_hops=settings.trusted_proxy_hops,
            on_limited=metrics.limit_hit,
        )
    app.add_middleware(
        OriginLockMiddleware,
        secret=(
            settings.origin_lock_secret.get_secret_value() if settings.origin_lock_secret else None
        ),
    )
    app.add_middleware(
        SecurityHeadersMiddleware,
        production=not settings.is_development,
        signed_in=_signed_in(app),
    )
    app.add_middleware(
        ObserveMiddleware,
        metrics=metrics,
        trusted_hops=settings.trusted_proxy_hops,
        server_timing=settings.server_timing_headers,
    )
    if settings.compress_responses:
        app.add_middleware(CompressResponses)   # the outermost: compressed last
    app.include_router(
        build_ops_router(
            metrics, settings.metrics_token.get_secret_value() if settings.metrics_token else None
        )
    )

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(
            status="ok",
            service=SERVICE_NAME,
            version=SERVICE_VERSION,
            environment=settings.api_env,
        )

    app.include_router(tenancy_router)
    app.include_router(
        leadtools_router
    )  # before the generic /leads/{id} routes: /leads/search must not be read as an id
    app.include_router(leads_router)
    app.include_router(research_router)
    app.include_router(evidence_router)
    app.include_router(contacts_by_phone_router)  # before the generic /contacts/{id} routes
    app.include_router(crm_router)
    app.include_router(agent_runs_router)
    app.include_router(enquiries_router)
    app.include_router(quotes_router)
    app.include_router(orders_router)
    app.include_router(followups_router)
    app.include_router(outbox_router)
    app.include_router(visits_router)
    app.include_router(scheduler_router)
    app.include_router(catalogue_router)
    app.include_router(prices_router)
    app.include_router(pricelists_router)
    app.include_router(today_router)
    app.include_router(instant_leads_router)
    app.include_router(assistant_router)
    app.include_router(turns_router)
    app.include_router(voice_router)
    app.include_router(transcribe_router)
    app.include_router(connectors_router)
    app.include_router(webhooks_router)
    app.include_router(billing_webhook_router)
    app.include_router(business_profile_router)
    app.include_router(packs_public_router)
    app.include_router(packs_router)
    app.include_router(custom_fields_router)
    app.include_router(sites_router)
    app.include_router(dues_router)
    app.include_router(ledger_router)
    app.include_router(campaigns_router)
    app.include_router(recurring_router)
    app.include_router(education_router)
    app.include_router(school_sending_router)
    app.include_router(reports_router)
    app.include_router(voice_notes_router)
    app.include_router(own_voice_router)
    app.include_router(billing_plans_router)
    app.include_router(billing_router)
    app.include_router(call_settings_router)
    app.include_router(pricing_public_router)
    app.include_router(pricing_router)
    app.include_router(signup_router)
    app.include_router(signup_claim_router)
    app.include_router(credits_router)
    if settings.is_development:   # what the fake e-mail sender was asked to send (local look only)
        from app.devtools import router as dev_router

        app.include_router(dev_router)
    app.include_router(credits_admin_router)
    app.include_router(admin_router)
    app.include_router(admin_outbound_router)
    app.include_router(admin_numbers_router)
    app.include_router(admin_console_numbers_router)
    app.include_router(notices_admin_router)
    app.include_router(notices_public_router)
    app.include_router(notices_tenant_router)
    app.include_router(privacy_requests_router)
    app.include_router(support_visits_admin_router)
    app.include_router(support_visits_tenant_router)
    app.include_router(admin_plus_router)
    app.include_router(admin_console_stop_router)
    app.include_router(admin_console_accounts_router)
    app.include_router(admin_pauses_router)
    app.include_router(admin_console_staff_router)
    app.include_router(admin_profile_router)   # staff console P1, PR-9 (19 Dec 2026)
    app.include_router(admin_platform_router)   # staff console P1, PR-10 (19 Dec 2026)
    app.include_router(admin_console_more_router)   # staff console P2-A (19 Dec 2026)
    app.include_router(admin_pack_router)   # staff console P2-B (19 Dec 2026)
    app.include_router(admin_defaults_router)   # staff console P2-C (19 Dec 2026)
    app.include_router(launch_public_router)
    app.include_router(signup_ticket_router)
    app.include_router(launch_router)
    app.include_router(real_data_door_router)
    app.include_router(admin_tenant_router)
    app.include_router(assistant_status_router)
    app.include_router(numbers_router)
    app.include_router(sell_lists_router)
    app.include_router(categories_router)
    app.include_router(employee_question_router)
    app.include_router(employee_copy_router)   # (before /employees/{id})
    app.include_router(employees_router)
    app.include_router(employee_own_router)
    app.include_router(channels_router)
    app.include_router(outcomes_router)
    app.include_router(outcomes_customers_router)
    app.include_router(assistant_context_router)
    app.include_router(assistant_knows_router)
    app.include_router(assistant_setup_router)
    app.include_router(assistant_settings_router)
    app.include_router(send_on_request_router)
    app.include_router(signup_bounces_router)
    app.include_router(signup_bounces_public_router)
    app.include_router(wa_providers_router)
    app.include_router(outgoing_router)
    app.include_router(setup_flow_router)
    app.include_router(me_style_router)
    app.include_router(price_asks_router)
    app.include_router(not_answered_router)
    app.include_router(marks_messages_router)
    app.include_router(materials_public_router)
    app.include_router(materials_router)
    app.include_router(deliveries_router)
    app.include_router(accounting_export_router)
    app.include_router(spreadsheet_import_router)
    app.include_router(calendar_member_router)
    app.include_router(calendar_public_router)
    app.include_router(google_calendar_member_router)
    app.include_router(google_calendar_public_router)
    app.include_router(google_contacts_member_router)
    app.include_router(google_contacts_public_router)
    app.include_router(meta_leads_callback_router)
    app.include_router(instagram_callback_router)
    app.include_router(instagram_member_router)
    app.include_router(meta_connect_router)
    app.include_router(meta_leads_webhook_router)
    app.include_router(calendar_in_member_router)
    app.include_router(calendar_in_public_router)
    app.include_router(policy_router)
    app.include_router(privacy_me_router)
    app.include_router(privacy_router)
    app.include_router(dpdp_public_router)
    app.include_router(dpdp_me_router)
    app.include_router(speaking_router)
    app.include_router(phone_kyc_router)
    app.include_router(business_kyc_router)
    app.include_router(phone_numbers_router)
    app.include_router(how_speaks_router)
    app.include_router(bootstrap_router)
    app.include_router(today_summary_router)
    app.include_router(lead_templates_router)
    app.include_router(lead_playbook_router)
    app.include_router(knowledge_router)
    app.include_router(form_template_router)
    app.include_router(form_template_intake_router)
    app.include_router(meta_leads_member_router)   # before /lead-sources/{source_id}/...
    app.include_router(lead_sources_router)
    app.include_router(assistant_work_router)
    app.include_router(talk_training_router)
    app.include_router(enhance_router)
    app.include_router(ai_team_router)
    app.include_router(activity_log_router)
    app.include_router(search_router)
    app.include_router(insights_router)
    app.include_router(timeline_router)
    app.include_router(glance_router)
    app.include_router(developer_router)
    app.include_router(developer_api_router)
    app.include_router(webhooks_out_router)
    app.include_router(support_requests_router)
    app.include_router(help_tickets_router)
    app.include_router(crm_push_router)
    app.include_router(crm_push_public_router)
    app.include_router(connectors_overview_router)
    app.include_router(usage_overview_router)
    app.include_router(notify_out_router)
    app.include_router(commerce_router)
    app.include_router(commerce_public_router)
    app.include_router(developer_v1_router)
    app.include_router(jobs_router)
    app.include_router(jobs_describe_router)
    app.include_router(job_plan_router)
    app.include_router(do_not_call_router)
    app.include_router(job_faq_router)
    app.include_router(sell_router)
    # last of the /jobs routers: `/jobs/{job_id}` must not hide a word path
    app.include_router(job_detail_router)
    app.include_router(job_samples_router)
    app.include_router(job_samples_ops_router)
    app.include_router(lead_profile_router)
    app.include_router(lead_intake_router)
    app.include_router(outreach_router)
    app.include_router(outreach_internal_router)
    app.include_router(tasks_internal_router)
    app.include_router(return_calls_router)
    app.include_router(visit_lists_router)
    app.include_router(tasks_router)
    app.include_router(lead_finder_router)
    app.include_router(calls_router)
    app.include_router(phone_lines_router)
    app.include_router(extra_lines_router)
    app.include_router(compliance_router)
    app.include_router(compliance_admin_router)
    app.include_router(assistant_tools_router)
    app.include_router(phone_inbound_router)
    app.include_router(plivo_router)
    app.include_router(voicelink_router)
    app.include_router(voice_sample_router)
    app.include_router(pronunciation_router)
    app.include_router(activity_router)
    app.include_router(voice_picker_router)
    app.include_router(browser_voice_router)
    app.include_router(auto_reply_router)
    app.include_router(away_reply_router)
    app.include_router(voice_samples_router)
    app.include_router(voice_style_samples_router)
    app.include_router(background_samples_router)
    app.include_router(whatsapp_public_router)
    app.include_router(whatsapp_router)
    app.include_router(team_router)
    app.include_router(team_public_router)
    app.include_router(workspace_router)
    app.include_router(workspace_business_router)
    app.include_router(opening_router)
    app.include_router(notifications_router)
    app.include_router(notifications_me_router)
    app.include_router(suppression_router)
    app.include_router(erasure_router)
    return app


app = create_app()
