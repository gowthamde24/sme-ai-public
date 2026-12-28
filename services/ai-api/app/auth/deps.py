"""FastAPI dependencies: who is calling (Principal) and may they act on this tenant."""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends, Request

from app.agent_runs.wiring import AgentsRuntime
from app.assistant_context.service import ContextService
from app.assistant_settings.service import AssistantSettingsService
from app.auth import lookup_cache
from app.auth.jwt import AuthError, Principal, TokenVerifier
from app.auth.workspace_ids import ensure_in_workspace, request_record_ids
from app.autoreply.repository import AutoReplySwitch
from app.billing import gate
from app.billing.mail import EmailSender
from app.billing.service import BillingService
from app.browser_voice.runtime import BrowserVoice
from app.businessprofile.repository import BusinessProfileRepository
from app.callsettings.service import CallSettingsService
from app.campaigns.repository import CampaignsRepository
from app.catalogue.repository import CatalogueRepository
from app.catalogue.storage import StorageClient
from app.connectors.runtime import Connectors
from app.conversation.preview import CallVoicePreview
from app.crm.repository import CrmRepository
from app.customfields.repository import CustomFieldsRepository
from app.deliveries.repository import DeliveriesRepository
from app.dpdp.runtime import DpdpRuntime
from app.dues.repository import DuesRepository
from app.education.repository import EducationRepository
from app.enquiries.repository import EnquiriesRepository
from app.erasure.repository import ErasureRepository
from app.errors import ApiError, forbidden, mfa_required, not_found, unauthorized
from app.evidence.repository import EvidenceRepository
from app.followups.repository import FollowupsRepository
from app.instant_leads.wiring import InstantLeads
from app.integrations.policy import PolicyVersions
from app.integrations.repository import IntegrationsRepository
from app.jobs.wiring import JobsRuntime
from app.knowledge.service import KnowledgeService
from app.lead_finder.service import LeadFinderService
from app.lead_profile.service import LeadProfileService
from app.lead_sources.service import LeadSourcesService
from app.leads.repository import LeadsRepository
from app.leadspack.service import LeadPlaybookService
from app.leadtools.repository import LeadSearchRepository
from app.marksmessages.service import MarksSendService
from app.materials.repository import MaterialsRepository
from app.notifications.runtime import NotificationsRuntime
from app.orders.repository import OrdersRepository
from app.outbox.adapter import ChannelAdapter
from app.outbox.repository import OutboxRepository
from app.outcomes.repository import OutcomesRepository
from app.outreach.service import OutreachService
from app.ownvoice.service import OwnVoiceService
from app.packs.models import AuthProvidersOut
from app.packs.registry import PackRegistry
from app.packs.repository import PacksRepository
from app.pricelists.repository import PriceListRepository
from app.privacy.policy_gate import PolicyGate
from app.privacy.repository import PrivacyRepository
from app.quotes.repository import QuotesRepository
from app.recurring.repository import RecurringRepository
from app.reports.repository import ReportsRepository
from app.scheduler.repository import SchedulerRepository
from app.sites.repository import SitesRepository
from app.speaking.service import SpeakingService
from app.suppression.keys import KeyRing
from app.suppression.repository import SuppressionRepository
from app.tasks.service import TasksService
from app.team.repository import TeamRepository
from app.telephony.live import LiveCalls
from app.telephony.service import CallsService
from app.tenancy.models import Role, TenantOut
from app.tenancy.repository import TenantRepository
from app.today.repository import TodayRepository
from app.visits.repository import VisitsRepository
from app.voice.interface import VoiceStack
from app.voice_notes.repository import VoiceNotesRepository
from app.voicesample.service import VoiceSampleService
from app.websearch.repository import ResearchUsageRepository
from app.websearch.service import ResearchWeb
from app.whatsapp.runtime import WhatsAppRuntime
from app.workspace.repository import WorkspaceRepository

logger = logging.getLogger("app.auth")


