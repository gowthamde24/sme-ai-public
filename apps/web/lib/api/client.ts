import type { ApiError, Me, TenantDetail } from "@contracts";

/**
 * Server-side client for the FastAPI service. Runs on the server only, with the signed-in user's
 * own access token. Responses are validated, not trusted: a body that does not match the contract
 * is an error, never rendered.
 */
export class ApiAuthError extends Error {}

export class ApiRequestError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    /** A closed reason code the API adds to a refusal of the lifecycle's rules (orders); never free text. */
    readonly reason?: string,
    /** `ai_paused_until` only: the ISO time the AI features can be used again (the allowance of the day or the month is used up). */
    readonly until?: string,
    /** A 429 or a 503 only: the seconds the API asks the caller to wait (its Retry-After header), when it gave a sensible number. */
    readonly retryAfter?: number,
    /** Closed extras of a few refusals (the Jobs contract): `approval {id, kind}` of a `409 approval_needed`, and the `fields` of a `422 setting_invalid`. Never free text. */
    readonly extra?: RefusalExtra,
  ) {
    super(message);
  }
}

export type RefusalExtra = { approval?: { id: string; kind: string }; fields?: string[]; /** A `422 kyc_fields_invalid`: each bad field with ONE closed word (never the value). */ reasons?: Record<string, string>; /** A `402 credits_needed` (the money step of the phone account): what is missing from the credits, as the API says it (paise and a ready sentence part such as "₹499"). */ needed?: { paise: number | null; text: string }; /** `409 free_minutes_used_up` (read by ./free-minutes, server only): the free minutes of the month and the day they restart (YYYY-MM-DD). */ free?: { minutes: number; restartsOn: string }; /** `429 ai_paused_until` of a PAYING workspace (C1, 14 Dec 2026): its daily AI cap was reached; the web says the calm payer sentence. */ payer?: true; /** `409` of `POST /prices` (all or nothing): each row with its closed result and reason (never a value). */ rows?: { kind: string; id: string; column?: string; result: string; reason?: string }[] };
const CLOSED = /^[A-Za-z0-9_.:-]{1,80}$/;
/** The closed extras of a refusal body: `approval` (top level of the body, or inside `error`) and `fields` (the same); anything that is not a short closed word is dropped. */
function extraOf(body: unknown, err: ApiError["error"] | null): RefusalExtra | undefined {
  const top = isRecord(body) ? body : {};
  const inner = err ? (err as unknown as Record<string, unknown>) : {};
  const approval = isRecord(top.approval) ? top.approval : isRecord(inner.approval) ? inner.approval : null;
  const fieldsRaw = Array.isArray(inner.fields) ? inner.fields : Array.isArray(top.fields) ? top.fields : null;
  const out: RefusalExtra = {};
  if (approval && typeof approval.id === "string" && CLOSED.test(approval.id) && typeof approval.kind === "string" && CLOSED.test(approval.kind)) out.approval = { id: approval.id, kind: approval.kind };
  if (fieldsRaw) {
    const fields = fieldsRaw.filter((f): f is string => typeof f === "string" && CLOSED.test(f) && f.length <= 40).slice(0, 10);
    if (fields.length > 0) out.fields = fields;
  }
  const reasonsRaw = isRecord(inner.reasons) ? inner.reasons : isRecord(top.reasons) ? top.reasons : null;
  if (reasonsRaw) {
    const reasons: Record<string, string> = {};
    for (const [k, w] of Object.entries(reasonsRaw).slice(0, 20)) if (CLOSED.test(k) && typeof w === "string" && CLOSED.test(w)) reasons[k] = w;
    if (Object.keys(reasons).length > 0) out.reasons = reasons;
  }
  // `402 credits_needed`: `needed_text` / `needed_paise` on the error, at the top, inside an `extra`, or as `extra.needed {text, paise}` (C1, 18 Dec 2026: the KYC 402 sends them under `extra`)
  const extras = [inner, top, isRecord(inner.extra) ? inner.extra : {}, isRecord(top.extra) ? top.extra : {}];
  const nested = extras.map((x) => (isRecord(x.needed) ? x.needed : {}));
  const text = [...extras.map((x) => x.needed_text), ...nested.map((x) => x.text)].find((v): v is string => typeof v === "string" && v.length > 0 && v.length <= 40) ?? null;
  const paiseRaw = [...extras.map((x) => x.needed_paise), ...nested.map((x) => x.paise)].find((v): v is number => typeof v === "number") ?? null;
  if (text) out.needed = { paise: paiseRaw !== null && Number.isInteger(paiseRaw) && paiseRaw >= 0 ? paiseRaw : null, text };
  if (inner.payer === true || top.payer === true) out.payer = true;
  const rowsRaw = Array.isArray(top.items) ? top.items : null;
  if (rowsRaw) {
    const rows = rowsRaw
      .filter(isRecord)
      .map((r) => ({ kind: r.kind, id: r.id, column: r.column, result: r.result, reason: r.reason }))
      .filter((r): r is { kind: string; id: string; column: string | undefined; result: string; reason: string | undefined } => [r.kind, r.id, r.result].every((v) => typeof v === "string" && CLOSED.test(v as string)))
      .slice(0, 100)
      .map((r) => ({ kind: r.kind, id: r.id, ...(typeof r.column === "string" && CLOSED.test(r.column) ? { column: r.column } : {}), result: r.result, ...(typeof r.reason === "string" && CLOSED.test(r.reason) ? { reason: r.reason } : {}) }));
    if (rows.length > 0) out.rows = rows;
  }
  return out.approval || out.fields || out.reasons || out.needed || out.payer || out.rows ? out : undefined;
}

