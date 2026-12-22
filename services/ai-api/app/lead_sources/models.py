"""Models of the lead sources and imports (job DR / A2). Strict. The contract is docs/contracts/lead-sources.md."""

# ruff: noqa: E501

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from app.crm.models import ApiUuid

SourceTag = Literal["indiamart", "justdial", "99acres", "magicbricks", "housing", "sulekha", "tradeindia", "meta_lead_ads", "website_form", "webhook", "email_forward", "excel_upload", "google_sheet", "pasted_list", "vcard", "lead_finder", "missed_calls", "google_ads"]
Portal = Literal["indiamart", "justdial", "99acres", "magicbricks", "housing", "sulekha", "tradeindia"]
SourceKind = Literal["website_form", "webhook", "email_forward", "meta_lead_ads", "indiamart", "missed_calls", "google_ads"]
ReadKind = Literal["file", "paste", "vcard", "sheet"]
MAX_FILE_BYTES = 3_000_000
MAX_TEXT_CHARS = 600_000
DEFAULT_TAG: dict[str, str] = {"file": "excel_upload", "paste": "pasted_list", "vcard": "vcard", "sheet": "google_sheet"}
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Sentence = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ConsentIn(_Strict):
    confirmed: Literal[True]
    list_name: Short
    purpose: Sentence
    basis: Literal["explicit_consent", "legitimate_use", "contractual"]
    how_collected: Sentence


ConsentChoice = Literal["asked", "keep_only"]
# What the page shows before the owner presses (docs/contracts/lead-sources.md):
#   asked      "Yes, they asked us to contact them": the consent is recorded with the defaults of the server (basis legitimate_use: the closest existing basis to "they enquired")
#   keep_only  "Not sure: just keep them": the people are saved with no consent record, so nobody is called or messaged


