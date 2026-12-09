/**
 * The Docs and downloads tab of the Developers page: what it draws, in one place. Developer-facing text, English by design (like the Overview and any API reference); the page's own chrome (headings, sentences around it) is in the dictionary (`dvd.*`).
 * Every route, event and error named here is in docs/contracts/developer-api.md, docs/contracts/webhooks-out.md and the generated docs/contracts/developer-api.openapi.json (a test holds the routes to that file). The code samples are in `docs-samples.json`
 * (a JSON file: its lines hold calls that a source scan must not mistake for code of the app); `{BASE}` is this environment's address (`developerApiBase`). Nothing here holds a secret.
 */
import { developerApiBase } from "./base";
import samples from "./docs-samples.json";
import type { Lang } from "./overview";

export type RequestId = keyof typeof samples.requests;
export type ResponseId = keyof typeof samples.responses;

/** The requests shown with an example, in the order they are used. `answer` is the example answer; the route reads like the API's own. */
export const REQUESTS: readonly { id: RequestId; answer: ResponseId; route: string; text: string }[] = [
  { id: "me", answer: "me", route: "GET /me", text: "Who this key is, and which workspace it belongs to. Needs no scope." },
  { id: "lead", answer: "lead", route: "POST /leads", text: "Add a lead. Needs an Idempotency-Key. The lead must have a phone number or an e-mail, and consent.given must be true." },
  { id: "lead_get", answer: "lead", route: "GET /leads/{id}", text: "Read the lead again: its status and what happens next. Replace LEAD_ID with the id you were given." },
  { id: "call_check", answer: "call_check", route: "POST /calls (dry_run)", text: "Check a call without placing it. Every gate is listed; nobody is dialled and nothing is stored." },
  { id: "call", answer: "call", route: "POST /calls", text: "Place a simulated call to a lead you added. Needs an Idempotency-Key. The call runs about 30 seconds after scheduled_for." },
  { id: "call_get", answer: "call_get", route: "GET /calls/{id}", text: "Read the call: its status, outcome and summary. Replace CALL_ID with the id you were given." },
  { id: "campaign", answer: "campaign", route: "POST /campaigns", text: "Add a list of consented contacts and a job (1 to 500 contacts). Needs an Idempotency-Key. The Owner starts the campaign in the app." },
  { id: "usage", answer: "usage", route: "GET /usage", text: "Your counts for today and this month, and the limits of each key." },
];

/** Every route of the developer API (the generated OpenAPI file lists the same). `scope` is what the key needs. */
export const ROUTES: readonly { route: string; scope: string; text: string }[] = [
  { route: "GET /me", scope: "none", text: "The key and the workspace" },
  { route: "POST /leads", scope: "leads:write", text: "Add a lead (Idempotency-Key needed)" },
  { route: "GET /leads/{id}", scope: "leads:read", text: "One lead" },
  { route: "GET /leads", scope: "leads:read", text: "Leads changed since a time (updated_since, after, limit)" },
  { route: "POST /calls", scope: "calls:write", text: "Place a simulated call, or check one with dry_run" },
  { route: "GET /calls/{id}", scope: "calls:read", text: "One call" },
  { route: "GET /calls", scope: "calls:read", text: "Calls, oldest first (lead_id, after, limit)" },
  { route: "POST /campaigns", scope: "campaigns:write", text: "Add a campaign: a list of contacts and a job (Idempotency-Key needed)" },
  { route: "GET /campaigns/{id}", scope: "campaigns:read", text: "One campaign, with its lead ids" },
  { route: "GET /campaigns", scope: "campaigns:read", text: "Campaigns, oldest first" },
  { route: "GET /usage", scope: "usage:read", text: "Counts and limits" },
  { route: "GET /activity", scope: "usage:read", text: "Your API requests of the last 30 days (before, limit)" },
];