export class ApiContractError extends Error {}

const ROLES = ["owner", "admin", "sales", "viewer"] as const;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isString(value: unknown): value is string {
  return typeof value === "string";
}

function isRole(value: unknown): value is Me["memberships"][number]["role"] {
  return (
    typeof value === "string" && (ROLES as readonly string[]).includes(value)
  );
}

export function parseMe(json: unknown): Me {
  if (
    !isRecord(json) ||
    !isString(json.user_id) ||
    !Array.isArray(json.memberships)
  ) {
    throw new ApiContractError("Unexpected /v1/me response.");
  }
  const memberships = json.memberships.map((m: unknown) => {
    if (
      !isRecord(m) ||
      !isRole(m.role) ||
      !isRecord(m.tenant) ||
      !isString(m.tenant.id) ||
      !isString(m.tenant.name) ||
      !isString(m.tenant.slug)
    ) {
      throw new ApiContractError("Unexpected membership in /v1/me response.");
    }
    return {
      role: m.role,
      tenant: { id: m.tenant.id, name: m.tenant.name, slug: m.tenant.slug },
    };
  });
  return { user_id: json.user_id, memberships };
}

export function parseTenantDetail(json: unknown): TenantDetail {
  if (
    !isRecord(json) ||
    !isString(json.id) ||
    !isString(json.name) ||
    !isString(json.slug) ||
    !isRole(json.role)
  ) {
    throw new ApiContractError("Unexpected tenant response.");
  }
  return { id: json.id, name: json.name, slug: json.slug, role: json.role };
}

/**
 * Every call from the web's SERVER to the API goes through this `fetch`, which shadows the global one inside this file. When ORIGIN_LOCK_SECRET is set (job DT, docs/runbooks/origin-lock.md) the API answers only
 * requests that carry it in X-Stack19-Origin; unset = nothing is added.
 */
export { fetch as originFetch }; // (the server-only helpers in their own files use the same locked fetch: lib/api/public-stream.ts)
const fetch = (url: string, init: RequestInit = {}): Promise<Response> => {
  const secret = process.env.ORIGIN_LOCK_SECRET;
  if (!secret) return globalThis.fetch(url, init);
  return globalThis.fetch(url, { ...init, headers: { ...(init.headers as Record<string, string> | undefined), "X-Stack19-Origin": secret } });
};

export function apiBaseUrl(): string {
  const base = process.env.NEXT_PUBLIC_API_BASE_URL;
  if (!base) {
    if (process.env.NODE_ENV === "production") {
      throw new Error("NEXT_PUBLIC_API_BASE_URL is required in production.");
    }
    return "http://localhost:8000";
  }
  return base.replace(/\/+$/, "");
}

function untilOf(err: ApiError["error"] | null): string | undefined {
  const until = err ? (err as unknown as { until?: unknown }).until : undefined;
  return typeof until === "string" && until.length <= 40 ? until : undefined;
}

function reasonOf(err: ApiError["error"] | null): string | undefined {
  const reason = err ? (err as unknown as { reason?: unknown }).reason : undefined;
  return typeof reason === "string" ? reason : undefined;
}


