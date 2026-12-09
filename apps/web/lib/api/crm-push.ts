import { ApiAuthError, ApiContractError, ApiRequestError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";
import { languageParam } from "./language-param";
import { bool, int, isRec, iso, optInt, optIso, optStr, readRows, rec, str, uuid } from "./shape";
import { ERROR_WORDS, PULL_EVERY, type ErrorWord, type PullEvery } from "@/lib/connectors/crm-words";
import { SEND_SOURCES, type SendSource } from "@/lib/connectors/send-sources";

/**
 * Results into the business's own CRM or sheet (C1's docs/contracts/crm-push.md, 25 Nov 2026; API flag CRM_PUSH, 404 while off). SERVER ONLY, with the person's own token. Owner and Admin read; a change needs the second factor.
 * A key is typed into the connect form and goes to the API ONLY: no answer carries one, so none can be shown again; the log has no body and no address, only a status, a count, a closed result word and a closed error word.
 */
const base = (tenantId: string): string => {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("tenant id");
  return `/v1/tenants/${tenantId}/connectors/crm`;
};
const TYPE = /^[a-z0-9_]{2,30}$/;
const typePath = (tenantId: string, type: string, tail = ""): string => {
  if (!TYPE.test(type)) throw new ApiContractError("connector type");
  return `${base(tenantId)}/${type}${tail}`;
};

export const STATES = ["connected", "not_connected", "needs_setup"] as const;
export { ERROR_WORDS, PULL_EVERY };
export type { ErrorWord, PullEvery };
export const RESULT_WORDS = ["created", "updated", "noted", "appended", "skipped"] as const;
export const DELIVERY_STATUS = ["pending", "retrying", "delivered", "skipped", "dead"] as const;

export type Field = { key: string; label: string; help: string; example: string };
export type LastTest = { at: string; ok: boolean; reason: ErrorWord | null };
/** The lead pull of a connection (C1's crm-push.md, 5 Dec 2026). `lastError` is one closed word (auth, rate_limited, or another). */
export type Pull = { on: boolean; since: string | null; lastAt: string | null; lastError: string | null; received: number; lastReceivedAt: string | null; /** how often it reads, in minutes (5 when the API says nothing) */ everyMin: PullEvery; /** "Every minute" is switched on for this workspace and tool */ fastAllowed: boolean; /** when "Read now" was last asked */ readNowAt: string | null };
/**
 * "Which leads to send" to a tool (C1's crm-push.md, 7 Dec 2026): every new lead, only the leads from chosen places, or only people who had already agreed when the lead arrived. `sources` are the API's closed words; a lead that is left out shows as Skipped in the delivery log.
 */
export type { SendSource };
export const SEND_WHICH = ["all", "sources", "consented"] as const;
export type Send = { which: (typeof SEND_WHICH)[number]; sources: SendSource[] };
function parseSend(v: unknown): Send | null {
  if (!isRec(v) || !(SEND_WHICH as readonly unknown[]).includes(v.which)) return null;
  const sources = Array.isArray(v.sources) ? v.sources.filter((s): s is SendSource => (SEND_SOURCES as readonly unknown[]).includes(s)).slice(0, 15) : [];
  return { which: v.which as Send["which"], sources };
}
export type Connection = { id: string; config: Record<string, string>; mapping: Record<string, string>; events: string[]; active: boolean; failing: boolean; deadLetters7d: number; lastDeliveredAt: string | null; lastTest: LastTest | null; /** the lead pull ("Also bring new leads from <tool>"; the API's `pull`), null when the answer has none */ pull: Pull | null; /** which leads are sent to this tool (the API's `send`); null when the answer has none (an older API: the choice is not drawn) */ send: Send | null; /** Google Sheets: which way this connection writes (the shared sheet, or the script), when the API says; null otherwise */ way: "shared" | "script" | null };
export type Card = {
  type: string;
  label: string;
  state: (typeof STATES)[number];
  needsSetup: string | null;
  credentials: Field[];
  settings: Field[];
  targets: { field: string; label: string }[];
  ourFields: { key: string; label: string }[];
  defaultMapping: Record<string, string>;
  usesNotes: boolean;
  noteValue: string;
  setupSteps: string[];
  script: string | null;
  /** the API's `oauth: {start: true}`: the card is connected by ONE button (sign in at the other tool), not by typed keys */
  oauthStart: boolean;
  /** the API's `oauth.variants` (a closed few words: HubSpot ["eu"], Salesforce ["sandbox"]): one small tick on the Connect button */
  oauthVariants: string[];
  /** the API's `can_pull`: this tool's new leads can be brought into Leads (the switch on the card) */
  canPull: boolean;
  /** Google Sheets only, and only where our service-account key exists: the NO-SCRIPT way (the shop shares its sheet with `address` as Editor and pastes the sheet's address); null = the script way only */
  shared: SharedWay | null;
  connection: Connection | null;
};
export type SharedWay = { address: string; credentials: Field[]; setupSteps: string[] };
export type ConnectorsPage = { items: Card[]; events: string[]; available: boolean };

const strMap = (v: unknown, what: string, max = 40): Record<string, string> => {
  const r = rec(v ?? {}, what);
  const out: Record<string, string> = {};
  for (const [k, val] of Object.entries(r)) {
    if (Object.keys(out).length >= max) throw new ApiContractError(what);
    out[str(k, what, 60)] = str(val, what, 300);
  }
  return out;
};
const field = (v: unknown): Field => {
  const r = rec(v, "field");
  return { key: str(r.key, "key", 40), label: str(r.label, "label", 120), help: str(r.help ?? "", "help", 400), example: str(r.example ?? "", "example", 200) };
};
const errorWord = (v: unknown): ErrorWord | null => ((ERROR_WORDS as readonly string[]).includes(v as string) ? (v as ErrorWord) : null);

export function parseConnection(json: unknown): Connection {
  const x = rec(json, "connection");
  const h = rec(x.health ?? {}, "health");
  const t = x.last_test === null || x.last_test === undefined ? null : rec(x.last_test, "last_test");
  return {
    id: uuid(x.id, "id"),
    config: strMap(x.config, "config"),
    mapping: strMap(x.mapping, "mapping"),
    events: readRows(x.events, "events", (e) => str(e, "event", 40), 10),
    active: bool(x.active, "active"),
    failing: h.status === "failing",
    deadLetters7d: optInt(h.dead_letters_7d, "dead_letters_7d", 0, 1_000_000) ?? 0,
    lastDeliveredAt: optIso(h.last_delivered_at, "last_delivered_at"),
    lastTest: t ? { at: iso(t.at, "at"), ok: bool(t.ok, "ok"), reason: errorWord(t.reason) } : null,
    pull: parsePull(x.pull),
    send: parseSend(x.send),
    // C1's proposed `config.way` (saved at connect time; a connection made before it has none)
    way: isRec(x.config) && (x.config.way === "shared" || x.config.way === "script") ? x.config.way : null,
  };
}
function parsePull(v: unknown): Pull | null {
  if (!isRec(v)) return null;
  const e = v.last_error;
  return {
    on: v.on === true,
    since: optIso(v.since, "since"),
    lastAt: optIso(v.last_at, "last_at"),
    lastError: typeof e === "string" && /^[a-z_]{1,30}$/.test(e) ? e : null,
    received: optInt(v.received, "received", 0, 10_000_000) ?? 0,
    lastReceivedAt: optIso(v.last_received_at, "last_received_at"),
    everyMin: (PULL_EVERY as readonly unknown[]).includes(v.every_min) ? (v.every_min as PullEvery) : 5,
    fastAllowed: v.fast_allowed === true,
    readNowAt: optIso(v.read_now_at, "read_now_at"),
  };
}

const ACCOUNT_ADDRESS = /^[^\s@<>"']{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,}$/;
/** The shared way of the Google Sheets card (C1's crm-push.md "the second way"): an address of our service account (shown as text and copied, never followed), the field to paste the sheet's address into, and the steps. Anything off = no shared way drawn. */
function parseShared(v: unknown): SharedWay | null {
  if (!isRec(v) || typeof v.address !== "string" || v.address.length > 254 || !ACCOUNT_ADDRESS.test(v.address)) return null;
  const credentials = readRows(v.credentials, "shared credentials", field, 3);
  return credentials.length === 0 ? null : { address: v.address, credentials, setupSteps: readRows(v.setup_steps ?? [], "shared setup_steps", (s) => str(s, "step", 400), 10) };
}

export function parseCard(json: unknown): Card {
  const x = rec(json, "card");
  const state = (STATES as readonly string[]).includes(x.state as string) ? (x.state as Card["state"]) : null;
  if (!state) throw new ApiContractError("state");
  return {
    type: str(x.type, "type", 30),
    label: str(x.label, "label", 60),
    state,
    needsSetup: optStr(x.needs_setup, "needs_setup", 400),
    credentials: readRows(x.credentials, "credentials", field, 6),
    settings: readRows(x.settings, "settings", field, 6),
    targets: readRows(x.targets, "targets", (r) => ({ field: str(rec(r, "target").field, "field", 60), label: str(rec(r, "target").label, "label", 80) }), 40),
    ourFields: readRows(x.our_fields, "our_fields", (r) => ({ key: str(rec(r, "ours").key, "key", 20), label: str(rec(r, "ours").label, "label", 120) }), 20),
    defaultMapping: strMap(x.default_mapping, "default_mapping"),
    usesNotes: bool(x.uses_notes, "uses_notes"),
    noteValue: str(x.note_value, "note_value", 20),
    setupSteps: readRows(x.setup_steps, "setup_steps", (s) => str(s, "step", 400), 10),
    script: optStr(x.script, "script", 20_000),
    oauthStart: isRec(x.oauth) && x.oauth.start === true,
    canPull: x.can_pull === true,
    shared: parseShared(x.shared),
    oauthVariants: isRec(x.oauth) && Array.isArray(x.oauth.variants) ? x.oauth.variants.filter((v): v is string => typeof v === "string" && /^[a-z_]{1,20}$/.test(v)).slice(0, 4) : [],
    connection: x.connection === null || x.connection === undefined ? null : parseConnection(x.connection),
  };
}

export function parsePage(json: unknown): ConnectorsPage {
  const x = rec(json, "connectors");
  return {
    items: readRows(x.items, "items", parseCard, 30),
    events: readRows(x.events, "events", (e) => str(rec(e, "event").event, "event", 40), 10),
    available: x.available === true,
  };
}

export type Delivery = { id: string; event: string; status: (typeof DELIVERY_STATUS)[number]; attempts: number; code: number | null; result: (typeof RESULT_WORDS)[number] | null; error: ErrorWord | null; createdAt: string };
export type Deliveries = { items: Delivery[]; nextBefore: string | null };
export function parseDeliveries(json: unknown): Deliveries {
  const x = rec(json, "deliveries");
  return {
    items: readRows(x.items, "items", (r) => {
      const d = rec(r, "delivery");
      const status = (DELIVERY_STATUS as readonly string[]).includes(d.status as string) ? (d.status as Delivery["status"]) : null;
      if (!status) throw new ApiContractError("status");
      const result = (RESULT_WORDS as readonly string[]).includes(d.result as string) ? (d.result as Delivery["result"]) : null;
      return { id: uuid(d.id, "id"), event: str(d.event, "event", 40), status, attempts: int(d.attempts, "attempts", 0, 100), code: optInt(d.last_status_code, "code", 100, 599), result, error: errorWord(d.last_error), createdAt: iso(d.created_at, "created_at") };
    }, 100),
    nextBefore: optStr(x.next_before, "next_before", 200),
  };
}

export type Fail = { ok: false; error: "mfa" | "forbidden" | "unavailable" | "needs_setup" | "credentials" | "settings" | "mapping" | "ticket_invalid" | "rate_limited" | "host" | "fast_not_allowed" | "pull_off" | "read_wait" | "other"; reason?: ErrorWord; /** which step failed, in one closed word, for small print (the Connect buttons) */ step?: string };
export function failOf(error: unknown): Fail {
  if (error instanceof ApiAuthError) throw error;
  if (error instanceof ApiRequestError) {
    if (error.code === "mfa_required") return { ok: false, error: "mfa" };
    if (error.code === "crm_push_unavailable") return { ok: false, error: "unavailable" };
    if (error.code === "needs_setup_by_us") return { ok: false, error: "needs_setup" };
    if (error.code === "credentials_invalid") return { ok: false, error: "credentials" };
    if (error.code === "settings_invalid") return { ok: false, error: "settings", ...(errorWord(error.reason) ? { reason: errorWord(error.reason) as ErrorWord } : {}) };
    if (error.code === "mapping_invalid") return { ok: false, error: "mapping" };
    if (error.code === "ticket_invalid") return { ok: false, error: "ticket_invalid" };
    if (error.code === "pull_fast_not_allowed") return { ok: false, error: "fast_not_allowed" };
    if (error.code === "pull_off") return { ok: false, error: "pull_off" };
    if (error.code === "pull_read_now_wait") return { ok: false, error: "read_wait" };
    if (error.status === 429) return { ok: false, error: "rate_limited" };
    if (error.status === 403) return { ok: false, error: "forbidden" };
  }
  return { ok: false, error: "other" };
}

const send = (path: string, token: string, method: string, body?: unknown): Promise<unknown> => apiRequest(path, token, { method, ...(body === undefined ? {} : { body: JSON.stringify(body) }) });
/** `lang`: the person's language, passed by the server caller (the guides come back in it). */
export const getPage = async (token: string, t: string, lang?: string): Promise<ConnectorsPage> => parsePage(await apiRequest(`${base(t)}${languageParam(lang)}`, token));
export type ConnectInput = { credentials: Record<string, string>; settings?: Record<string, string>; mapping?: Record<string, string>; events?: string[] };
export const connect = async (token: string, t: string, type: string, i: ConnectInput): Promise<Connection> => parseConnection(rec(await send(typePath(t, type), token, "PUT", i), "connected").connection);
export type ChangeInput = { mapping?: Record<string, string>; events?: string[]; active?: boolean };
/** The lead pull switch (Owner or Admin, the second factor): `backDays` 0 = only leads made after the switch, up to 30 days before. */
export const setPull = async (token: string, t: string, type: string, i: { on: boolean; backDays?: number; everyMin?: number }): Promise<Connection> =>
  parseConnection(
    rec(
      await send(typePath(t, type, "/pull"), token, "PATCH", {
        on: i.on === true,
        ...(i.backDays ? { back_days: Math.min(30, Math.max(0, Math.trunc(i.backDays))) } : {}),
        ...(i.everyMin !== undefined && (PULL_EVERY as readonly number[]).includes(i.everyMin) ? { every_min: i.everyMin } : {}), // an interval-only change sends NO back_days: it keeps the start and the cursor
      }),
      "pulled",
    ).connection,
  );
/** "Which leads to send" (Owner or Admin, the second factor): `sources` only goes with `which: "sources"` (1 to 8 words). */
export const setSend = async (token: string, t: string, type: string, i: { which: Send["which"]; sources?: readonly string[] }): Promise<Connection> =>
  parseConnection(rec(await send(typePath(t, type, "/send"), token, "PATCH", { which: i.which, ...(i.which === "sources" ? { sources: [...(i.sources ?? [])] } : {}) }), "sent").connection);
/** "Read now" (Owner or Admin, NO second factor: it only reads): the next worker tick reads this connection within a minute. */
export const readNow = async (token: string, t: string, type: string): Promise<Connection> => parseConnection(rec(await send(typePath(t, type, "/pull/read-now"), token, "POST"), "read now").connection);
export const change = async (token: string, t: string, type: string, i: ChangeInput): Promise<Connection> => parseConnection(rec(await send(typePath(t, type), token, "PATCH", i), "changed").connection);
export const disconnect = async (token: string, t: string, type: string): Promise<void> => {
  await send(typePath(t, type), token, "DELETE");
};
export type TestResult = { ok: boolean; reason: ErrorWord | null };
export const testConnection = async (token: string, t: string, type: string): Promise<TestResult> => {
  const x = rec(await send(typePath(t, type, "/test"), token, "POST", {}), "test");
  return { ok: bool(x.ok, "ok"), reason: errorWord(x.reason) };
};
export const listDeliveries = async (token: string, t: string, type: string, before: string | null): Promise<Deliveries> => parseDeliveries(await apiRequest(`${typePath(t, type, "/deliveries")}${before ? `?before=${encodeURIComponent(before)}` : ""}`, token));
export const retryDead = async (token: string, t: string, type: string): Promise<number> => int(rec(await send(typePath(t, type, "/retry"), token, "POST", {}), "retry").requeued, "requeued", 0, 100_000);