@dataclass(frozen=True)
class Runtime:
    """Wired-up collaborators. Absent when auth is not configured (development only)."""

    verifier: TokenVerifier
    repository: TenantRepository
    crm: CrmRepository
    evidence: EvidenceRepository
    leads: LeadsRepository
    agents: AgentsRuntime | None = None
    erasure: ErasureRepository | None = None
    enquiries: EnquiriesRepository | None = None
    quotes: QuotesRepository | None = None
    orders: OrdersRepository | None = None
    pricelists: PriceListRepository | None = None
    suppression: SuppressionRepository | None = None
    key_ring: KeyRing | None = None
    followups: FollowupsRepository | None = None
    today: TodayRepository | None = None
    instant_leads: InstantLeads | None = None
    outbox: OutboxRepository | None = None
    outbox_adapter: ChannelAdapter | None = None
    # C10: "Open in WhatsApp" and "I sent it" for an approved message
    # (OUTBOX_WHATSAPP; off by default, on in staging)
    outbox_whatsapp: bool = False
    visits: VisitsRepository | None = None
    scheduler: SchedulerRepository | None = None
    catalogue: CatalogueRepository | None = None
    catalogue_storage: StorageClient | None = None
    lead_search: LeadSearchRepository | None = None
    voice: VoiceStack | None = None
    integrations: IntegrationsRepository | None = None
    policies: PolicyVersions | None = None
    privacy: PrivacyRepository | None = None
    policy_gate: PolicyGate | None = None
    whatsapp: WhatsAppRuntime | None = None
    team: TeamRepository | None = None
    workspace: WorkspaceRepository | None = None
    notifications: NotificationsRuntime | None = None
    research_web: ResearchWeb | None = None
    research_usage: ResearchUsageRepository | None = None
    connectors: Connectors | None = None
    business_profile: BusinessProfileRepository | None = None
    # job DT (ADR 0115): sends the notices that follow a sensitive privacy action (None = none)
    mail_sender: EmailSender | None = None
    # RECEIPT_EMAIL on: the worker mails each paid invoice's receipt (not the confirming request)
    receipt_email: bool = False
    public_web_base_url: str | None = None
    mail_reply_to: str | None = None   # MAIL_REPLY_TO: the support address a receipt names
    # job CK: packs and modules (the database), the sign-up cards (the files), custom fields,
    # and which sign-up providers are on
    packs: PacksRepository | None = None
    pack_registry: PackRegistry | None = None
    custom_fields: CustomFieldsRepository | None = None
    auth_providers: AuthProvidersOut | None = None
    # job CN: sites, dues, material quotes, deliveries (each a module of the pack)
    sites: SitesRepository | None = None
    dues: DuesRepository | None = None
    materials: MaterialsRepository | None = None
    deliveries: DeliveriesRepository | None = None
    # job CP: reminder campaigns and the call list (modules campaigns, call_list)
    campaigns: CampaignsRepository | None = None
    # recurring reminders (RECURRING_REMINDERS; None = the routes answer 404)
    recurring: RecurringRepository | None = None
    # job CR: the education pack; no agent or assistant path reads it (children's data)
    education: EducationRepository | None = None
    # job CV: the reports of every pack, in one shape
    reports: ReportsRepository | None = None
    # job CV: voice notes (settings, voices, the spoken disclosure, the fair-use meter)
    voice_notes: VoiceNotesRepository | None = None
    # job DP part 5: the Owner's own voice, made with a recorded consent
    own_voice: OwnVoiceService | None = None
    # job DI: plans and billing (catalogue, usage meters, trial and cancel; the FAKE provider)
    billing: BillingService | None = None
    # job DP part 4: how the assistant behaves on calls, per workspace and per campaign
    call_settings: CallSettingsService | None = None
    # billing v2 (the final pricing, 13 Nov 2026): None unless PRICING_V2 is on
    pricing: Any = None
    # opening sign-up (24 Nov 2026): None unless SIGNUP_OPEN is on
    signup: Any = None
    # the credits top-up (24 Nov 2026): None unless PRICING_V2 is on
    credits: Any = None
    # admin console (Stack19 staff only, 13 Nov 2026): None unless ADMIN_CONSOLE is on
    admin: Any = None
    # the console's buttons and analysis (app/admin/plus.py; ADMIN_ACTIONS, ADMIN_ANALYSIS)
    admin_plus: Any = None
    admin_actions: bool = False
    # the launch switch (14 Dec 2026): the public read, the owner's status and button (app/launch)
    launch: Any = None
    # the sign-up ticket (15 Dec 2026): what a sign-up hook asks for
    signup_ticket: Any = None
    admin_analysis: bool = False
    # the billing webhook's own sign-in (PrincipalSession); None unless configured
    billing_webhook: Any = None
    # the per-provider usage ledger (admin console, 13 Nov 2026): app.ops.usage.UsageRecorder;
    # None when the scheduler account is not configured (nothing is recorded)
    usage: Any = None
    # "My assistant": Not live / In training / Live and the Go live / Pause button
    assistant_status: Any = None
    numbers: Any = None   # the number picker's service; None: its routes answer 503
    number_listing: Any = None   # reads a workspace's own numbers: no picker, no VoiceLink login
    categories: Any = None   # the shop's own categories of what it sells (migration 20261231998866)
    sell_lists: Any = None   # WHAT_YOU_SELL_LISTS: the lists' repository; None: 404
    employees: Any = None   # EMPLOYEES: the repository; None: 404
    employee_copy: bool = False   # EMPLOYEE_COPY: copies of the main assistant; False: 404
    employee_questions: bool = False   # EMPLOYEE_QUESTIONS: questions made from the job; False: 404
    send_on_request: Any = None   # SEND_ON_REQUEST: the repository; None: 404
    call_samples: bool = False   # CALL_SAMPLES: the settings show and take "on_call"
    visit_confirm: bool = False   # VISIT_CONFIRM_WHATSAPP: the setting, the tick, the preview
    me_style: Any = None   # how the assistant talks to ME (per user); None = 404
    setup_flow: Any = None   # SETUP_FLOW: the SetupFlowService; None = off
    outgoing: Any = None   # EMPLOYEES: the call-list service; None = off
    wa_providers: Any = None   # WA_PROVIDERS: the ProviderService; None = off
    signup_bounces: Any = None   # SIGNUP_BOUNCES: the BounceService; None = off
    admin_outbound: Any = None   # staff outbound controls: pause, daily cap, state
    notices: Any = None   # the notice board: staff-written banners (always built)
    privacy_requests: Any = None   # the staff side of privacy requests (always built)
    admin_numbers: Any = None   # staff console: telephony stock and expiry dates
    # staff console P1 numbers (app/admin/console_numbers.py): sender, VoiceLink, the send switch
    console_numbers: Any = None
    support_visits: Any = None   # support asks the Owner for a visit (always built)
    # job DM: outcomes of calls and WhatsApp follow-ups (positive, negative, unclear)
    outcomes: OutcomesRepository | None = None
    # job DM: the AI assistant's settings per workspace (Settings > AI assistant)
    assistant_settings: AssistantSettingsService | None = None
    assistant_context: ContextService | None = None   # job EB: the owner's notes
    assistant_knows: Any = None   # guided setup: phone_fact_pack read with the caller's token
    not_answered: Any = None   # COULD_NOT_ANSWER (app/not_answered); None: 404
    price_asks: Any = None   # owner 15 Nov 2026: "Price asked: <item>"
    # job DP: marks and report messages to guardians from a file that is never stored
    marks_messages: MarksSendService | None = None
    # job DQ part 4 (DPDP): consent, profile, the public grievance and waitlist doors
    dpdp: DpdpRuntime | None = None
    # job DS: how the assistant talks (everyday spoken style per language)
    speaking: SpeakingService | None = None
    # job DR / A1: the lead playbook of a workspace and its knowledge base
    lead_playbook: LeadPlaybookService | None = None
    knowledge: KnowledgeService | None = None
    # job DR / A2: lead imports and live sources
    lead_sources: LeadSourcesService | None = None
    lead_profiles: LeadProfileService | None = None   # job EE: the Lead Desk list with its profile
    # job DR A3: speed to lead and approve once
    outreach: OutreachService | None = None
    # OUTREACH_DIAL_ROUTE: the API side of the worker's speed-to-lead calls (None = 404)
    outreach_dial: Any = None
    visit_lists: Any = None  # RC-VISIT1; None = 404 (VISIT_CALLS off)
    return_calls: Any = None  # the worker's step for people who hung up; None = 404
    task_calls: Any = None  # the worker's step for call lists; None = 404 (TASKS_DIALER empty)
    # job DR B1: "Ask the assistant to do it" (plan, approve once, run, report)
    tasks: TasksService | None = None
    # Lead Finder (ADR 0119): find new businesses, decide, the simulated qualifying call
    lead_finder: LeadFinderService | None = None
    # job assistant-does-the-work A2: chat files, plan cards, action log (assistant_work)
    assistant_work: Any = None
    # job assistant-does-the-work A3: reads a PDF, a Word file or a photo
    # (app/assistant_work/extract.FileReader; None: the file's own text only, no OCR)
    assistant_file_reader: Any = None
    # the editable import preview for people lists (file import v2)
    assistant_import_v2: bool = False
    # which workspaces have it (ASSISTANT_WORK_TENANTS, app/assistant_work/enabled.py):
    # None = every workspace (local, tests), a set = only those
    assistant_work_tenants: frozenset[uuid.UUID] | None = None
    # a workspace's own keys (app/workspace_secrets.WorkspaceSecrets; None: WORKSPACE_SECRETS=off)
    workspace_secrets: Any = None
    # the in-app KYC of a business's phone number (app/phone_kyc); None without a Plivo account
    phone_kyc: Any = None
    # business KYC per VoiceLink client (KYC_PER_CLIENT, Model B); None unless on
    business_kyc: Any = None
    # the public "Talk to us" form is open (CONTACT_FORM); False = the route answers 404
    contact_form: bool = False
    whatsapp_manual_account: bool = False   # WHATSAPP_MANUAL_ACCOUNT (off: 404)
    # the daily allowance of model-backed helpers (migration 991300); None = no limit (tests)
    daily_cap: Any = None
    # a business's own phone number (app/phone_numbers); None unless the provider is on
    phone_numbers: Any = None
    # how the assistant talks on calls (app/talk_training: the Owner's training)
    talk_training: Any = None
    # My AI team v2 (app/ai_team: the day view and the panels, one database read)
    ai_team: Any = None
    # Everything it did and Limits (app/activity: timeline, limits, tighten-only)
    activity: Any = None
    # the ⌘K palette's search (app/search: one database read, the caller's own RLS)
    search: Any = None
    # IA step 1: the performance summary and the usage by AI employee (app/insights)
    insights: Any = None
    timeline: Any = None   # app v4: one customer's timeline (app/timeline)
    glance: Any = None   # app v4: money at a glance, low stock (app/glance)
    # the developer API (app/developer_api.DeveloperApi)
    # None: DEVELOPER_API=off, every route answers 404
    developer_api: Any = None
    # outbound webhooks (app/webhooks_out.WebhooksOut)
    # None: WEBHOOKS_OUT=off, every route answers 404
    webhooks_out: Any = None
    # results into a business's own CRM or sheet (app/crm_push.CrmPush)
    # None: CRM_PUSH=off, every route answers 404
    crm_push: Any = None
    # "Have us set it up" (app/support_requests.SupportRequests)
    # None: SUPPORT_REQUESTS=off, every route answers 404
    support_requests: Any = None
    # "Get help" (app/support_requests/help.py); None: HELP_TICKETS=off, every route answers 404
    help_tickets: Any = None
    # Google Contacts, one read for the Files import (app/google_contacts.GoogleContactsService)
    # None: GOOGLE_CONTACTS_IMPORT=off or something it needs is missing, every route answers 404
    google_contacts: Any = None
    # commerce (Shopify, WooCommerce), notifications out (Slack, Telegram, Teams), calendars in
    # (Calendly, Cal.com, Outlook): each is None unless its switch is on
    commerce: Any = None
    notify_out: Any = None
    calendar_in: Any = None
    # Jobs (app/jobs): the flags and the pack files; None: JOBS=off, every /jobs route answers 404
    jobs: JobsRuntime | None = None
    calls: CallsService | None = None
    live_calls: LiveCalls | None = None
    # calls across API instances (CALL_COORDINATION): None with one instance
    call_commands: Any = None
    # job DS: the voice picker's listening sample (one short clip, cached, capped)
    voice_sample: VoiceSampleService | None = None
    # job voice-picker: the opening line in the chosen voice; None = no preview here
    call_voice: CallVoicePreview | None = None
    # job DV: talk to the assistant in the browser (a WebSocket); None = off
    browser_voice: BrowserVoice | None = None
    usage_overview: bool = False   # USAGE_OVERVIEW=on: GET usage/overview
    # inbound calls on the Exotel sandbox (app.telephony.inbound_routes.InboundService); None = off
    phone_inbound: Any = None
    # job DY: the Owner's switch for automatic WhatsApp replies; None = not available here
    auto_reply: AutoReplySwitch | None = None
    away_reply: Any = None   # the "assistant is away" reply (app/awayreply)
    # Google Calendar 2-way sync (app/google_calendar); None = not configured
    google_calendar: Any = None
    # extra lines: more "calls at once" for a workspace (app/extra_lines)
    # None: EXTRA_LINES=off, every route answers 404
    extra_lines: Any = None
    # the lawyer's opinion (25 Nov 2026): number usage statement, registered consent,
    # complaints (app/compliance)
    compliance: Any = None