/** The seconds in a Retry-After header, or undefined (an HTTP date, a negative or an absurd number is not used). */
export function retryAfterSeconds(value: string | null): number | undefined {
  if (value === null || !/^\d{1,5}$/.test(value.trim())) return undefined;
  const n = Number(value.trim());
  return n >= 1 && n <= 86_400 ? n : undefined;
}

/**
 * The error a refused answer becomes (one place for apiRequest, the raw upload and the file download). The API's own refusals carry `{error: {code, message}}`; the rate limiter's 429 is `{error: "rate_limited"}`
 * with a Retry-After header, and a body over the ceiling is `{error: "payload_too_large"}`: a plain string code. Nothing from the body but a closed code and the API's fixed sentence is kept.
 */
export function refusal(status: number, body: unknown, retryAfterHeader: string | null = null): ApiRequestError {
  const raw = isRecord(body) ? body.error : null;
  const err = isRecord(raw) ? (raw as ApiError["error"]) : null;
  const plain = typeof raw === "string" && /^[a-z_]{1,40}$/.test(raw) ? raw : null;
  const code = err && isString(err.code) ? err.code : (plain ?? (status === 429 ? "rate_limited" : "http_error"));
  // since job CD every refusal is {error: {code, message, retry_after, request_id}}: the seconds are in the body as well as in the header (the header wins)
  const inBody = err && typeof (err as { retry_after?: unknown }).retry_after === "number" ? retryAfterSeconds(String((err as { retry_after: number }).retry_after)) : undefined;
  return new ApiRequestError(status, code, err && isString(err.message) ? err.message : "Request failed.", reasonOf(err), untilOf(err), status === 429 || status === 503 ? (retryAfterSeconds(retryAfterHeader) ?? inBody) : undefined, extraOf(body, err));
}

/** The API says it is busy right now (its page-read limiter, C1's Phase 1: `503 {error:{code:"busy"}}` with Retry-After): try again shortly, it is not a failure. */
export const isBusy = (error: unknown): boolean => error instanceof ApiRequestError && error.status === 503 && error.code === "busy";

/** A read that was told "busy" waits what the API asked (at most this long) and asks ONCE more; every other failure, a 502 above all, is never asked again at once. */
const BUSY_WAIT_MAX_S = 3;
const BUSY_WAIT_DEFAULT_S = 2;

export async function apiRequest(path: string, accessToken: string, init: RequestInit = {}): Promise<unknown> {
  // REQUEST_MEMO=1 (lib/api/request-memo.ts): once a render activated it, an identical GET of the same request is asked once. Server only (the test is false in the browser's build, so the branch and its file are not part of a page's script).
  if (typeof window === "undefined" && process.env.REQUEST_MEMO === "1") return (await import("./request-memo")).memoRequest(path, accessToken, init, () => apiRequestDirect(path, accessToken, init));
  return apiRequestDirect(path, accessToken, init);
}

async function apiRequestDirect(path: string, accessToken: string, init: RequestInit): Promise<unknown> {
  // BOOTSTRAP=1 (lib/api/bootstrap.ts, C1's Phase 1): after the workspace layout has primed it, a GET of one of the layout's routes is answered from the ONE bootstrap request. Server only: the test below is false in the browser's
  // build, so the branch and the file it loads are never part of a page's script.
  if (typeof window === "undefined" && (init.method === undefined || init.method === "GET") && (process.env.BOOTSTRAP === "1" || process.env.TODAY_SUMMARY_SCREENS === "1")) {
    const hit = await (await import("./today-summary")).primedPart(path); // (the bootstrap first, then the Today summary: lib/api/today-summary.ts)
    if (hit !== undefined) return hit.body;
  }
  try {
    return await apiRequestOnce(path, accessToken, init);
  } catch (error) {
    if (!isBusy(error) || (init.method !== undefined && init.method !== "GET")) throw error;
    const wait = Math.min((error as ApiRequestError).retryAfter ?? BUSY_WAIT_DEFAULT_S, BUSY_WAIT_MAX_S);
    await new Promise((resolve) => setTimeout(resolve, wait * 1000));
    return apiRequestOnce(path, accessToken, init);
  }
}

/** One ask, no busy retry and no bootstrap (the bootstrap request itself uses this). On the server a read waits for its turn first (lib/api/limit.ts: at most a few at once for one person); the browser's build skips that. */
export async function apiRequestOnce(path: string, accessToken: string, init: RequestInit = {}): Promise<unknown> {
  if (typeof window !== "undefined") return askApi(path, accessToken, init);
  const release = await (await import("./limit")).acquireRead(accessToken, init.method);
  try {
    return await askApi(path, accessToken, init);
  } finally {
    release();
  }
}

