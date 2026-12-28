"""In-memory TenantRepository that mimics what RLS exposes to the caller, plus app wiring."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from fastapi.testclient import TestClient

from app.agent_runs.wiring import AgentsRuntime
from app.auth.deps import Runtime
from app.auth.jwt import StaticKeyProvider, TokenVerifier
from app.catalogue.repository import CatalogueRepository
from app.catalogue.storage import StorageClient
from app.config import Settings
from app.enquiries.repository import EnquiriesRepository
from app.erasure.repository import ErasureRepository
from app.followups.repository import FollowupsRepository
from app.leadtools.repository import LeadSearchRepository
from app.main import create_app
from app.orders.repository import OrdersRepository
from app.outbox.adapter import ChannelAdapter
from app.outbox.repository import OutboxRepository
from app.pricelists.repository import PriceListRepository
from app.quotes.repository import QuotesRepository
from app.scheduler.repository import SchedulerRepository
from app.suppression.keys import KeyRing
from app.suppression.repository import SuppressionRepository
from app.tenancy.models import (
    AccountSetupOut,
    AccountSetupResultOut,
    AuditEventListOut,
    AuditEventOut,
    MemberListOut,
    MemberOut,
    MembershipOut,
    MeOut,
    Role,
    TenantOut,
    TenantPlanOut,
)
from app.tenancy.repository import RepositoryError
from app.today.repository import TodayRepository
from app.visits.repository import VisitsRepository
from tests.keys import AUDIENCE, ISSUER, claims, make_ec_key, mint

KEY = make_ec_key()
TEST_REQUEST_ID = "test-request-0001"

TENANT_A = TenantOut(id=uuid.UUID(int=0xA), name="Tenant A", slug="tenant-a")
TENANT_B = TenantOut(id=uuid.UUID(int=0xB), name="Tenant B", slug="tenant-b")

USERS = {
    name: uuid.UUID(int=0x1000 + i)
    for i, name in enumerate(["a_owner", "a_admin", "a_sales", "a_viewer", "b_owner", "outsider"])
}


@dataclass
class FakeRepository:
    """Returns only what the calling user may see, like RLS. Records the token it was given."""

    memberships: dict[tuple[uuid.UUID, uuid.UUID], Role] = field(default_factory=dict)
    tenants: dict[uuid.UUID, TenantOut] = field(default_factory=dict)
    tokens_seen: list[str] = field(default_factory=list)
    membership_lookups: list[tuple[uuid.UUID, uuid.UUID]] = field(default_factory=list)
    record_owner: dict[uuid.UUID, uuid.UUID] = field(default_factory=dict)
    workspace_checks: list[tuple[uuid.UUID, list[uuid.UUID]]] = field(default_factory=list)
    raise_on_next: RepositoryError | None = None
    created: dict[str, tuple[uuid.UUID, TenantOut]] = field(default_factory=dict)
    plans: dict[uuid.UUID, TenantPlanOut] = field(default_factory=dict)
    assistant_names: dict[uuid.UUID, str] = field(default_factory=dict)
    # job AD / D2: per user (the token's sub), what is left to do; every complete_setup call
    setups: dict[uuid.UUID, AccountSetupOut] = field(default_factory=dict)
    setup_calls: list[tuple[str, str]] = field(default_factory=list)

    def _maybe_raise(self) -> None:
        if self.raise_on_next is not None:
            err, self.raise_on_next = self.raise_on_next, None
            raise err

    def get_me(self, token: str, user_id: uuid.UUID) -> MeOut:
        self.tokens_seen.append(token)
        self._maybe_raise()
        return MeOut(
            user_id=user_id,
            memberships=[
                MembershipOut(tenant=self.tenants[t], role=r)
                for (u, t), r in self.memberships.items()
                if u == user_id
            ],
        )

    def get_membership(
        self, token: str, user_id: uuid.UUID, tenant_id: uuid.UUID
    ) -> MembershipOut | None:
        self.tokens_seen.append(token)
        self.membership_lookups.append((user_id, tenant_id))
        self._maybe_raise()
        role = self.memberships.get((user_id, tenant_id))
        return MembershipOut(tenant=self.tenants[tenant_id], role=role) if role else None

    def ids_outside_workspace(
        self, token: str, tenant_id: uuid.UUID, ids: list[uuid.UUID]
    ) -> bool:
        """The database function, as far as the fake knows records (`record_owner`)."""
        self.workspace_checks.append((tenant_id, list(ids)))
        self._maybe_raise()
        user = self._sub(token)
        mine = {t for (u, t) in self.memberships if u == user}
        return any(self.record_owner.get(i) in mine - {tenant_id} for i in ids)

    def create_tenant(self, token: str, name: str, slug: str) -> TenantOut:
        self.tokens_seen.append(token)
        self._maybe_raise()
        if slug in self.created:
            return self.created[slug][1]
        tenant = TenantOut(id=uuid.uuid4(), name=name, slug=slug)
        self.created[slug] = (uuid.uuid4(), tenant)
        return tenant

    @staticmethod
    def _sub(token: str) -> uuid.UUID:
        import jwt  # the fake trusts nothing; it only needs to know whose token this is

        return uuid.UUID(str(jwt.decode(token, options={"verify_signature": False})["sub"]))

    def get_account_setup(self, token: str) -> AccountSetupOut:
        self.tokens_seen.append(token)
        self._maybe_raise()
        return self.setups.get(self._sub(token)) or AccountSetupOut(
            state="none", tenant_id=None, business_name=None
        )

    def complete_setup(
        self, token: str, business_type: str, language: str
    ) -> AccountSetupResultOut:
        self.tokens_seen.append(token)
        self._maybe_raise()
        self.setup_calls.append((business_type, language))
        user = self._sub(token)
        current = self.setups.get(user)
        if current is not None and current.state == "done" and current.tenant_id is not None:
            return AccountSetupResultOut(tenant_id=current.tenant_id, created=False)
        tenant_id = uuid.uuid4()
        self.setups[user] = AccountSetupOut(state="done", tenant_id=tenant_id, business_name=None)
        return AccountSetupResultOut(tenant_id=tenant_id, created=True)

    def get_plan(self, token: str, tenant_id: uuid.UUID) -> TenantPlanOut:
        self.tokens_seen.append(token)
        self._maybe_raise()
        return self.plans.get(tenant_id) or TenantPlanOut(
            plan="free_trial",
            workspace_limit=1,
            trial_started_at=datetime(2026, 10, 1, 9, 0, tzinfo=UTC),
        )

    def get_assistant_name(self, token: str, tenant_id: uuid.UUID) -> str | None:
        self.tokens_seen.append(token)
        self._maybe_raise()
        return self.assistant_names.get(tenant_id)

    def list_members(self, token: str, tenant_id: uuid.UUID) -> MemberListOut:
        self.tokens_seen.append(token)
        self._maybe_raise()
        return MemberListOut(
            members=[
                MemberOut(user_id=u, role=r, display_name=None)
                for (u, t), r in self.memberships.items()
                if t == tenant_id
            ]
        )

    def list_audit_events(
        self, token: str, tenant_id: uuid.UUID, *, limit: int, before_id: int | None
    ) -> AuditEventListOut:
        self.tokens_seen.append(token)
        self._maybe_raise()
        event = AuditEventOut(
            id=1,
            actor_user_id=None,
            actor_type="system",
            action="tenant.create",
            entity_type="tenant",
            entity_id=tenant_id,
            old_values=None,
            new_values={"name": "Tenant A"},
            request_id=None,
            created_at=datetime(2026, 1, 1, tzinfo=UTC),
        )
        return AuditEventListOut(events=[event], next_before_id=None)


def seeded_repository() -> FakeRepository:
    repo = FakeRepository(tenants={TENANT_A.id: TENANT_A, TENANT_B.id: TENANT_B})
    repo.memberships = {
        (USERS["a_owner"], TENANT_A.id): Role.OWNER,
        (USERS["a_admin"], TENANT_A.id): Role.ADMIN,
        (USERS["a_sales"], TENANT_A.id): Role.SALES,
        (USERS["a_viewer"], TENANT_A.id): Role.VIEWER,
        (USERS["b_owner"], TENANT_B.id): Role.OWNER,
    }
    return repo


def make_client(
    repo: FakeRepository | None = None,
    crm: FakeCrmRepository | None = None,
    evidence: FakeEvidenceRepository | None = None,
    leads: FakeLeadsRepository | None = None,
    agents: AgentsRuntime | None = None,
    erasure: ErasureRepository | None = None,
    enquiries: EnquiriesRepository | None = None,
    quotes: QuotesRepository | None = None,
    orders: OrdersRepository | None = None,
    pricelists: PriceListRepository | None = None,
    suppression: SuppressionRepository | None = None,
    key_ring: KeyRing | None = None,
    followups: FollowupsRepository | None = None,
    today: TodayRepository | None = None,
    outbox: OutboxRepository | None = None,
    outbox_adapter: ChannelAdapter | None = None,
    outbox_whatsapp: bool = False,
    visits: VisitsRepository | None = None,
    scheduler: SchedulerRepository | None = None,
    catalogue: CatalogueRepository | None = None,
    catalogue_storage: StorageClient | None = None,
    lead_search: LeadSearchRepository | None = None,
    voice: Any = None,
    integrations: Any = None,
    policies: Any = None,
    privacy: Any = None,
    policy_gate: Any = None,
    whatsapp: Any = None,
    team: Any = None,
    workspace: Any = None,
    mail_sender: Any = None,
    notifications: Any = None,
    research_web: Any = None,
    research_usage: Any = None,
    connectors: Any = None,
    business_profile: Any = None,
    packs: Any = None,
    pack_registry: Any = None,
    custom_fields: Any = None,
    auth_providers: Any = None,
    sites: Any = None,
    dues: Any = None,
    materials: Any = None,
    deliveries: Any = None,
    campaigns: Any = None,
    recurring: Any = None,
    education: Any = None,
    reports: Any = None,
    voice_notes: Any = None,
    dpdp: Any = None,
    speaking: Any = None,
    lead_playbook: Any = None,
    knowledge: Any = None,
    lead_sources: Any = None,
    instant_leads: Any = None,
    outreach: Any = None,
    outreach_dial: Any = None,
    tasks: Any = None,
    calls: Any = None,
    live_calls: Any = None,
    voice_sample: Any = None,
    call_voice: Any = None,
    browser_voice: Any = None,
    auto_reply: Any = None,
    away_reply: Any = None,
    own_voice: Any = None,
    billing: Any = None,
    call_settings: Any = None,
    pricing: Any = None,
    signup: Any = None,
    business_kyc: Any = None,
    credits: Any = None,
    admin: Any = None,
    admin_plus: Any = None,
    admin_actions: bool = False,
    launch: Any = None,
    admin_analysis: bool = False,
    billing_webhook: Any = None,
    usage: Any = None,
    assistant_status: Any = None,
    numbers: Any = None,
    number_listing: Any = None,
    extra_lines: Any = None,
    compliance: Any = None,
    sell_lists: Any = None,
    categories: Any = None,
    employees: Any = None,
    employee_copy: bool = False,
    employee_questions: bool = False,
    send_on_request: Any = None,
    call_samples: bool = False,
    visit_confirm: bool = False,
    signup_bounces: Any = None,
    notices: Any = None,
    admin_outbound: Any = None,
    privacy_requests: Any = None,
    admin_numbers: Any = None,
    console_numbers: Any = None,
    support_visits: Any = None,
    wa_providers: Any = None,
    outgoing: Any = None,
    setup_flow: Any = None,
    me_style: Any = None,
    phone_kyc: Any = None,
    phone_numbers: Any = None,
    outcomes: Any = None,
    assistant_settings: Any = None,
    assistant_context: Any = None,
    assistant_knows: Any = None,
    price_asks: Any = None,
    lead_profiles: Any = None,
    marks_messages: Any = None,
    lead_finder: Any = None,
    assistant_work: Any = None,
    assistant_file_reader: Any = None,
    assistant_import_v2: bool = False,
    assistant_work_tenants: frozenset[uuid.UUID] | None = None,
    talk_training: Any = None,
    ai_team: Any = None,
    activity: Any = None,
    search: Any = None,
    insights: Any = None,
    timeline: Any = None,
    glance: Any = None,
    developer_api: Any = None,
    webhooks_out: Any = None,
    crm_push: Any = None,
    support_requests: Any = None,
    help_tickets: Any = None,
    mail_reply_to: str | None = None,
    jobs: Any = None,
    phone_inbound: Any = None,
    rate_limit: bool = False,
) -> tuple[TestClient, FakeRepository]:
    repo = repo or seeded_repository()
    verifier = TokenVerifier(
        issuer=ISSUER,
        audience=AUDIENCE,
        algorithms=("ES256",),
        asymmetric_keys=StaticKeyProvider(KEY.public_key()),
        hs256_secret=None,
    )
    app = create_app(
        Settings(_env_file=None, api_env="development", rate_limit_enabled=rate_limit),  # type: ignore[call-arg]
        runtime=Runtime(
            verifier=verifier,
            repository=repo,
            crm=crm or FakeCrmRepository(),
            evidence=evidence or FakeEvidenceRepository(),
            leads=leads or FakeLeadsRepository(),
            agents=agents,
            erasure=erasure,
            enquiries=enquiries,
            quotes=quotes,
            orders=orders,
            pricelists=pricelists,
            suppression=suppression,
            key_ring=key_ring,
            followups=followups,
            today=today,
            outbox=outbox,
            outbox_adapter=outbox_adapter,
            outbox_whatsapp=outbox_whatsapp,
            visits=visits,
            scheduler=scheduler,
            catalogue=catalogue,
            catalogue_storage=catalogue_storage,
            lead_search=lead_search,
            voice=voice,
            integrations=integrations,
            policies=policies,
            privacy=privacy,
            policy_gate=policy_gate,
            whatsapp=whatsapp,
            whatsapp_manual_account=True,   # tests set accounts up by hand
            team=team,
            workspace=workspace,
            mail_sender=mail_sender,
            notifications=notifications,
            research_web=research_web,
            research_usage=research_usage,
            connectors=connectors,
            business_profile=business_profile,
            packs=packs,
            pack_registry=pack_registry,
            custom_fields=custom_fields,
            auth_providers=auth_providers,
            sites=sites,
            dues=dues,
            materials=materials,
            deliveries=deliveries,
            campaigns=campaigns,
            recurring=recurring,
            education=education,
            reports=reports,
            voice_notes=voice_notes,
            dpdp=dpdp,
            speaking=speaking,
            lead_playbook=lead_playbook,
            knowledge=knowledge,
            lead_sources=lead_sources,
            instant_leads=instant_leads,
            outreach=outreach,
            outreach_dial=outreach_dial,
            lead_finder=lead_finder,
            assistant_work=assistant_work,
            assistant_file_reader=assistant_file_reader,
            assistant_import_v2=assistant_import_v2,
            assistant_work_tenants=assistant_work_tenants,
            talk_training=talk_training,
            ai_team=ai_team,
            activity=activity,
            search=search,
            insights=insights,
            timeline=timeline,
            glance=glance,
            developer_api=developer_api,
            webhooks_out=webhooks_out,
            crm_push=crm_push,
            support_requests=support_requests,
            help_tickets=help_tickets,
            mail_reply_to=mail_reply_to,
            jobs=jobs,
            phone_inbound=phone_inbound,
            tasks=tasks,
            calls=calls,
            live_calls=live_calls,
            voice_sample=voice_sample,
            call_voice=call_voice,
            browser_voice=browser_voice,
            auto_reply=auto_reply,
            away_reply=away_reply,
            own_voice=own_voice,
            billing=billing,
            call_settings=call_settings,
            pricing=pricing,
            signup=signup,
            business_kyc=business_kyc,
            credits=credits,
            admin=admin,
            admin_plus=admin_plus,
            admin_actions=admin_actions,
            launch=launch,
            admin_analysis=admin_analysis,
            billing_webhook=billing_webhook,
            usage=usage,
            assistant_status=assistant_status,
            numbers=numbers,
            number_listing=number_listing,
            extra_lines=extra_lines,
            compliance=compliance,
            sell_lists=sell_lists,
            categories=categories,
            employees=employees,
            employee_copy=employee_copy,
            employee_questions=employee_questions,
            send_on_request=send_on_request,
            call_samples=call_samples,
            visit_confirm=visit_confirm,
            signup_bounces=signup_bounces,
            notices=notices,
            admin_outbound=admin_outbound,
            privacy_requests=privacy_requests,
            admin_numbers=admin_numbers,
            console_numbers=console_numbers,
            support_visits=support_visits,
            wa_providers=wa_providers,
            outgoing=outgoing,
            setup_flow=setup_flow,
            me_style=me_style,
            phone_kyc=phone_kyc,
            phone_numbers=phone_numbers,
            outcomes=outcomes,
            assistant_settings=assistant_settings,
            assistant_context=assistant_context,
            assistant_knows=assistant_knows,
            price_asks=price_asks,
            lead_profiles=lead_profiles,
            marks_messages=marks_messages,
        ),
    )
    # a FIXED request id on every request: the error body carries it, and the tests that prove two
    # refusals are byte-identical (foreign tenant, unknown tenant) must not differ in it
    return TestClient(app, headers={"x-request-id": TEST_REQUEST_ID}), repo


def auth(user: str | uuid.UUID, **overrides: Any) -> dict[str, str]:
    sub = USERS[user] if isinstance(user, str) else user
    return {"Authorization": "Bearer " + mint(KEY, claims(str(sub), **overrides))}


# ============================================================================ CRM fake
import datetime as _dt  # noqa: E402
from typing import Any as _Any  # noqa: E402

from app.crm.models import Page, decode_cursor  # noqa: E402,F401
from app.crm.repository import (  # noqa: E402
    ENTITIES,
    ConflictError,
    NotFoundError,
    payload_matches,
)

_SERVER_DEFAULTS: dict[str, dict[str, _Any]] = {
    "companies": {
        "type": "prospect",
        "website": None,
        "gstin": None,
        "country": None,
        "region": None,
        "city": None,
        "industry": None,
        "tags": [],
    },
    "contacts": {
        "company_id": None,
        "email": None,
        "phone": None,
        "job_title": None,
        "email_consent": "unknown",
        "whatsapp_consent": "unknown",
        "phone_consent": "unknown",
        "suppressed_at": None,
        "suppression_reason": None,
    },
    "products": {
        "description": None,
        "unit": None,
        "category": None,
        "attributes": {},
        "active": True,
    },
    "leads": {
        "company_id": None,
        "contact_id": None,
        "owner_user_id": None,
        "status": "new",
        "source": None,
        "disqualified_reason": None,
    },
    "opportunities": {
        "contact_id": None,
        "lead_id": None,
        "owner_user_id": None,
        "status": "open",
        "lost_reason": None,
        "closed_at": None,
    },
}


class FakeCrmRepository:
    """In-memory CrmRepository: just enough behaviour to exercise the routes (the integration
    suite exercises the real database rules)."""

    def __init__(self) -> None:
        self.rows: dict[tuple[str, uuid.UUID], dict[uuid.UUID, _Any]] = {}
        self.tokens_seen: list[str] = []
        self.calls: list[tuple[str, str]] = []
        self._tick = 0
        self.rpc_error: Exception | None = None
        self.claims: dict[tuple[uuid.UUID, uuid.UUID], list[dict[str, _Any]]] = {}

    def seed_claim(
        self, tenant_id: uuid.UUID, company_id: uuid.UUID, predicate: str, value: str
    ) -> None:
        """A researched / imported fact about a company (newest last)."""
        self.claims.setdefault((tenant_id, company_id), []).append(
            {
                "id": str(uuid.uuid4()),
                "company_id": str(company_id),
                "predicate": predicate,
                "value": value,
                "confidence": "unverified",
            }
        )

    def _store(self, entity: str, tenant_id: uuid.UUID) -> dict[uuid.UUID, _Any]:
        return self.rows.setdefault((entity, tenant_id), {})

    def seed(self, entity: str, tenant_id: uuid.UUID, row_id: uuid.UUID, **fields: _Any) -> _Any:
        row, _ = self.create_row("seed", entity, tenant_id, {"id": str(row_id), **fields})
        return row

    def list_rows(
        self,
        token: str,
        entity: str,
        tenant_id: uuid.UUID,
        *,
        limit: int,
        cursor: tuple[str, uuid.UUID] | None,
        q: str | None,
        include_archived: bool,
    ) -> _Any:
        self.tokens_seen.append(token)
        self.calls.append(("list", entity))
        rows = sorted(
            self._store(entity, tenant_id).values(),
            key=lambda r: (r.created_at, r.id),
            reverse=True,
        )
        if not include_archived:
            rows = [r for r in rows if r.archived_at is None]
        if cursor is not None:
            c_at, c_id = cursor
            rows = [r for r in rows if (r.created_at.isoformat(), str(r.id)) < (c_at, str(c_id))]
        if q:
            rows = [r for r in rows if q.lower() in r.name.lower()]
        from app.crm.models import encode_cursor

        page = rows[:limit]
        nxt = encode_cursor(page[-1].created_at, page[-1].id) if len(rows) > limit else None
        return Page[_Any](items=page, next_cursor=nxt)

    def get_row(
        self, token: str, entity: str, tenant_id: uuid.UUID, row_id: uuid.UUID
    ) -> _Any | None:
        self.tokens_seen.append(token)
        self.calls.append(("get", entity))
        return self._store(entity, tenant_id).get(row_id)

    def create_row(
        self, token: str, entity: str, tenant_id: uuid.UUID, payload: dict[str, _Any]
    ) -> tuple[_Any, bool]:
        self.tokens_seen.append(token)
        self.calls.append(("create", entity))
        rid = uuid.UUID(payload["id"])
        existing = self._store(entity, tenant_id).get(rid)
        if existing is not None:
            if payload_matches(payload, existing.model_dump(mode="json")):
                return existing, False
            raise ConflictError("23505")
        if any(rid in rows for (e, t), rows in self.rows.items() if e == entity and t != tenant_id):
            raise ConflictError("23505")  # another tenant's id: the same generic conflict
        self._tick += 1
        base = {
            "id": rid,
            "created_by": None,
            "created_via": "manual",
            "created_at": _dt.datetime(2026, 1, 1, tzinfo=_dt.UTC)
            + _dt.timedelta(seconds=self._tick),
            "updated_at": _dt.datetime(2026, 1, 1, tzinfo=_dt.UTC),
            "archived_at": None,
            **_SERVER_DEFAULTS[entity],
            **{k: v for k, v in payload.items() if k not in ("id", "tenant_id")},
        }
        row = ENTITIES[entity].out.model_validate(base)
        self._store(entity, tenant_id)[rid] = row
        return row, True

    def update_row(
        self,
        token: str,
        entity: str,
        tenant_id: uuid.UUID,
        row_id: uuid.UUID,
        changes: dict[str, _Any],
    ) -> _Any:
        self.tokens_seen.append(token)
        self.calls.append(("update", entity))
        row = self._store(entity, tenant_id).get(row_id)
        if row is None:
            raise NotFoundError("x")
        updated = ENTITIES[entity].out.model_validate({**row.model_dump(mode="json"), **changes})
        self._store(entity, tenant_id)[row_id] = updated
        return updated

    def set_archived(
        self, token: str, entity: str, tenant_id: uuid.UUID, row_id: uuid.UUID, archived: bool
    ) -> _Any:
        stamp = _dt.datetime(2026, 2, 1, tzinfo=_dt.UTC).isoformat() if archived else None
        return self.update_row(token, entity, tenant_id, row_id, {"archived_at": stamp})

    def list_claims(
        self, token: str, tenant_id: uuid.UUID, *, company_id: uuid.UUID
    ) -> list[dict[str, _Any]]:
        self.tokens_seen.append(token)
        self.calls.append(("claims", "list"))
        return list(reversed(self.claims.get((tenant_id, company_id), [])))  # newest first

    def consent_rpc(self, token: str, function: str, args: dict[str, _Any]) -> uuid.UUID | None:
        self.tokens_seen.append(token)
        self.calls.append(("rpc", function))
        self.last_rpc = (function, args)
        if self.rpc_error is not None:
            raise self.rpc_error
        tenant, contact = uuid.UUID(args["p_tenant_id"]), uuid.UUID(args["p_contact_id"])
        if contact not in self._store("contacts", tenant):
            raise NotFoundError("P0002")
        return uuid.uuid4()


# ============================================================================ evidence fake
from app.evidence.models import (  # noqa: E402
    HUMAN_PROVIDER,
    EvidenceLinkOut,
    derive_link_id,
)
from app.evidence.repository import retry_matches  # noqa: E402


class FakeEvidenceRepository:
    """In-memory EvidenceRepository (links with the evidence embedded), per tenant. Cross-tenant
    ids behave like RLS: invisible, and the same generic conflict on create."""

    def __init__(self) -> None:
        self.links: dict[uuid.UUID, dict[uuid.UUID, EvidenceLinkOut]] = {}
        self.targets: dict[
            uuid.UUID, tuple[uuid.UUID, str, uuid.UUID]
        ] = {}  # link -> (tenant, kind, target)
        self.tokens_seen: list[str] = []
        self.calls: list[str] = []
        self.payloads: list[dict[str, _Any]] = []
        self._tick = 0
        self.error: Exception | None = None

    def _store(self, tenant_id: uuid.UUID) -> dict[uuid.UUID, EvidenceLinkOut]:
        return self.links.setdefault(tenant_id, {})

    def _maybe_raise(self) -> None:
        if self.error is not None:
            err, self.error = self.error, None
            raise err

    def list_for_target(
        self,
        token: str,
        tenant_id: uuid.UUID,
        target_kind: str,
        target_id: uuid.UUID,
        *,
        limit: int,
        cursor: tuple[str, uuid.UUID] | None,
        include_archived: bool,
    ) -> _Any:
        self.tokens_seen.append(token)
        self.calls.append("list")
        self._maybe_raise()
        rows = [
            link
            for link_id, link in self._store(tenant_id).items()
            if self.targets[link_id][1:] == (target_kind, target_id)
        ]
        rows.sort(key=lambda r: (r.created_at, r.id), reverse=True)
        if not include_archived:
            rows = [r for r in rows if r.archived_at is None and r.evidence.archived_at is None]
        if cursor is not None:
            c_at, c_id = cursor
            rows = [r for r in rows if (r.created_at.isoformat(), str(r.id)) < (c_at, str(c_id))]
        from app.crm.models import encode_cursor

        page = rows[:limit]
        nxt = encode_cursor(page[-1].created_at, page[-1].id) if len(rows) > limit else None
        return Page[EvidenceLinkOut](items=page, next_cursor=nxt)

    def get_link(
        self, token: str, tenant_id: uuid.UUID, link_id: uuid.UUID
    ) -> EvidenceLinkOut | None:
        self.tokens_seen.append(token)
        self.calls.append("get")
        self._maybe_raise()
        return self._store(tenant_id).get(link_id)

    def create_for_target(
        self,
        token: str,
        tenant_id: uuid.UUID,
        target_kind: str,
        target_id: uuid.UUID,
        payload: dict[str, _Any],
    ) -> tuple[EvidenceLinkOut, bool]:
        self.tokens_seen.append(token)
        self.calls.append("create")
        self.payloads.append(payload)
        self._maybe_raise()
        evidence_id = uuid.UUID(payload["id"])
        link_id = derive_link_id(evidence_id, target_kind, target_id)
        existing = self._store(tenant_id).get(link_id)
        if existing is not None:
            if retry_matches(payload, existing):
                return existing, False
            raise ConflictError("23505")
        taken_here = any(x.evidence.id == evidence_id for x in self._store(tenant_id).values())
        taken_elsewhere = any(
            x.evidence.id == evidence_id
            for t, links in self.links.items()
            if t != tenant_id
            for x in links.values()
        )
        if taken_here or taken_elsewhere:
            raise ConflictError("23505")  # the same generic conflict either way
        self._tick += 1
        stamp = _dt.datetime(2026, 1, 1, tzinfo=_dt.UTC) + _dt.timedelta(seconds=self._tick)
        link = EvidenceLinkOut.model_validate(
            {
                "id": link_id,
                "company_id": target_id if target_kind == "company" else None,
                "lead_id": target_id if target_kind == "lead" else None,
                "claim_id": None,
                "stance": None,
                "created_by": None,
                "created_via": "manual",
                "created_at": stamp,
                "archived_at": None,
                "evidence": {
                    "id": evidence_id,
                    "kind": payload["kind"],
                    "provider": HUMAN_PROVIDER,
                    "url": payload.get("url"),
                    "reference": payload.get("reference"),
                    "snippet": payload.get("snippet"),
                    "retrieved_at": payload.get("retrieved_at", stamp),
                    "published_at": payload.get("published_at"),
                    "created_by": None,
                    "created_via": "manual",
                    "created_at": stamp,
                    "archived_at": None,
                },
            }
        )
        self._store(tenant_id)[link_id] = link
        self.targets[link_id] = (tenant_id, target_kind, target_id)
        return link, True

    def set_link_archived(
        self, token: str, tenant_id: uuid.UUID, link_id: uuid.UUID, archived: bool
    ) -> EvidenceLinkOut:
        self.tokens_seen.append(token)
        self.calls.append("archive" if archived else "restore")
        self._maybe_raise()
        link = self._store(tenant_id).get(link_id)
        if link is None:
            raise NotFoundError("x")
        stamp = _dt.datetime(2026, 2, 1, tzinfo=_dt.UTC) if archived else None
        updated = link.model_copy(update={"archived_at": stamp})
        self._store(tenant_id)[link_id] = updated
        return updated


# ========================================================================== Leads fake
import hashlib as _hashlib  # noqa: E402
import json as _json  # noqa: E402

from app.crm.models import RecordOrigin, encode_cursor  # noqa: E402
from app.leads.models import (  # noqa: E402
    ExportFormat,
    ExportKind,
    ExportRecordOut,
    IcpConfigOut,
    ImportBatchCounts,
    ImportBatchReport,
    ImportOutcome,
    ImportRowOutcome,
    LeadLabelOut,
    ReviewQueueLeadOut,
)


@dataclass
class FakeLeadsRepository:
    icp_configs: dict[uuid.UUID, list[IcpConfigOut]] = field(default_factory=dict)
    labels: dict[uuid.UUID, list[LeadLabelOut]] = field(default_factory=dict)
    exports: dict[uuid.UUID, list[ExportRecordOut]] = field(default_factory=dict)
    review_queue_leads: dict[uuid.UUID, list[ReviewQueueLeadOut]] = field(default_factory=dict)
    tokens_seen: list[str] = field(default_factory=list)
    calls: list[str] = field(default_factory=list)
    queue_calls: list[dict[str, Any]] = field(default_factory=list)
    label_list_viewers: list[uuid.UUID] = field(default_factory=list)
    scoring_evidence: dict[uuid.UUID, list[dict[str, Any]]] = field(default_factory=dict)
    # the people each real import created (for the undo)
    created_by_batch: dict[uuid.UUID, int] = field(default_factory=dict)
    undone_batches: set[uuid.UUID] = field(default_factory=set)
    raise_on_next: Exception | None = None

    def _maybe_raise(self) -> None:
        if self.raise_on_next is not None:
            err, self.raise_on_next = self.raise_on_next, None
            raise err

    def list_scoring_evidence(
        self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID
    ) -> list[dict[str, Any]]:
        self.tokens_seen.append(token)
        self.calls.append("list_scoring_evidence")
        return list(self.scoring_evidence.get(lead_id, []))

    def publish_icp_config(
        self, token: str, tenant_id: uuid.UUID, payload: dict[str, Any]
    ) -> IcpConfigOut:
        self.tokens_seen.append(token)
        self.calls.append("publish_icp_config")
        self._maybe_raise()
        configs = self.icp_configs.setdefault(tenant_id, [])
        v_no = len(configs) + 1
        raw_cfg = payload["config"]
        sha = _hashlib.sha256(_json.dumps(raw_cfg, sort_keys=True).encode()).hexdigest()
        cfg_out = IcpConfigOut(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            version_no=v_no,
            engine=payload.get("engine", "icp-rules"),
            schema_version=payload.get("schema_version", 1),
            config=raw_cfg,
            config_sha256=sha,
            created_by=None,
            created_via=RecordOrigin.MANUAL,
            created_at=_dt.datetime.now(_dt.UTC),
        )
        configs.append(cfg_out)
        return cfg_out

    def list_icp_configs(
        self,
        token: str,
        tenant_id: uuid.UUID,
        *,
        limit: int,
        cursor: tuple[str, uuid.UUID] | None,
    ) -> Page[IcpConfigOut]:
        self.tokens_seen.append(token)
        self.calls.append("list_icp_configs")
        self._maybe_raise()
        configs = list(reversed(self.icp_configs.get(tenant_id, [])))
        page = configs[:limit]
        nxt = encode_cursor(page[-1].created_at, page[-1].id) if len(configs) > limit else None
        return Page(items=page, next_cursor=nxt)

    def get_icp_config(
        self, token: str, tenant_id: uuid.UUID, version_id: uuid.UUID
    ) -> IcpConfigOut | None:
        self.tokens_seen.append(token)
        self.calls.append("get_icp_config")
        self._maybe_raise()
        for cfg in self.icp_configs.get(tenant_id, []):
            if cfg.id == version_id:
                return cfg
        return None

    def get_active_icp_config(self, token: str, tenant_id: uuid.UUID) -> IcpConfigOut | None:
        self.tokens_seen.append(token)
        self.calls.append("get_active_icp_config")
        self._maybe_raise()
        configs = self.icp_configs.get(tenant_id, [])
        return configs[-1] if configs else None

    def import_leads(
        self,
        token: str,
        tenant_id: uuid.UUID,
        batch_id: uuid.UUID,
        rows: list[dict[str, Any]],
        *,
        dry_run: bool,
        label: str | None,
    ) -> ImportBatchReport:
        self.tokens_seen.append(token)
        self.calls.append("import_leads")
        self._maybe_raise()
        outcomes = []
        for i, r in enumerate(rows):
            has_contact = bool(
                r.get("contact_name") or r.get("contact_email") or r.get("contact_phone")
            )
            outcomes.append(
                ImportRowOutcome(
                    row=i + 1,
                    outcome=ImportOutcome.CREATED,
                    company_created=True,
                    contact_created=has_contact,
                    attributes_written=0,
                    attributes_kept=0,
                    company_id=uuid.uuid4(),
                    contact_id=uuid.uuid4() if has_contact else None,
                    lead_id=uuid.uuid4(),
                )
            )
        contacts_num = sum(1 for o in outcomes if o.contact_created)
        counts = ImportBatchCounts(
            rows=len(rows),
            created=len(rows),
            skipped_duplicate=0,
            ambiguous=0,
            rejected=0,
            companies_created=len(rows),
            contacts_created=contacts_num,
            claims_created=0,
        )
        if not dry_run:
            self.created_by_batch[batch_id] = contacts_num
        return ImportBatchReport(
            batch_id=batch_id if not dry_run else None,
            replayed=False,
            dry_run=dry_run,
            counts=counts,
            rows=outcomes,
        )

    def import_batches_undo(
        self, token: str, tenant_id: uuid.UUID, batch_ids: list[uuid.UUID]
    ) -> dict[str, Any]:
        """public.import_batches_undo: a batch's people are archived once; then 'already undone'."""
        self.tokens_seen.append(token)
        self.calls.append("import_batches_undo")
        self._maybe_raise()
        made = self.created_by_batch
        fresh = sum(made.get(b, 0) for b in batch_ids if b not in self.undone_batches)
        again = sum(made.get(b, 0) for b in batch_ids if b in self.undone_batches)
        self.undone_batches.update(batch_ids)
        return {"archived": fresh, "kept": 0, "already_undone": again}

    def make_label(
        self,
        tenant_id: uuid.UUID,
        lead_id: uuid.UUID,
        label_id: str | uuid.UUID,
        label: str,
        reason_code: str | None,
        score_snapshot: dict[str, Any] | None = None,
        icp_version_id: uuid.UUID | None = None,
    ) -> LeadLabelOut:
        return LeadLabelOut(
            id=uuid.UUID(str(label_id)),
            tenant_id=tenant_id,
            lead_id=lead_id,
            label=label,  # type: ignore[arg-type]
            reason_code=reason_code,  # type: ignore[arg-type]
            icp_version_id=icp_version_id,
            score=score_snapshot.get("score") if score_snapshot else None,
            score_max_reachable=(
                score_snapshot.get("score_max_reachable") if score_snapshot else None
            ),
            snapshot=score_snapshot,
            created_by=None,
            created_via=RecordOrigin.MANUAL,
            created_at=_dt.datetime.now(_dt.UTC),
        )

    def create_lead_label(
        self,
        token: str,
        tenant_id: uuid.UUID,
        lead_id: uuid.UUID,
        payload: dict[str, Any],
        score_snapshot: dict[str, Any] | None,
        icp_version_id: uuid.UUID | None,
    ) -> tuple[LeadLabelOut, bool]:
        """Like the real adapter: the client supplies the id; the same id with the same payload is a
        replay (the ORIGINAL label, created=False); anything else under a used id (a different
        payload, or an id another tenant holds and RLS hides) is the same generic conflict."""
        self.tokens_seen.append(token)
        self.calls.append("create_lead_label")
        self._maybe_raise()
        label_id = uuid.UUID(str(payload["id"]))
        existing = next((x for x in self.labels.get(tenant_id, []) if x.id == label_id), None)
        if existing is not None:
            same = (
                existing.lead_id == lead_id
                and existing.label.value == str(payload["label"])
                and (existing.reason_code.value if existing.reason_code else None)
                == payload.get("reason_code")
            )
            if same:
                return existing, False
            raise ConflictError("23505")
        if any(x.id == label_id for t, held in self.labels.items() if t != tenant_id for x in held):
            raise ConflictError("23505")
        label_out = self.make_label(
            tenant_id,
            lead_id,
            label_id,
            str(payload["label"]),
            payload.get("reason_code"),
            score_snapshot,
            icp_version_id,
        )
        self.labels.setdefault(tenant_id, []).append(label_out)
        return label_out, True

    def list_lead_labels(
        self,
        token: str,
        tenant_id: uuid.UUID,
        *,
        viewer_id: uuid.UUID,
        lead_id: uuid.UUID,
        limit: int,
        cursor: tuple[str, uuid.UUID] | None,
    ) -> Page[LeadLabelOut]:
        self.tokens_seen.append(token)
        self.calls.append("list_lead_labels")
        self.label_list_viewers.append(viewer_id)
        self._maybe_raise()
        lbls = [
            label_row
            for label_row in reversed(self.labels.get(tenant_id, []))
            if lead_id is None or label_row.lead_id == lead_id
        ]
        page = lbls[:limit]
        nxt = encode_cursor(page[-1].created_at, page[-1].id) if len(lbls) > limit else None
        return Page(items=page, next_cursor=nxt)

    def get_review_queue(
        self,
        token: str,
        tenant_id: uuid.UUID,
        *,
        caller_id: uuid.UUID,
        limit: int,
        cursor: tuple[str, uuid.UUID] | None,
        score_band: str | None,
        include_blind_scores: bool,
        unreviewed_only: bool = False,
    ) -> Page[ReviewQueueLeadOut]:
        self.tokens_seen.append(token)
        self.calls.append("get_review_queue")
        self.queue_calls.append(
            {
                "caller_id": caller_id,
                "score_band": score_band,
                "include_blind_scores": include_blind_scores,
                "unreviewed_only": unreviewed_only,
            }
        )
        self._maybe_raise()
        leads = self.review_queue_leads.get(tenant_id, [])
        if score_band:
            leads = [item for item in leads if item.score_band == score_band]
        page = leads[:limit]
        nxt = encode_cursor(page[-1].created_at, page[-1].lead_id) if len(leads) > limit else None
        return Page(items=page, next_cursor=nxt)

    def record_data_export(
        self,
        token: str,
        tenant_id: uuid.UUID,
        kind: str,
        export_format: str,
        row_count: int,
        content_sha256: str,
    ) -> ExportRecordOut:
        self.tokens_seen.append(token)
        self.calls.append("record_data_export")
        self._maybe_raise()
        rec = ExportRecordOut(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            kind=ExportKind(kind),
            format=ExportFormat(export_format),
            row_count=row_count,
            content_sha256=content_sha256,
            created_by=None,
            created_via=RecordOrigin.MANUAL,
            created_at=_dt.datetime.now(_dt.UTC),
        )
        self.exports.setdefault(tenant_id, []).append(rec)
        return rec

    def fetch_export_rows(
        self, token: str, tenant_id: uuid.UUID, kind: ExportKind
    ) -> list[dict[str, Any]]:
        self.tokens_seen.append(token)
        self.calls.append("fetch_export_rows")
        self._maybe_raise()
        lbls = self.labels.get(tenant_id, [])
        rows: list[dict[str, Any]] = []
        for label_row in lbls:
            rows.append(
                {
                    "lead_id": str(label_row.lead_id),
                    "company_name": "Test Co",
                    "company_city": "Bengaluru",
                    "lead_source": "manual",
                    "label": label_row.label.value,
                    "reason_code": label_row.reason_code.value if label_row.reason_code else "",
                    "score": label_row.score if label_row.score is not None else "",
                    "score_max_reachable": (
                        label_row.score_max_reachable
                        if label_row.score_max_reachable is not None
                        else ""
                    ),
                    "score_band": "priority" if (label_row.score or 0) >= 80 else "low_priority",
                    "created_at": label_row.created_at.isoformat(),
                }
            )
        return rows
