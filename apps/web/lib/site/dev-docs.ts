import words from "./dev-docs.json";
import type { IndustryLang } from "./industries";

/**
 * The public developer reference (`/developers`, `/te|hi|kn/developers`; `/docs` leads there), behind DEVELOPER_DOCS=1. One page in four languages (dev-docs.json); the code, the routes and the error codes are language-neutral
 * and here. Every fact is from what is BUILT: docs/contracts/developer-api.md (test mode) and docs/contracts/webhooks-out.md (the five events, the retries, the secret rotation). Live keys and outgoing webhooks are off by default
 * and the page says so. The examples carry placeholders only: never a key, never a secret.
 */

export type DevDocsSectionId = "what" | "key" | "first" | "routes" | "test" | "webhooks" | "errors" | "limits" | "live" | "changes";
export const DEV_DOCS_SECTION_IDS: readonly DevDocsSectionId[] = ["what", "key", "first", "routes", "test", "webhooks", "errors", "limits", "live", "changes"];

export type DevDocsSection = { id: DevDocsSectionId; title: string; text: string; /** said as a list under the text */ points?: readonly string[] };
export type DevDocs = {
  label: string;
  headline: string;
  sub: string;
  metaTitle: string;
  metaDescription: string;
  cta: string;
  guideLink: string;
  /** the link from the developer guide (/for/developers) to this page */
  fromGuide: string;
  contents: string;
  firstLabel: string;
  answerLabel: string;
  verifyLabel: string;
  routeHead: { route: string; scope: string; what: string };
  anyKey: string;
  downloads: string;
  openapi: string;
  postman: string;
  errorHead: { status: string; code: string; meaning: string };
  digitHead: { digit: string; outcome: string };
  sections: readonly DevDocsSection[];
  /** one line per route, in the order of ROUTES */
  routes: readonly string[];
  /** one line per error, in the order of ERRORS */
  errors: readonly string[];
  /** the outcome of each last digit, in the order of DIGITS */
  digits: readonly string[];
};

const WORDS = words as unknown as Record<IndustryLang, DevDocs>;
export const devDocsIn = (lang: IndustryLang): DevDocs => WORDS[lang];

/** The address of the reference in a language. */
export const devDocsPath = (lang: IndustryLang): string => (lang === "en" ? "/developers" : `/${lang}/developers`);

/** The routes of the developer API as built, under API_PREFIX (the generated OpenAPI file lists the same twelve: dev-docs.test.tsx keeps them in step). `scope: null` = any key. Kept without the prefix: these are words on a page, not calls the web makes (test/workspace-scope.test.ts reads every quoted API path). */
export const API_PREFIX = ["", "api", "v1"].join("/");
export const ROUTES: readonly { method: "GET" | "POST"; path: string; scope: string | null }[] = [
  { method: "POST", path: "/leads", scope: "leads:write" },
  { method: "GET", path: "/leads/{lead_id}", scope: "leads:read" },
  { method: "GET", path: "/leads", scope: "leads:read" },
  { method: "POST", path: "/calls", scope: "calls:write" },
  { method: "GET", path: "/calls/{call_id}", scope: "calls:read" },
  { method: "GET", path: "/calls", scope: "calls:read" },
  { method: "POST", path: "/campaigns", scope: "campaigns:write" },
  { method: "GET", path: "/campaigns/{campaign_id}", scope: "campaigns:read" },
  { method: "GET", path: "/campaigns", scope: "campaigns:read" },
  { method: "GET", path: "/usage", scope: "usage:read" },
  { method: "GET", path: "/activity", scope: "usage:read" },
  { method: "GET", path: "/me", scope: null },
];

/** The refusals a program meets most (docs/contracts/developer-api.md section 3; every code is in docs/contracts/error-codes.md). */
export const ERRORS: readonly { status: number; code: string }[] = [
  { status: 400, code: "idempotency_key_required" },
  { status: 401, code: "invalid_key" },
  { status: 402, code: "wallet_empty" },
  { status: 403, code: "missing_scope" },
  { status: 403, code: "ip_not_allowed" },
  { status: 404, code: "not_found" },
  { status: 409, code: "idempotency_conflict" },
  { status: 422, code: "consent_required" },
  { status: 422, code: "lead_has_no_number" },
  { status: 422, code: "number_on_dnd" },
  { status: 422, code: "invalid_call" },
  { status: 422, code: "no_usable_contacts" },
  { status: 429, code: "rate_limited" },
  { status: 429, code: "too_many_calls" },
];

/** Test mode: the last digit of the phone number picks the simulated call's outcome. */
export const DIGITS: readonly string[] = ["1", "2", "3", "4", "5", "0, 6-9"];

/** The downloads (static copies of the generated files: docs/contracts/developer-api.md section 3). */
export const OPENAPI_HREF = "/developer-api/openapi.json";
export const POSTMAN_HREF = "/developer-api/postman_collection.json";

/** The first request: placeholders for the address and the key, a made-up person, a made-up number (its last digit 1 = "interested" in test mode). */
export const FIRST_REQUEST = `curl -s -X POST "$BASE_URL/api/v1/leads" \\
  -H "Authorization: Bearer $API_KEY" \\
  -H "Idempotency-Key: $UNIQUE_ID" \\
  -H "Content-Type: application/json" \\
  -d '{"name":"Ravi Kumar","phone":"+919800000001","source":"website","consent":{"given":true,"text":"I agree to be called about my enquiry."}}'`;

/** What comes back (201): the lead, shortened to the fields a program reads first. */
export const FIRST_ANSWER = `{
  "id": "3f1c…",
  "mode": "test",
  "name": "Ravi Kumar",
  "phone": "+919800000001",
  "status": "new",
  "outcome": null,
  "next_step": "call",
  "next_step_at": null,
  "blocked": null,
  "duplicate": false,
  "calls": []
}`;

/** The check of an event's signature in Python (docs/contracts/webhooks-out.md section 4): HMAC-SHA256 of "<t>.<raw body>" with the whole whsec_ secret, a constant-time compare, nothing more than 5 minutes off. */
export const VERIFY_PYTHON = `import hashlib, hmac, time

# raw: the body exactly as it arrived (bytes). header: the Stack19-Signature header. secret: your endpoint's secret.
def is_from_stack19(secret: str, header: str, raw: bytes) -> bool:
    parts = dict(p.split("=", 1) for p in header.split(","))
    t, v1 = parts.get("t", ""), parts.get("v1", "")
    if not t.isdigit() or abs(time.time() - int(t)) > 300:  # more than 5 minutes off
        return False
    mine = hmac.new(secret.encode(), t.encode() + b"." + raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(mine, v1)`;