async function askApi(
  path: string,
  accessToken: string,
  init: RequestInit = {},
): Promise<unknown> {
  const base = apiBaseUrl(); // misconfiguration must surface as itself, not as "unreachable"
  let response: Response;
  try {
    response = await fetch(`${base}${path}`, {
      ...init,
      cache: "no-store",
      headers: {
        ...(init.body ? { "Content-Type": "application/json" } : {}),
        Authorization: `Bearer ${accessToken}`,
      },
    });
  } catch {
    throw new ApiRequestError(
      503,
      "api_unreachable",
      "The API is unreachable.",
    );
  }

  let body: unknown = null;
  try {
    body = await response.json();
  } catch {
    // non-JSON body; handled by the status checks below
  }

  if (response.status === 401)
    throw new ApiAuthError("The API rejected the session.");
  if (!response.ok) {
    const refused = refusal(response.status, body, response.headers.get("Retry-After"));
    // server only (the test is false in the browser's build, so none of this is part of a page's script)
    if (typeof window === "undefined") (await import("./free-minutes")).keepFreeMinutes(refused, body);
    throw refused;
  }
  return body;
}

export async function fetchMe(accessToken: string): Promise<Me> {
  return parseMe(await apiRequest("/v1/me", accessToken));
}

/** One workspace as the caller sees it (name, slug and the caller's role). 404 = not found / not a member. */
export async function fetchTenant(
  accessToken: string,
  tenantId: string,
): Promise<TenantDetail> {
  return parseTenantDetail(
    await apiRequest(
      `/v1/tenants/${encodeURIComponent(tenantId)}`,
      accessToken,
    ),
  );
}

export async function createTenant(
  accessToken: string,
  name: string,
  slug: string,
  pack?: string,
): Promise<TenantDetail> {
  // `pack` (optional, C1's first-run contract section 3): the business type chosen when the workspace is made; omitted = the API's own default
  return parseTenantDetail(
    await apiRequest("/v1/tenants", accessToken, {
      method: "POST",
      body: JSON.stringify(pack ? { name, slug, pack } : { name, slug }),
    }),
  );
}

export interface ExportDownloadResult {
  content: string;
  sha256: string;
  rowCount: number;
  contentType: string;
}

/**
 * A POST whose answer is a STREAM of server-sent events (the Main agent). The status is judged before any byte is read, exactly as apiRequest does: a 401 is an
 * ApiAuthError and any other refusal an ApiRequestError with the API's fixed code and sentence; only a 200 comes back as a Response whose body the caller reads.
 */
export async function apiStreamRequest(path: string, accessToken: string, body: unknown): Promise<Response> {
  return streamPost(path, accessToken, "application/json", JSON.stringify(body));
}

/** The same, for a body that is a file sent as it is (a recording for the voice route, job BF): its own Content-Type, the status judged before any byte of the answer is read. */
export async function apiStreamUpload(path: string, accessToken: string, body: ArrayBuffer, contentType: string): Promise<Response> {
  return streamPost(path, accessToken, contentType, body);
}

async function streamPost(path: string, accessToken: string, contentType: string, body: string | ArrayBuffer): Promise<Response> {
  const base = apiBaseUrl();
  let response: Response;
  try {
    response = await fetch(`${base}${path}`, {
      method: "POST",
      cache: "no-store",
      headers: { "Content-Type": contentType, Accept: "text/event-stream", Authorization: `Bearer ${accessToken}` },
      body,
    });
  } catch {
    throw new ApiRequestError(503, "api_unreachable", "The API is unreachable.");
  }
  if (response.status === 401) throw new ApiAuthError("The API rejected the session.");
  if (!response.ok) {
    let errBody: unknown = null;
    try {
      errBody = await response.json();
    } catch {
      // non-JSON body
    }
    const err = isRecord(errBody) && isRecord(errBody.error) ? (errBody.error as ApiError["error"]) : null;
    throw new ApiRequestError(
      response.status,
      err && isString(err.code) ? err.code : "http_error",
      err && isString(err.message) ? err.message : "Request failed.",
      undefined,
      untilOf(err),
    );
  }
  if (!response.body) throw new ApiContractError("The stream has no body.");
  return response;
}