@dataclass(frozen=True)
class TenantContext:
    principal: Principal
    tenant: TenantOut
    role: Role


def get_runtime(request: Request) -> Runtime:
    runtime: Runtime | None = getattr(request.app.state, "runtime", None)
    if runtime is None:
        # Fail closed: never serve tenant data without a configured verifier.
        raise ApiError(503, "auth_not_configured", "Authentication is not configured.")
    return runtime


RuntimeDep = Annotated[Runtime, Depends(get_runtime)]


def get_principal(request: Request, runtime: RuntimeDep) -> Principal:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise unauthorized()
    try:
        return runtime.verifier.verify(token.strip())
    except AuthError as exc:
        logger.warning("token rejected: %s", exc)  # reason only, never the token
        raise unauthorized() from exc


# job DI / DP part 3: what a read-only workspace may still do, and what spends, is decided in
# ONE place (app/billing/gate.py); this dependency is the only door to a tenant's address


def _second_factor_on(runtime: Runtime, principal: Principal) -> bool:
    """Did the person turn the authenticator on? Only a sensitive action on a session that has not
    entered a code asks the database; if it cannot be asked the answer is yes (fail closed)."""
    if runtime.workspace is None:
        return True
    try:
        status = runtime.workspace.account_security(principal.token)
        return status.get("second_factor_on") is not False
    except Exception:
        logger.warning("second factor status unavailable: asking for the code")
        return True