class ReadIn(_Strict):
    kind: ReadKind
    filename: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None = None
    content_base64: Annotated[str, Field(max_length=MAX_FILE_BYTES * 4 // 3 + 16)] | None = None
    text: Annotated[str, Field(max_length=MAX_TEXT_CHARS)] | None = None
    sheet_url: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None
    use_ai: bool = True

    @model_validator(mode="after")
    def _content(self) -> ReadIn:
        if self.kind == "file" and not self.content_base64:
            raise ValueError("a file needs its content")
        if self.kind == "paste" and not (self.text and self.text.strip()):
            raise ValueError("a pasted list needs its text")
        if self.kind == "vcard" and not (self.content_base64 or (self.text and self.text.strip())):
            raise ValueError("a vCard needs its content")
        if self.kind == "sheet" and not self.sheet_url:
            raise ValueError("a sheet needs its link")
        return self


# 5 Dec 2026 (import audit): a list import of a REAL workspace may only carry the tags of a LIST. The live tags (a form, an ad, a portal, IndiaMART) are what the call-back proof counts as "the person
# enquired"; an import that claimed one would give a whole list that proof (gate.py: "a list never counts"). The database decides (lead_intake_apply, migration 997720): a workspace whose real-data gate is
# closed (a demo or a trial, where nobody real can be called) may tag its invented leads as it likes.
IMPORT_TAGS = ("excel_upload", "google_sheet", "pasted_list", "vcard")


class PreviewIn(ReadIn):
    mapping: dict[str, int] | None = None
    source: SourceTag | None = None
    consent_confirmed: bool = False



class ImportIn(PreviewIn):
    import_id: ApiUuid
    consent: ConsentIn | None = None
    consent_choice: ConsentChoice | None = None
    cost_per_lead_paise: Annotated[int, Field(ge=0, le=10_000_000)] | None = None

    @model_validator(mode="after")
    def _one_way_to_say_it(self) -> ImportIn:
        if self.consent is not None and self.consent_choice is not None:
            raise ValueError("send either the consent details or the consent choice, not both")
        return self


class ColumnOut(_Strict):
    index: int
    header: str
    samples: list[str]
    field: str | None
    confidence: Literal["exact", "partial", "weak", "ai", "none"]


class FieldOut(_Strict):
    field: str
    label: str
    required: bool


class ReadOut(_Strict):
    kind: ReadKind
    rows: int
    columns: list[ColumnOut]
    fields: list[FieldOut]
    mapping: dict[str, int] | None
    mapped_by: Literal["rules", "rules+ai", "none"]
    needs_confirmation: bool
    warnings: list[str]


class Counts(_Strict):
    ready: int = 0
    duplicates_merged: int = 0
    duplicates_in_file: int = 0
    already_imported: int = 0
    invalid: int = 0
    dnd: int = 0
    no_consent: int = 0
    blocked: int = 0


class Problem(_Strict):
    row: int
    reason: str


class Estimate(_Strict):
    messages: int
    call_minutes: int
    cost_paise: int | None
    basis: Literal["estimate"] = "estimate"


class PreviewOut(_Strict):
    rows_read: int
    source: str
    counts: Counts
    estimate: Estimate
    problems: list[Problem]
    dnd_lookup: Literal["checked", "not_configured"]


class ImportOut(_Strict):
    import_id: ApiUuid
    status: Literal["done"] = "done"
    source: str
    consent_id: ApiUuid | None
    counts: Counts
    problems: list[Problem]
    created_at: datetime


class ImportUndoOut(_Strict):
    import_id: ApiUuid
    archived: int        # created by the import, untouched since: archived now
    kept: int            # created by the import and worked on since (a message, a touch, a second arrival, a stage, a quote): left as it is
    already_undone: bool


class ImportItem(_Strict):
    import_id: ApiUuid
    kind: str
    source: str
    rows_read: int
    counts: Counts
    problems: list[Problem]
    consent_id: ApiUuid | None
    by: str | None
    created_at: datetime


class ImportsOut(_Strict):
    items: list[ImportItem]
    next_cursor: str | None = None


# ------------------------------------------------------------------------------------------------------------------ live sources
class SourceCreate(_Strict):
    source_id: ApiUuid
    kind: SourceKind
    label: Short
    portal: Portal | None = None
    consent: ConsentIn | None = None
    cost_per_lead_paise: Annotated[int, Field(ge=0, le=10_000_000)] | None = None

    @model_validator(mode="after")
    def _portal(self) -> SourceCreate:
        if self.portal is not None and self.kind != "email_forward":
            raise ValueError("only a forwarding address names a portal")
        return self


class SourceOut(_Strict):
    id: ApiUuid
    kind: SourceKind
    tag: SourceTag
    label: str
    status: Literal["active", "paused", "disconnected"]
    created_at: datetime
    last_received_at: datetime | None
    received_count: int
    token_hint: str | None
    cost_per_lead_paise: int | None
    consent_confirmed: bool
    available: bool


class SecretOut(_Strict):
    shown_once: Literal[True] = True
    url: str | None
    email_address: str | None
    snippet_html: str | None
    meta_callback_url: str | None
    meta_verify_token: str | None


class SourceWithSecretOut(SourceOut):
    secret: SecretOut | None = None


class SourcesOut(_Strict):
    items: list[SourceOut]


class UnparsedOut(_Strict):
    id: ApiUuid
    source_id: ApiUuid
    received_at: datetime
    subject: str | None
    preview: str


class UnparsedListOut(_Strict):
    items: list[UnparsedOut]


class IndiaMartPullOut(_Strict):
    fetched: int
    created: int
    merged: int
    invalid: int
    existing: int
    window_start: datetime
    window_end: datetime


# ------------------------------------------------------------------------------------------------------------------ sheets kept in sync
class SheetLinkIn(_Strict):
    link_id: ApiUuid
    sheet_url: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=500)]
    mapping: dict[str, int] | None = None   # left out: the server maps the columns it is sure of, or answers 422 mapping_unsure with the columns
    consent: ConsentIn | None = None
    consent_choice: ConsentChoice | None = None
    cost_per_lead_paise: Annotated[int, Field(ge=0, le=10_000_000)] | None = None

    @model_validator(mode="after")
    def _one_way_to_say_it(self) -> SheetLinkIn:
        if self.consent is not None and self.consent_choice is not None:
            raise ValueError("send either the consent details or the consent choice, not both")
        return self