/**
 * A POST whose BODY is a file, sent as it is with its own Content-Type (a photo of the catalogue: the API reads the raw body, not JSON). The status is judged exactly as apiRequest does, and the
 * answer is JSON. The caller has already checked the size and the type; the API checks them again from the bytes.
 */
export async function apiUploadRequest(path: string, accessToken: string, body: ArrayBuffer | Blob, contentType: string): Promise<unknown> {
  const base = apiBaseUrl();
  let response: Response;
  try {
    response = await fetch(`${base}${path}`, {
      method: "POST",
      cache: "no-store",
      headers: { "Content-Type": contentType, Authorization: `Bearer ${accessToken}` },
      body,
    });
  } catch {
    throw new ApiRequestError(503, "api_unreachable", "The API is unreachable.");
  }
  let json: unknown = null;
  try {
    json = await response.json();
  } catch {
    // non-JSON body; handled by the status checks below
  }
  if (response.status === 401) throw new ApiAuthError("The API rejected the session.");
  if (!response.ok) throw refusal(response.status, json, response.headers.get("Retry-After"));
  return json;
}

export async function apiExportRequest(
  path: string,
  accessToken: string,
  body: unknown,
): Promise<ExportDownloadResult> {
  const base = apiBaseUrl();
  let response: Response;
  try {
    response = await fetch(`${base}${path}`, {
      method: "POST",
      cache: "no-store",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${accessToken}`,
      },
      body: JSON.stringify(body),
    });
  } catch {
    throw new ApiRequestError(
      503,
      "api_unreachable",
      "The API is unreachable.",
    );
  }

  if (response.status === 401)
    throw new ApiAuthError("The API rejected the session.");
  if (!response.ok) {
    let errBody: unknown = null;
    try {
      errBody = await response.json();
    } catch {
      // non-JSON body
    }
    const err =
      isRecord(errBody) && isRecord(errBody.error)
        ? (errBody.error as ApiError["error"])
        : null;
    throw new ApiRequestError(
      response.status,
      err && isString(err.code) ? err.code : "http_error",
      err && isString(err.message) ? err.message : "Request failed.",
    );
  }

  const content = await response.text();
  const sha256 = response.headers.get("X-Export-Sha256") || "";
  const rowCount = parseInt(response.headers.get("X-Export-Rows") || "0", 10);
  const contentType =
    response.headers.get("Content-Type") || "text/csv; charset=utf-8";

  return { content, sha256, rowCount, contentType };
}

export interface FileDownload {
  bytes: ArrayBuffer;
  contentType: string;
  /** The file name the API suggested (its Content-Disposition), or null. */
  filename: string | null;
  /** The few X- headers the screens show (counts and a hash), by lower-case name. */
  headers: Record<string, string>;
}

const SHOWN_HEADERS = ["x-export-id", "x-export-sales", "x-export-payments", "x-content-sha256"] as const;

/** The name in a Content-Disposition header, only if it is a plain safe file name (letters, digits, dot, dash, underscore). */
export function suggestedFilename(disposition: string | null): string | null {
  const m = disposition ? /filename="?([A-Za-z0-9._-]{1,120})"?\s*(?:;|$)/.exec(disposition) : null;
  return m && /[A-Za-z0-9]/.test(m[1]) ? m[1] : null;
}

/** A POST (JSON body) whose good answer is a FILE, as bytes. The status is judged first, exactly as apiRequest does. */
export async function apiDownloadRequest(path: string, accessToken: string, body: unknown): Promise<FileDownload> {
  const base = apiBaseUrl();
  let response: Response;
  try {
    response = await fetch(`${base}${path}`, { method: "POST", cache: "no-store", headers: { "Content-Type": "application/json", Authorization: `Bearer ${accessToken}` }, body: JSON.stringify(body) });
  } catch {
    throw new ApiRequestError(503, "api_unreachable", "The API is unreachable.");
  }
  if (response.status === 401) throw new ApiAuthError("The API rejected the session.");
  if (!response.ok) {
    let errBody: unknown = null;
    try {
      errBody = await response.json();
    } catch {
      // non-JSON body
    }
    throw refusal(response.status, errBody, response.headers.get("Retry-After"));
  }
  const headers: Record<string, string> = {};
  for (const name of SHOWN_HEADERS) {
    const v = response.headers.get(name);
    if (v !== null && v.length <= 100) headers[name] = v;
  }
  return { bytes: await response.arrayBuffer(), contentType: response.headers.get("Content-Type") ?? "application/octet-stream", filename: suggestedFilename(response.headers.get("Content-Disposition")), headers };
}

/** A GET (or, with `post`, a POST) whose good answer is a SOUND or another small file, as bytes (job DQ part 3: a voice sample). The status is judged first; an answer longer than `max` bytes is refused. */
export async function apiBinaryRequest(path: string, accessToken: string, max: number, post?: { body: unknown }): Promise<{ bytes: ArrayBuffer; contentType: string; voiceId?: string | null }> {
  const base = apiBaseUrl();
  let response: Response;
  try {
    // `post`: the sound comes from a POST with a JSON body (a pronunciation preview: nothing is saved)
    response = await fetch(`${base}${path}`, { cache: "no-store", ...(post ? { method: "POST", body: JSON.stringify(post.body) } : {}), headers: { Authorization: `Bearer ${accessToken}`, ...(post ? { "Content-Type": "application/json" } : {}) } });
  } catch {
    throw new ApiRequestError(503, "api_unreachable", "The API is unreachable.");
  }
  if (response.status === 401) throw new ApiAuthError("The API rejected the session.");
  if (!response.ok) {
    let errBody: unknown = null;
    try {
      errBody = await response.json();
    } catch {
      // non-JSON body
    }
    throw refusal(response.status, errBody, response.headers.get("Retry-After"));
  }
  const length = Number(response.headers.get("Content-Length") ?? "0");
  if (length > max) throw new ApiContractError("The file is too large.");
  const bytes = await response.arrayBuffer();
  if (bytes.byteLength > max) throw new ApiContractError("The file is too large.");
  const voice = response.headers.get("X-Voice-Id");
  return { bytes, contentType: response.headers.get("Content-Type") ?? "application/octet-stream", voiceId: voice !== null && /^[a-z0-9][a-z0-9_.-]{1,59}$/.test(voice) ? voice : null }; // (the voice that spoke a preview, when the API says it)
}

/** A POST whose body is a multipart form (typing by voice: the recording), answered with JSON. The status is judged as for every other request; a rejected session is ApiAuthError. The form is the caller's: nothing here reads or keeps it. */
export async function apiFormRequest(path: string, accessToken: string, form: FormData): Promise<unknown> {
  const base = apiBaseUrl();
  let response: Response;
  try {
    response = await fetch(`${base}${path}`, { method: "POST", body: form, cache: "no-store", headers: { Authorization: `Bearer ${accessToken}` } });
  } catch {
    throw new ApiRequestError(503, "api_unreachable", "The API is unreachable.");
  }
  if (response.status === 401) throw new ApiAuthError("The API rejected the session.");
  let json: unknown = null;
  try {
    json = await response.json();
  } catch {
    // a body that is not JSON
  }
  if (!response.ok) throw refusal(response.status, json, response.headers.get("Retry-After"));
  return json;
}

/** The API's public address, as a calendar app or a phone must be given it (the browser never calls the API itself; this is only for a link a person copies). */
export function publicApiBase(): string {
  return apiBaseUrl();
}

/** A request to a public route (no sign-in: `GET /v1/policies/current`, `POST /v1/public/waitlist`): no Authorization header. The status is judged as for every other request; a rejected session cannot happen here, so a 401 is just a refusal. */
export async function apiPublicRequest(path: string, init: { method?: "GET" | "POST"; body?: unknown; headers?: Record<string, string> } = {}): Promise<unknown> {
  // the live website (SITE_MODE=website) asks the API named by WAITLIST_API_BASE at each request, never the address built into its image (lib/waitlist/api-base.ts; loaded only then, so no page's JS carries it)
  const base = (process.env.SITE_MODE === "website" && (await import("@/lib/waitlist/api-base")).waitlistApiBase()) || apiBaseUrl();
  let response: Response;
  try {
    response = await fetch(`${base}${path}`, { cache: "no-store", method: init.method ?? "GET", ...(init.body === undefined ? {} : { body: JSON.stringify(init.body) }), headers: { ...(init.body === undefined ? {} : { "Content-Type": "application/json" }), ...init.headers } });
  } catch {
    throw new ApiRequestError(503, "api_unreachable", "The API is unreachable.");
  }
  let body: unknown = null;
  try {
    body = await response.json();
  } catch {
    // non-JSON body; handled by the status check below
  }
  if (!response.ok) throw refusal(response.status, body, response.headers.get("Retry-After"));
  return body;
}