/** The events a webhook address can ask for, and `test.ping` (the test button only). */
export const EVENTS: readonly { event: string; text: string }[] = [
  { event: "call.completed", text: "A call ended: outcome, category, summary, duration. The transcript only if the Owner turned it on." },
  { event: "call.missed", text: "An outgoing call nobody answered, or an incoming call that was missed." },
  { event: "lead.created", text: "A new lead." },
  { event: "lead.updated", text: "A lead's status, source, owner, contact or archived flag changed." },
  { event: "job.outcome", text: "The outcome of a call or follow-up was recorded or corrected." },
  { event: "test.ping", text: "Sent by the test button only. Never retried." },
];

/** The refusals a developer meets (docs/contracts/developer-api.md and error-codes.md). Every refusal has the body {error: {code, message, retry_after, request_id}}. */
export const ERRORS: readonly { code: string; status: number; text: string }[] = [
  { code: "invalid_key", status: 401, text: "The key is missing, unknown, rotated or revoked. Check the Authorization header." },
  { code: "missing_scope", status: 403, text: "The key may not do this. Make a key with the scope." },
  { code: "ip_not_allowed", status: 403, text: "The request came from an address outside the key's allowed list." },
  { code: "idempotency_key_required", status: 400, text: "Add an Idempotency-Key header (1 to 100 characters)." },
  { code: "idempotency_conflict", status: 409, text: "That Idempotency-Key was used with a different body. Use a new key." },
  { code: "consent_required", status: 422, text: "consent.given must be true. We do not call or message without consent." },
  { code: "invalid_lead", status: 422, text: "The lead body is wrong. The answer lists the fields." },
  { code: "invalid_call", status: 422, text: "Only lead_id and dry_run are allowed." },
  { code: "invalid_campaign", status: 422, text: "The campaign body is wrong. The answer lists the fields." },
  { code: "no_usable_contacts", status: 422, text: "Every contact of the campaign was refused; the answer lists them." },
  { code: "lead_has_no_number", status: 422, text: "The lead has no phone number to call." },
  { code: "number_on_dnd", status: 422, text: "The number is on the do-not-disturb list." },
  { code: "wallet_empty", status: 402, text: "The wallet cannot cover the call." },
  { code: "not_found", status: 404, text: "No such lead, call or campaign in this workspace." },
  { code: "rate_limited", status: 429, text: "Too many requests. Wait for Retry-After seconds." },
  { code: "too_many_calls", status: 429, text: "Too many calls open or started. Wait for Retry-After seconds." },
];

/** What the last digit of a test phone number does (docs/contracts/developer-api.md, POST /leads). */
export const TEST_DIGITS = "Test mode: the last digit of the phone number picks the made-up result: 1 interested, 2 not interested, 3 call back, 4 no answer, 5 visit booked, any other digit interested. A number ending 0000 is on the do-not-disturb list, and one ending 9999 has an empty wallet.";

/** The static downloads (public/developer-api/*, copies of docs/contracts/developer-api.openapi.json and developer-api.postman_collection.json: a test holds them equal). The names live here, not in a component: the product name is a literal only in design/brand.ts. */
export const DOWNLOADS = [
  { href: "/developer-api/openapi.json", file: "stack19-developer-api.openapi.json", label: "dvd.dl.openapi" },
  { href: "/developer-api/postman_collection.json", file: "stack19-developer-api.postman_collection.json", label: "dvd.dl.postman" },
] as const;
/** The header every test-mode answer carries (shown in the words of "Test keys and live keys"). */
export const MODE_HEADER = "Stack19-Mode: test";

const bare = (address: string): string => address.replace(/\/api\/v1$/, "");
/** The address to give Postman or a code generator as `base_url`: this environment's API without the `/api/v1` (the file's routes include it). */
export const rootAddress = (address: string = developerApiBase()): string => bare(address);

const put = (text: string, address: string): string => text.replaceAll("{BASE}", address);
export const requestSample = (id: RequestId, lang: Lang, address: string = developerApiBase()): string => put(samples.requests[id][lang], address);
export const answerSample = (id: ResponseId): string => samples.responses[id];
export const errorSample = (): string => samples.responses.error;
export const hookSample = (name: "headers" | "lead_created" | "call_completed" | "verify_node" | "verify_python"): string => samples.webhook[name];