class SheetSkip(_Strict):
    row: int
    reason: Literal["no_phone", "phone_unreadable", "duplicate_in_file"]
    kept_by_email: bool = False   # the phone cell could not be read but the e-mail was, so the row still went on


class SheetReport(_Strict):
    """What the last pass over the sheet did, row by row where the worker knows it (2 Dec 2026). Row numbers are the sheet's own (the header is row 1). Never a cell's text."""
    rows_read: int
    added: int
    merged: int
    already_imported: int
    other_not_added: int          # rows the database turned away (no consent, do-not-call, invalid ...)
    skipped: list[SheetSkip]
    skipped_total: int            # may be more than `skipped` lists (the list holds the first 50)


class SheetLinkOut(_Strict):
    id: ApiUuid
    status: Literal["active", "paused", "needs_attention"]
    source: str
    last_synced_at: datetime | None
    last_row_count: int | None
    last_result: dict[str, Any] | None
    last_error: Literal["sheet_not_public", "columns_changed", "unreachable", "too_large"] | None
    created_at: datetime
    next_sync_at: datetime | None
    sync_every_min: int
    report: SheetReport | None = None


class SheetLinksOut(_Strict):
    items: list[SheetLinkOut]


class SheetModeOut(_Strict):
    mode: Literal["anyone_with_link", "published_csv", "service_account"]
    available: bool
    service_account_email: str | None = None


class SheetShareAddressOut(_Strict):
    address: str | None
    available: bool


class SheetCheckIn(_Strict):
    url: str = Field(min_length=1, max_length=2000)


class SheetCheckOut(_Strict):
    readable: bool
    columns: list[str]
    # not_shared: share it with `share_with` (when we hold our service account's key; else null: the sheet must be "anyone with the link"); published_link: copy the normal address from the browser
    reason: Literal["not_shared", "not_found", "not_a_sheet", "published_link"] | None
    share_with: str | None = None


class SheetAccessOut(_Strict):
    modes: list[SheetModeOut]


# ------------------------------------------------------------------------------------------------------------------ the history of a lead
class TouchOut(_Strict):
    at: datetime
    kind: Literal["first", "repeat"]
    source: str
    message: str | None


class TouchesOut(_Strict):
    items: list[TouchOut]
    flags: list[Literal["dnd", "invalid_number"]]


class ReceivedOut(_Strict):
    status: Literal["received"] = "received"


class MailIn(_Strict):
    sender: Annotated[str, StringConstraints(max_length=320)] = Field(alias="from")
    to: Annotated[str, StringConstraints(max_length=1000)] | None = None
    subject: Annotated[str, StringConstraints(max_length=500)] = ""
    text: Annotated[str, Field(max_length=200_000)] = ""
    html: Annotated[str, Field(max_length=400_000)] | None = None
    message_id: Annotated[str, StringConstraints(max_length=300)] | None = None
    # job EB part B: the whole raw mail (base64, at most 150,000 bytes) from the Cloudflare mail worker; the API reads it with a real mail parser and fills sender, subject and text
    raw_base64: Annotated[str, Field(max_length=210_000)] | None = None

    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class MailOut(_Strict):
    status: Literal["received", "unrecognised", "ignored"]


# ---- the Sources page (job EB part B)
class CardAction(_Strict):
    type: Literal["oauth", "paste_key", "copy_address", "copy_snippet", "upload", "resume", "open", "none"]
    label: str


class TextRef(_Strict):
    """A sentence of a card as a CODE and its parameters (the web holds the words in each language; the English fields stay as the fallback)."""

    code: str
    params: dict[str, int | str] = {}


class CardText(_Strict):
    headline: TextRef | None = None
    detail: TextRef | None = None
    action: TextRef | None = None
    test_label: TextRef | None = None
    problem_message: TextRef | None = None
    problem_fix: TextRef | None = None


class CardProblem(_Strict):
    code: str
    message: str
    fix: CardAction


