"""Keep personal data out of log lines.

Request URLs can carry personal data in their query string (e.g. ?q=<a person's name>) or, when a
caller types something where an id belongs, in the path (a pasted URL in place of a link id), and
the HTTP client logs full URLs at INFO. Three measures:
  * the uvicorn access log keeps the method, the path and the status but drops the query string;
  * a path segment is logged only if it is a route word of this API or a canonical UUID; anything
    else is replaced by <redacted> (a test checks that every route word is on the list);
  * httpx / httpcore are held at WARNING (their INFO line prints the whole request URL).
Application code additionally never logs request bodies, data-layer messages, details or hints.
"""

from __future__ import annotations

import logging
import re
from typing import Any

# Every literal segment of every route of this API (tests/test_logging_safety.py proves the list is
# complete), plus the framework's documentation routes. Anything else in a path is user-supplied.
ROUTE_WORDS = frozenset(
    {
        "media",   # GET /conversations/{lead_id}/media (27 Dec 2026)
        "mark",   # GET /conversations/{lead_id}/mark (30 Dec 2026)
        "prices",   # POST /prices, the one save for prices (998865, 28 Dec 2026)
        "quote-fields",   # POST /prices/quote-fields, GST fields of prices (998869)
        "refusal-answer",   # POST /calls/{id}/refusal-answer (28 Dec 2026)
        "caller-memory",   # /calls/caller-memory (27 Dec 2026)
        "fetch-recent",   # POST /lead-sources/meta/fetch-recent (1 Dec)
        "questions", "not-needed",   # /tenants/{t}/ai-assistant/questions (25 Dec 2026)
        "answers",   # POST /employees/copy/answers (25 Dec 2026)
        "confirmation",   # /tenants/{t}/visits/confirmation (VISIT_CONFIRM_WHATSAPP)
        "copy",   # /tenants/{t}/employees/copy (EMPLOYEE_COPY)
        "own", "never_say", "tone", "job",   # /tenants/{t}/employees/{id}/own/{part} (25 Dec 2026)
        "knows",   # GET /tenants/{t}/ai-assistant/knows (guided setup, 22 Dec 2026)
        # "Not a customer" (23 Dec 2026)
        "number-use", "customer", "not-a-customer", "ignored-numbers",
        "platform",   # staff console P0 (18 Dec 2026)
        "picker",   # staff console P0 (18 Dec 2026)
        "whatsapp-outbox",   # staff console P0 (18 Dec 2026)
        "terms", "billing-switch", "plan-allowance",   # staff console P1, PR-10 (19 Dec 2026)
        "signup-plan",   # staff console P2-C (19 Dec 2026)
        "renewal",   # staff console P0 (18 Dec 2026)
        "deletion", "owner",   # staff console P1 account requests (19 Dec 2026)
        "stock-tell", "waiting",   # staff console P1 numbers (19 Dec 2026)
        "state",   # staff console P0 (18 Dec 2026)
        "verification",   # staff console P0 (18 Dec 2026)
        "sign-out",   # POST /admin/businesses/{t}/people/{u}/sign-out (staff console P1, 19 Dec)
        "more",   # GET /admin/businesses/{t}/more (staff console P2-A, 19 Dec 2026)
        "access-items",   # GET /admin/businesses/{t}/access-items (staff console P1, 19 Dec)
        "billing-details",   # GET /admin/businesses/{t}/billing-details (P1 follow-up)
        "audit.csv",   # GET /admin/audit.csv (staff console P1, 19 Dec)
        "real-data-door",   # GET/POST /tenants/{t}/real-data-door (14 Dec, real-data-door.md)
        "ad-measurement",   # POST /signup/ad-measurement (14 Dec, signup-ad-measurement)
        "signup-ticket",   # POST /public/signup-ticket (15 Dec)
        "ai-watch",   # GET /admin/ai-watch (15 Dec, the staff console AI watch)
        "ai-limit",   # PUT /admin/businesses/{t}/ai-limit (15 Dec)
        # staff console buttons and analysis pages (13 Dec, admin-console-plus.md)
        "analysis",
        "diagnosis",
        "profile360",
        "close",   # staff console inbox (13 Dec, admin-console-inbox.md)
        "early-access-inbox",
        "reopen",
        "ticket",
        "billing-exempt",
        "controls",
        "daily",
        "funnel",
        "invite",
        "number-rent",
        "real-data",
        "reset-two-step",
        "signups",
        "signups.csv",
        "away-reply",   # GET and PUT /ai-assistant/away-reply (9 Dec)
        "morning",   # GET /today/morning (9 Dec)
        "recurring-reminders",   # /recurring-reminders[/{id}[/pause|/resume]] (9 Dec)
        "forms",   # GET /lead-sources/meta/forms (connectors v2, 5 Dec)
        "sheets",   # /lead-sources/sheets/share-address and /check (connectors v2, 5 Dec)
        "share-address",   # GET /lead-sources/sheets/share-address (connectors v2, 5 Dec)
        "hand-over",   # GET|PUT /calls/hand-over (26 Dec)
        "return-call", "return-calls",   # GET|PUT /calls/return-call; the worker's step (25 Dec)
        "text-retention",   # GET|PUT /calls/text-retention (2 Dec)
        "autonomy",   # GET|PUT /assistant/autonomy (3 Dec)
        "check",
        "instagram", "accounts",   # Connect Instagram (docs/contracts/instagram-dm.md, 1 Dec)
        "payments-check",
        "invoices.zip",
        "pdf",
        "credit-note",
        "lists", "columns", "commit", "mappings", "starters", "employees",   # lists (28 Nov)
        "categories", "proposals",   # the shop's own categories (28 Dec)
        "undo-price",   # POST /catalogue/items/{id}/undo-price (28 Nov)
        "phone-lines",   # GET /phone-lines (28 Nov)
        "extra-lines", "keep",   # more calls at once: buy, cancel, keep a line (26 Nov)
        "lead-address", "test-lead",   # one lead address per job, a test lead (24 Nov)
        "phone-knows",   # GET /assistant/phone-knows (28 Nov)
        "simulations", "renew-now",   # GET .../simulations (31 Dec 2026)
        "school-sending", "school-templates",   # a school's message templates (2 Jan 2027)
        "signup", "consent", "phone", "verify", "turnstile", "trial-claim",   # sign-up, check box
        "numbers", "claim",   # the number picker routes (28 Nov)
        "dev",   # GET /v1/dev/outbox, registered in development only (25 Nov)
        "portals",   # GET /lead-sources/portals (sa/connectors-rest, 26 Nov)
        "usage-ack", "registered-consent", "call-complaints", "ai-undertaking", "compliance", "abandoned-calls",   # calling compliance, lawyer's opinion (26 Nov)  # noqa: E501
        "template",   # POST /conversations/{id}/template (a template picked in a chat, 16 Nov)
        "marketing-consent", "consented",   # campaigns S3, 17 Nov
        "briefing",   # GET /today/briefing (the briefing numbers, 19 Nov)
        "festivals",   # GET /jobs/festivals (festival calendar, 20 Nov)
        "job-samples", "generate", "ops", "index", "recode",   # job-card samples, 20-21 Nov
        "enhance",   # POST /ai-assistant/enhance (21 Nov)
        "contacted",   # POST /prospects/{id}/contacted (Lead Finder "Mark as contacted", 19 Nov)
        "rule-templates",   # GET /outreach/rule-templates (rules v2, 16 Nov)
        "staff",   # GET /visits/staff, PUT /visits/staff/{id} (14 Nov)
        "practice",   # POST /talk-training/practice (app v4)
        "integrations", "google-calendar", "callback", "sync-now",   # Google Calendar (slice 4)
        "google-contacts",   # Google Contacts import (connectors v2)
        "calendars", "calendly", "calcom", "outlook",   # calendars in (section D)
        "bookings", "needs-person",   # GET /calendars/bookings/needs-person
        "goodwill-credit", "unmask",   # POST /admin/businesses/{id}/goodwill-credit (14 Nov)
        "canned", "notes", "money", "summary", "failed-payments", "invoices.csv",   # admin 14 Nov
        "call-limit", "ask-consent", "ask-first", "dismiss", "rows", "unsend",   # tasks, imports
        "send-now",   # beside Undo (25 Dec)
        "alerts", "ack", "google",   # admin usage and alerts (14 Nov)
        "phone-kyc", "options", "live-photo",   # /phone-kyc (14 Nov; the live photo, 25 Dec)
        "business", "aadhaar", "pan", "gst", "documents", "details",   # /phone-kyc/business steps
        "describe",   # POST /jobs/describe (24 Nov)
        "guides",   # GET /lead-sources/guides (24 Nov)
        "form-templates", "jotform",   # lead-form templates (25 Nov)
        "commerce", "shopify", "woocommerce", "connections",   # Shopify, WooCommerce (B)
        "contact", "contact-requests",   # the Talk-to-us form and its staff read (25 Nov)
        "early-access-requests",   # staff list of early-access requests (9 Dec)
        "by-email", "wallet-debit", "webhook-failures",   # staff support routes (25 Nov)
        "credits", "topup-options", "refund", "failed",   # credits top-up routes
        "phone-line", "available", "release",   # /phone-line (18 Nov)
        "reply", "assign",   # POST /admin/support/tickets/{id}/reply and /assign (14 Nov)
        "demo", "start", "end",   # POST /calls/demo/start and /end (13 Nov)
        "corrections",   # POST /knowledge/corrections and /corrections/{id}/undo (13 Nov)
        "done",   # POST /conversations/{lead}/done (13 Nov)
        "launch", "open",   # GET /public/launch and /admin/launch/{open,close} (14 Dec)
        "pricing", "balance", "estimate", "free-start",   # billing v2 (13 Nov)
        "promo", "promo-codes", "redemptions",   # promo codes (14 Dec); a code itself is redacted
        "subscription-checkout", "subscribe", "change-quote", "gst-invoices",   # billing v2 pay
        "go-live",   # POST /assistant/go-live (13 Nov)
        "admin", "audit", "businesses", "support-access",   # admin console (13 Nov)
        "overview", "search", "tickets", "support",
        "help",   # /support/help (11 Dec 2026)
        "config", "disconnect",   # GET /whatsapp/connect/config, POST /whatsapp/disconnect (W3)
        "meta-leads", "pages", "select",
        "meta-connect", "sweep",   # Connect with Facebook (callback, Pages)
        "deauthorize", "data-deletion",   # Meta's removal and data-deletion calls
        "first", "submit-drafts",   # POST /whatsapp/templates/first and /submit-drafts (13 Nov)
        "new-versions",   # /whatsapp/templates/new-versions and .../submit (27 Dec 2026)
        "checkout",   # POST /billing/checkout (C12)
        "razorpay-billing",   # POST /webhooks/razorpay-billing (C12: signed billing events)
        "send-on-request", "log", "wa-providers", "checklist",   # send on request, connections
        "email-delivery",   # POST /signup/email-delivery (the check-your-e-mail page)
        "setup-flows",   # the one-sentence setup (Tell, Review, Approve)
        "assistant-style",   # GET/PUT /me/assistant-style
        "cashfree-billing",   # POST /webhooks/cashfree-billing (27 Nov 2026)
        "draft",   # POST /talk-training/draft (C15)
        "mark-sent",   # POST /outbox/messages/{id}/mark-sent (C10: "I sent it")
        "timeline",   # GET /customers/{id}/timeline (app v4)
        "correction",   # POST /calls/{id}/correction (app v4)
        "take-over", "take-over-setting",   # WS /calls/{id}/take-over (app v4)
        "whisper",   # POST /calls/{id}/whisper (app v4)
        "book-visit",   # POST /calls/{id}/book-visit (22 Dec 2026)
        "options-preview",   # POST .../voices/options-preview
        "options-ledger",   # GET .../ai-assistant/voices/options-ledger
        "lines",   # GET /calls/{id}/lines?after=n (the lines of one call, polled every 2 seconds)
        "low-stock",   # GET /money/summary, /catalogue/low-stock (app v4)
        "v1", "me", "tenants", "members", "audit-events", "health",
        # 5 Nov 2026 (C1): a switch per helper
        "switches", "switch",
        # 9 Nov 2026 (C1): Everything it did, and Limits
        "activity-log", "limits",
        # 5 Nov 2026 (C1): "secrets"
        "secrets",
        # 5 Nov 2026 (C1): the developer API (ADR 0121): /api/v1/... and Settings -> Developers
        "api", "developer", "keys",
        # 25 Nov 2026 (C1): outbound webhooks (/developer/webhooks/{id}/rotate-secret, /deliveries)
        "deliveries", "rotate-secret", "replay", "live", "enable", "requests", "read-now",
        # 5 Nov 2026 (C1): guided setups (POST /assistant/setups/{id}/test)
        "setups",
        # 6 Nov 2026 (C1): My AI team v2 (/ai-team/day, /ai-team/{helper}, /ai-team/standup)
        "ai-team", "day", "standup",
        # 5 Nov 2026 (C1): a hand-over call was dealt with
        "handled",
        # 5 Nov 2026 (C1): "talk-training"
        "talk-training", "greeting",
        # 5 Nov 2026 (C1): "nav-counts"
        "nav-counts",
        # 27 Nov 2026 (C1): IA step 1
        "counts",
        "performance",
        "usage-by-employee",
        # job DT (ADR 0115, 0116): the business profile, pictures, people and the opening line
        "workspace", "logo", "picture", "people", "voice-preview", "opening-line", "mention-ai",
        "name", "price-asks", "answered",
        "resolved",
        "pronunciation",
        # job test-workspaces: the lead sources a business type uses; example data in one call
        "offered",
        # Lead Finder (ADR 0119)
        "lead-finder", "availability", "searches", "prospects", "redecide", "simulated-call",
        "telephony", "stream", "stream-url", "tools",
        "files", "undo",  # job assistant-does-the-work A2
        "entitlements",  # plans as feature switches
        "stats", "quote-draft",
        # job voice-picker
        "voice-samples", "voice-style-samples", "background-samples",
        "first-run", "what-you-sell", "voicelink", "webhook", "inbound_call",
        "voice-chat", "auto-reply", "auto-replies", "turns", "actions",
        # job EB: the owner's notes
        "context", "save", "test", "understand", "versions",
        # job DI: plans and billing
        "plans", "billing", "trial", "access",
        # job DP part 4: call settings
        "call-settings",
        # job DM: outcomes of calls and follow-ups
        "outcomes", "totals", "correct", "ai-assistant", "preview", "test-call",
        # "New team member" (21 Dec 2026): the plan card's test message, the suggested jobs
        "test-message", "suggestions",
        # job DQ part 4 (DPDP): consent, profile, the public grievance and waitlist doors
        "consents", "marketing", "privacy", "notice", "subprocessors", "grievance", "public",
        "waitlist", "speaking-style", "lead-templates", "lead-playbook", "knowledge",
        "how-assistant-speaks",
        "instant-leads",
        "finish",
        "queue",
        "bootstrap",
        "sources", "facts", "draft-facts", "decide", "reset",
        # job DR / A2: lead imports, sheets kept in sync, live sources, the public intake doors
        "lead-imports", "lead-sheet-links", "sync", "pause", "pausable", "resume", "lead-sources",
        "rotate", "indiamart", "pull", "unparsed",
        "leads", "touches", "lead-intake", "email", "mail", "meta", "cards", "email-address",
        "resend", "activity",
        # job DR A3: speed to lead and approve once
        "outreach", "exclude", "caps", "rules", "result", "handoffs", "acted", "source-costs",
        # job DR B1: tasks
        "tasks", "plan", "answer", "run", "cancel", "cap", "report",
        # job phone-calls part 6: the Calls page
        "calls", "hang-up",
        "templates",
        "voice-sample",
        # job DP: marks and report messages to guardians (a file that is never stored)
        "marks-messages", "batches",
        # job CN: sites, dues, material quotes, deliveries, the public calculator
        # job DS part E2: top-ups, the upgrade
        "topups", "upgrade", "upgrade-preview",
        "calculate", "materials", "sites", "dues", "customers", "invoices", "payments",
        "credit-limit", "credit-check", "ledger", "items", "photos", "order", "trips", "delivered",
        "challan", "notify", "policy", "orders", "catalogue", "void", "quantity",
        "speech", "transcribe",   # POST /speech/transcribe (typing by voice)
        # job CP: the shared ledger, reminder campaigns, the call list
        "statement", "entries", "charges", "receipts", "campaigns", "recipients", "from-ledger",
        "clear", "results", "call-list", "outcome",
        # job CR: the education pack (the school's own vocabulary, never a person)
        "institution", "programmes", "groups", "students", "admissions", "stage", "admit",
        "erase", "fee-plans", "fee-assignments", "fees", "adjustments", "concessions",
        "guardians", "late-fees", "post", "pending", "announcements", "audience",
        # job CV: the one reports API and the voice notes
        "choices", "usage", "disclosure", "voice-notes", "voices",
        # job DP part 5: the Owner's own voice
        "voice-clone", "sentence", "delete",
        # job CK
        "packs", "auth", "providers", "pack", "modules", "example-data",
        "custom-fields", "custom", "security", "remove",
        "account", "setup", "today", "ai-usage", "agents", "assistant", "messages", "conversations",
        "companies", "contacts", "products", "opportunities",
        "archive", "restore", "record-consent", "suppress", "lift-suppression",
        "evidence", "evidence-links",
        "icp-configs", "active", "import", "review-queue", "labels", "exports",
        "agent-claims", "agent-cost", "agent-runs", "agent-settings", "claims", "reviews",
        "enquiries", "requirement", "requirement-fields", "requirements",
        "confirm", "decision", "discard",
        "quote-setup", "quotes", "picks", "approve", "reject", "withdraw", "text",
        "suppression", "status", "backfill", "allow-without-key",
        # job BI: exports, imports, the calendar feed (its token is never a word: always redacted)
        "accounting", "formats", "imports", "spreadsheet", "inspect", "jobs",
        "calendar-feed", "calendar", "feed", "revoke", "policies", "current",
        "policy-acceptances", "by-phone",
        # job BN: privacy rights
        "data-exports", "deletion-requests", "retention", "grievances", "link",
        # job BR: WhatsApp (no secret in the path; the verify token travels in the query, redacted)
        "webhooks", "whatsapp", "activate", "disable", "submit", "read",
        # job BY: the team, the shop's basics, the report, notifications and push
        "team", "invitations", "accept", "role", "reports", "weekly", "profile",
        "notifications", "notices", "seen", "enquiry-done", "consent-ask", "push",
        # one number's history (16 Dec 2026)
        "history",
        # the worker asks the API to place one speed-to-lead call (16 Dec 2026)
        "internal",
        "dial",
        # "tell me when mobile numbers are available" (16 Dec 2026)
        "stock-alert",
        # staff controls for real outbound calls (16 Dec 2026)
        "outbound",
        # the sign-up settings in the staff console (16 Dec 2026)
        "signup-settings",
        # "tell me when mobile numbers are available" (16 Dec 2026)
        "provider-expiries",
        "stock",
        # support asks to look (16 Dec 2026)
        "access-request", "allow", "decline",
        # the Chats composer queue (19 Nov 2026)
        "queued-message", "queued-messages", "attention", "hello",
        # JOBS S1 (20 Nov 2026): the do-not-call list and the FAQs of a job
        "do-not-call", "faqs",
        "push-subscriptions", "public-key",
        "events", "order-policy-versions", "quote-policy-versions", "price-lists",
        "item-types", "manual-quotes",
        # job EK: the website form
        "website", "form",
        # job EE: the lead profile
        "normalise",
        "followup", "followups", "followup-drafts", "followup-policy-versions", "question-drafts",
        "due", "sent", "erasure-requests", "execute", "data-policy",
        "outbox", "approvals", "dispatch", "edit", "settings", "call-requests",
        "visits", "slots", "change", "arrive", "no-show", "complete", "offer-visit", "week",
        "visit-lists",
        "scheduler", "draft-message",
        # 27 Dec 2026: visits moved or cancelled on a call
        "visit-changes",
        "voice", "research", "places", "business-profile", "ready", "metrics",
        # job BZ: connectors and webhooks (a secret in an address is never a word: always redacted)
        "channels",   # /notify/channels/{kind}/test (notifications out)
        "connectors", "payment-links", "send", "record",
        "crm", "retry",   # results into a business's own CRM or sheet (25 Nov 2026)
        "missed-calls", "handle", "connect",
        "razorpay", "cashfree", "fake-payments", "exotel", "missed-call", "call-status",
        "plivo", "outbound-answer", "place", "test-numbers",
        "hangup", "stream-status",
        "openapi.json", "docs", "redoc", "oauth2-redirect",
    }
)  # fmt: skip
_UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def one_line(value: object, limit: int = 80) -> str:
    """A value that may come from a caller, made safe for ONE log line.

    No line break, no other control character, at most `limit` characters
    (code scanning: py/log-injection).
    """
    text = str(value).replace("\r", " ").replace("\n", " ")
    return re.sub(r"[\x00-\x1f\x7f]", " ", text)[:limit]