def require_tenant_role(*allowed: Role, strong: bool = False) -> Callable[..., TenantContext]:
    """Dependency factory. No roles given = any member of the tenant.

    `strong=True` (ADR 0016, changed by ADR 0115): an Owner or Admin who turned the authenticator
    on must have entered the code in this session (aal2); one who did not is never asked. It is
    checked AFTER the role, so a caller who may not do the action at all gets the plain 403 and
    nothing about their session level. Sales and Viewers are never asked.

    Unknown, malformed and foreign tenant ids all give the same 404, so a caller cannot probe for
    existence. A member whose role is too low gets 403: they already know the tenant exists.
    """

    def dependency(
        tenant_id: str,
        request: Request,
        principal: Annotated[Principal, Depends(get_principal)],
        runtime: RuntimeDep,
        record_ids: Annotated[list[uuid.UUID], Depends(request_record_ids)],
    ) -> TenantContext:
        try:
            parsed = uuid.UUID(tenant_id)
        except ValueError:
            raise not_found() from None
        # a READ may use a short memory of the lookup (lookup_cache: off unless set);
        # a write and a second-factor action always ask the database
        remembered = request.method in ("GET", "HEAD") and not strong
        member_key = (str(principal.user_id), str(parsed))
        membership = lookup_cache.MEMBERSHIP.get(member_key) if remembered else None
        if membership is None:
            began = time.monotonic()
            membership = runtime.repository.get_membership(
                principal.token, principal.user_id, parsed
            )
            took = time.monotonic() - began
            if took > 1.0:   # 12 Nov 2026: reads after idle took 8 to 10 s; was it this step?
                log = logging.getLogger("app.auth")
                log.warning("slow lookup: membership ms=%d", round(took * 1000))
            if membership is not None and remembered:
                lookup_cache.MEMBERSHIP.put(member_key, membership)
        if membership is None:
            raise not_found()
        if allowed and membership.role not in allowed:
            raise forbidden()
        # a record of ANOTHER workspace of this person is never opened or changed through this
        # address (app/auth/workspace_ids.py; fails closed)
        ensure_in_workspace(runtime.repository, principal.token, parsed, record_ids)
        kind = gate.classify(request.method, gate.tail_of(request.url.path, tenant_id))
        if runtime.billing is not None and kind != "read":
            # job DI / DP part 3: a workspace whose trial ended unpaid is read-only (viewing,
            # signing in and exporting stay; every change, send, AI and call stops); one still
            # waiting for WhatsApp holds the sends, AI and calls. "full" while the switch is off.
            runtime.billing.ensure(principal.token, parsed, kind)
        if strong and membership.role in (Role.OWNER, Role.ADMIN) and principal.aal != "aal2":
            # ADR 0115: the authenticator is optional. A person who turned it on enters the code
            # once per sign-in session; this session has not: ask. (Nobody else is ever asked.)
            if _second_factor_on(runtime, principal):
                raise mfa_required("second_factor")
        if runtime.policy_gate is not None:
            # job BN: a changed terms or privacy version must be accepted first (POLICY_ENFORCE)
            user = str(principal.user_id)
            if not (remembered and lookup_cache.POLICY.get(user)):
                began = time.monotonic()
                runtime.policy_gate.check(runtime.integrations, principal.token, user)
                took = time.monotonic() - began
                if took > 1.0:
                    log = logging.getLogger("app.auth")
                    log.warning("slow lookup: terms ms=%d", round(took * 1000))
                if remembered:
                    lookup_cache.POLICY.put(user, True)
        return TenantContext(principal=principal, tenant=membership.tenant, role=membership.role)

    return dependency


PrincipalDep = Annotated[Principal, Depends(get_principal)]
AnyMember = Annotated[TenantContext, Depends(require_tenant_role())]
OwnerOrAdmin = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN))]