CardKind = Literal["website", "missed_calls", "meta", "click_to_whatsapp", "indiamart", "email_forward", "google_ads", "sheets", "files", "whatsapp"]


class Card(_Strict):
    kind: CardKind
    title: str
    status: Literal["not_connected", "connected", "needs_attention", "coming_soon"]
    headline: str
    detail: str | None
    received_7d: int
    last_received_at: datetime | None
    action: CardAction
    problem: CardProblem | None
    available: bool
    # lead-sources-v2 (docs/contracts/lead-sources-v2.md)
    state: Literal["connected", "waiting", "needs_attention", "paused", "off"]
    received_count: int
    received_total: int
    last_lead_at: datetime | None
    can_test: bool
    can_disconnect: bool
    test_label: str | None
    cost_source: str
    pending_count: int = 0   # leads announced or fetched and still being read (3 Dec 2026: the Facebook card; 0 for the others)
    text: CardText = CardText()


class CardTestLead(_Strict):
    lead_id: str
    name: str
    source: str


class CardConnectField(_Strict):
    label: str
    value: str
    secret: bool


class CardConnect(_Strict):
    type: Literal["copy"]
    shown_once: bool
    fields: list[CardConnectField]
    steps: list[str]
    step_codes: list[str] = []   # the same steps as codes `connect.<kind>.<n>`: the web holds the words


class CardConnected(Card):
    """The card as `connect` / `rotate` answer it: for the sources whose address is shown ONCE (missed calls, Google Ads) it carries `connect` with that address."""

    connect: CardConnect | None = None


class CardTestOut(_Strict):
    ok: bool
    kind: CardKind
    result: Literal["lead_created", "reachable", "key_valid", "key_rejected", "rate_limited", "waiting_for_provider"]
    message: str
    lead: CardTestLead | None
    portal: str | None = None   # the e-mail parser card: which portal's format the sample mail matched
    message_text: TextRef | None = None   # `message` as a code (`test.lead_created` with the kind) for the web's own words


class CardsOut(_Strict):
    items: list[Card]


class GuideStep(_Strict):
    step: int
    text: str


class GmailConfirmation(_Strict):
    code: str
    received_at: datetime


class WebsiteOut(_Strict):
    snippet: str   # the HTML form to paste into a website
    form_link: str   # a hosted page with the same form: share it, no website needed
    webhook_url: str   # for form tools: POST the fields here


class EmailAddressOut(_Strict):
    address: str
    gmail_filter_guide: list[GuideStep]
    sample_portals: list[str]
    gmail_confirmation: GmailConfirmation | None


class ActivityItem(_Strict):
    at: datetime
    outcome: Literal["accepted", "duplicate", "refused"]
    reason: str
    test: bool


class ActivityOut(_Strict):
    items: list[ActivityItem]


class SampleLeadIn(_Strict):
    """A sample post, as the connected tool would send it (the same field names the address accepts)."""

    sample: dict[str, Any]


class SampleLeadOut(_Strict):
    outcome: Literal["accepted", "duplicate", "refused"]
    reason: str
    mapped: dict[str, str]   # which fields were understood: field -> "set" | "empty" (never the values)
    stored: Literal[False] = False


class JobAddressIn(_Strict):
    source_id: ApiUuid


class JobAddressOut(_Strict):
    source_id: ApiUuid
    job_id: str
    status: Literal["active", "paused"]
    token_hint: str | None
    last_received_at: datetime | None
    received_count: int
    label: str
    secret: SecretOut | None = None   # shown once, on the call that made the address


class LeadConsentOut(BaseModel):
    """A lead's permission to be contacted (migration 20261231998610), for the lead page. `via`: how the last grant or withdrawal came; `words`: what the person agreed to on this lead's own
    form, only while a channel is granted. An erased person answers "unknown" and nothing else."""

    model_config = ConfigDict(extra="forbid")
    phone: Literal["granted", "withdrawn", "unknown"]
    whatsapp: Literal["granted", "withdrawn", "unknown"]
    changed_at: datetime | None = None
    via: Literal["facebook_form", "website_form", "call", "written", "import", "email", "other"] | None = None
    words: str | None = None