def redact_path(path: str) -> str:
    """Keep route words and canonical UUIDs; replace every other segment."""
    return "/".join(
        seg if seg == "" or seg in ROUTE_WORDS or _UUID.fullmatch(seg) else "<redacted>"
        for seg in path.split("/")
    )


class RedactQueryFilter(logging.Filter):
    """uvicorn.access args are (client_addr, method, full_path, http_version, status_code)."""

    def filter(self, record: logging.LogRecord) -> bool:
        args: Any = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str):
            path, has_query, _ = args[2].partition("?")
            safe = redact_path(path) + ("?<redacted>" if has_query else "")
            record.args = (*args[:2], safe, *args[3:])
        return True


_installed = False


class RedactWebSocketFilter(logging.Filter):
    """uvicorn logs a WebSocket's opening to `uvicorn.error` with the path AND its query, which
    can hold a credential (the phone stream's per-call token). The path is redacted like an HTTP
    access line and the query is dropped."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        msg = record.msg
        if isinstance(msg, str) and '"WebSocket %s"' in msg and isinstance(args, tuple):
            if len(args) >= 2 and isinstance(args[1], str):
                path, has_query, _ = args[1].partition("?")
                safe = redact_path(path) + ("?<redacted>" if has_query else "")
                record.args = (args[0], safe, *args[2:])
        return True


def install_log_redaction() -> None:
    global _installed
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)
    if not _installed:
        logging.getLogger("uvicorn.access").addFilter(RedactQueryFilter())
        logging.getLogger("uvicorn.error").addFilter(RedactWebSocketFilter())
        _installed = True
