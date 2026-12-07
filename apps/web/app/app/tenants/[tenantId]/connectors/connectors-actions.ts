"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { ApiAuthError, ApiContractError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { crmOf, isTicket, OAUTH_VARIANTS, startCrmConnect } from "@/lib/api/crm-oauth";
import { change, connect, disconnect, failOf, readNow, setPull, setSend, SEND_WHICH, listDeliveries, retryDead, testConnection, type Connection, type Deliveries, type Fail, type TestResult } from "@/lib/api/crm-push";
import { isCanonicalUuid } from "@/lib/api/crm";
import { crmPushScreens } from "@/lib/screens/flag";
import { requireUser } from "@/lib/auth/session";
import { SEND_SOURCES } from "@/lib/connectors/send-sources";

/**
 * The moves of the Connectors page (Owner and Admin; the API asks for the second factor for every change and decides again; docs/contracts/crm-push.md). A key is typed into the form, goes to the API in this one call and is never kept here, logged or
 * returned. What is checked here before asking: the tool is a known kind of word, every key and setting is plain text of a sane length, the events are the five known ones. The server checks them all again.
 */
async function gate(tenantId: string): Promise<{ token: string } | Fail> {
  if (!isCanonicalUuid(tenantId) || crmPushScreens() !== "on") return { ok: false, error: "other" };
  const user = await requireUser();
  try {
    const role = (await fetchTenant(user.accessToken, tenantId)).role;
    if (role !== "owner" && role !== "admin") return { ok: false, error: "forbidden" };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    return { ok: false, error: "other" };
  }
  return { token: user.accessToken };
}
const isFail = (v: { token: string } | Fail): v is Fail => "ok" in v;
const TYPE = /^[a-z0-9_]{2,30}$/;
const EVENT = /^[a-z_]+\.[a-z_]+$/;
const KEY = /^[a-z_]{1,30}$/;
const again = (t: string) => revalidatePath(`/app/tenants/${t}/connectors`);

function texts(input: unknown, max: number): Record<string, string> | null {
  if (typeof input !== "object" || input === null || Array.isArray(input)) return null;
  const out: Record<string, string> = {};
  for (const [k, v] of Object.entries(input)) {
    if (!KEY.test(k) || typeof v !== "string" || v.length > max) return null;
    out[k] = v;
  }
  return Object.keys(out).length <= 20 ? out : null;
}
function names(input: unknown): Record<string, string> | null {
  const t = texts(input, 60);
  return t;
}
function events(input: unknown): string[] | null {
  if (!Array.isArray(input)) return null;
  const list = [...new Set(input.filter((e): e is string => typeof e === "string" && EVENT.test(e) && e.length <= 40))];
  return list.length >= 1 && list.length <= 5 ? list : null;
}

export async function connectAction(tenantId: string, type: string, input: unknown): Promise<{ ok: true; connection: Connection } | Fail> {
  const g = await gate(tenantId);
  if (isFail(g)) return g;
  if (!TYPE.test(type) || typeof input !== "object" || input === null) return { ok: false, error: "other" };
  const i = input as Record<string, unknown>;
  const credentials = texts(i.credentials, 600);
  const settings = texts(i.settings ?? {}, 200);
  if (!credentials || !settings) return { ok: false, error: "credentials" };
  const mapping = i.mapping === undefined ? undefined : names(i.mapping);
  if (mapping === null) return { ok: false, error: "mapping" };
  // "when to send", when given (a re-save keeps what was chosen): short plain event words only; the API decides which exist
  const events = Array.isArray(i.events) ? i.events.filter((e): e is string => typeof e === "string" && /^[a-z]+\.[a-z_]+$/.test(e)).slice(0, 10) : [];
  try {
    const connection = await connect(g.token, tenantId, type, { credentials, settings, ...(mapping ? { mapping } : {}), ...(events.length > 0 ? { events } : {}) });
    again(tenantId);
    return { ok: true, connection };
  } catch (error) {
    return failOf(error);
  }
}

export async function changeAction(tenantId: string, type: string, input: unknown): Promise<{ ok: true; connection: Connection } | Fail> {
  const g = await gate(tenantId);
  if (isFail(g)) return g;
  if (!TYPE.test(type) || typeof input !== "object" || input === null) return { ok: false, error: "other" };
  const i = input as Record<string, unknown>;
  const patch: { mapping?: Record<string, string>; events?: string[]; active?: boolean } = {};
  if ("mapping" in i) {
    const m = names(i.mapping);
    if (!m) return { ok: false, error: "mapping" };
    patch.mapping = m;
  }
  if ("events" in i) {
    const e = events(i.events);
    if (!e) return { ok: false, error: "other" };
    patch.events = e;
  }
  if (typeof i.active === "boolean") patch.active = i.active;
  try {
    const connection = await change(g.token, tenantId, type, patch);
    again(tenantId);
    return { ok: true, connection };
  } catch (error) {
    return failOf(error);
  }
}

export async function disconnectAction(tenantId: string, type: string): Promise<{ ok: true } | Fail> {
  const g = await gate(tenantId);
  if (isFail(g)) return g;
  if (!TYPE.test(type)) return { ok: false, error: "other" };
  try {
    await disconnect(g.token, tenantId, type);
    again(tenantId);
    return { ok: true };
  } catch (error) {
    return failOf(error);
  }
}

export async function testAction(tenantId: string, type: string): Promise<{ ok: true; result: TestResult } | Fail> {
  const g = await gate(tenantId);
  if (isFail(g)) return g;
  if (!TYPE.test(type)) return { ok: false, error: "other" };
  try {
    return { ok: true, result: await testConnection(g.token, tenantId, type) };
  } catch (error) {
    return failOf(error);
  }
}

export async function logAction(tenantId: string, type: string, before: unknown): Promise<{ ok: true; log: Deliveries } | Fail> {
  const g = await gate(tenantId);
  if (isFail(g)) return g;
  if (!TYPE.test(type)) return { ok: false, error: "other" };
  try {
    return { ok: true, log: await listDeliveries(g.token, tenantId, type, typeof before === "string" && before.length <= 200 ? before : null) };
  } catch (error) {
    return failOf(error);
  }
}

export async function retryAction(tenantId: string, type: string): Promise<{ ok: true; requeued: number } | Fail> {
  const g = await gate(tenantId);
  if (isFail(g)) return g;
  if (!TYPE.test(type)) return { ok: false, error: "other" };
  try {
    const requeued = await retryDead(g.token, tenantId, type);
    again(tenantId);
    return { ok: true, requeued };
  } catch (error) {
    return failOf(error);
  }
}

/**
 * "Connect with Zoho" / "Connect with Salesforce": the address of the provider's own sign-in page, which the card sends the browser to (lib/api/crm-oauth.ts). `variant` is the one choice a tool may carry (HubSpot "eu", Salesforce "sandbox"). The API asks for the
 * second factor itself (`mfa`), and answers `needs_setup` while Stack19 is not registered with the provider (the card then has no button).
 */
export async function startOauthAction(tenantId: string, type: string, variant?: string, host?: string): Promise<{ ok: true; url: string } | Fail> {
  const g = await gate(tenantId);
  if (isFail(g)) return g;
  const crm = crmOf(type);
  if (!crm || (variant !== undefined && !OAUTH_VARIANTS[crm].includes(variant))) return { ok: false, error: "other" };
  // the org's own address (Salesforce "my address is different") goes with the choice "my_domain" and never with anything else
  const withHost = variant === "my_domain";
  if (withHost ? typeof host !== "string" || host.trim() === "" || host.length > 300 : host !== undefined) return withHost ? { ok: false, error: "host" } : { ok: false, error: "other" };
  try {
    const started = withHost ? await startCrmConnect(g.token, tenantId, crm, variant, host) : await startCrmConnect(g.token, tenantId, crm, variant);
    return { ok: true, url: started.url };
  } catch (error) {
    if (error instanceof ApiRequestError && error.status === 422 && error.extra?.fields?.includes("host")) return { ok: false, error: "host" }; // the address is not a *.my.salesforce.com one
    return { ...failOf(error), step: stepOf(error) };
  }
}
/** Which step of the start went wrong, in one closed word (never a value, never the address): the person's screenshot then tells us the cause. */
function stepOf(error: unknown): string {
  if (error instanceof ApiContractError) return `answer_${error.message.replace(/[^a-z_]/g, "").slice(0, 40) || "shape"}`;
  if (error instanceof ApiRequestError) return `api_${error.status}_${error.code.replace(/[^a-z_0-9]/g, "").slice(0, 30)}`;
  return "network";
}
/** The page came back from the provider with `?crm=<type>&result=ready&ticket=<id>`: the one-time ticket saves the connection like a pasted key (a used, foreign or old ticket is `ticket_invalid`: press Connect again). */
export async function finishOauthAction(tenantId: string, type: string, ticket: unknown): Promise<{ ok: true; connection: Connection } | Fail> {
  const g = await gate(tenantId);
  if (isFail(g)) return g;
  const crm = crmOf(type);
  if (!crm || !isTicket(ticket)) return { ok: false, error: "other" };
  try {
    const connection = await connect(g.token, tenantId, crm, { credentials: { ticket } }); // NO settings: a Pipedrive sign-in names the company address itself
    again(tenantId);
    return { ok: true, connection };
  } catch (error) {
    return failOf(error);
  }
}

/**
 * "Also bring new leads from <tool>" (C1's crm-push.md, lead pull): the switch on a connected card that has `can_pull` (Owner or Admin, and the API asks for the second factor: `mfa`). `backDays` 0 = only leads made after the switch; the
 * shop's own tick asks for up to 30 days before. A 404 is the API's switch being off, or the tool not readable: `unavailable` (the card does not draw the switch). The people it brings arrive WITHOUT permission to contact; the shop decides in Leads.
 */
export async function pullAction(tenantId: string, type: string, on: unknown, backDays?: unknown, everyMin?: unknown): Promise<{ ok: true; connection: Connection } | Fail> {
  const g = await gate(tenantId);
  if (isFail(g)) return g;
  if (!TYPE.test(type) || typeof on !== "boolean" || (backDays !== undefined && (typeof backDays !== "number" || !Number.isInteger(backDays) || backDays < 0 || backDays > 30)) || (everyMin !== undefined && (typeof everyMin !== "number" || ![1, 5, 15, 60].includes(everyMin)))) return { ok: false, error: "other" };
  try {
    const connection = await setPull(g.token, tenantId, type, { on, backDays: on && typeof backDays === "number" ? backDays : 0, ...(on && typeof everyMin === "number" ? { everyMin } : {}) });
    again(tenantId);
    return { ok: true, connection };
  } catch (error) {
    if (error instanceof ApiRequestError && error.status === 404) return { ok: false, error: "unavailable" };
    return failOf(error);
  }
}
/** "Read now" under the lead pull (Owner or Admin; the API needs no second factor for it): the next minute's tick reads the connection. 404 = nothing to say (the screen draws nothing). */
export async function readNowAction(tenantId: string, type: string): Promise<{ ok: true; connection: Connection } | Fail> {
  const g = await gate(tenantId);
  if (isFail(g)) return g;
  if (!TYPE.test(type)) return { ok: false, error: "other" };
  try {
    const connection = await readNow(g.token, tenantId, type);
    again(tenantId);
    return { ok: true, connection };
  } catch (error) {
    if (error instanceof ApiRequestError && error.status === 404) return { ok: false, error: "unavailable" };
    return failOf(error);
  }
}

/** "Which leads to send" to one tool (Owner or Admin; the API asks for the second factor and decides again): the closed words are checked here before asking; `sources` only with `which: "sources"`, 1 to 8 of them. */
export async function sendAction(tenantId: string, type: string, which: unknown, sources?: unknown): Promise<{ ok: true; connection: Connection } | Fail> {
  const g = await gate(tenantId);
  if (isFail(g)) return g;
  const list = Array.isArray(sources) ? [...new Set(sources.filter((s): s is string => typeof s === "string" && (SEND_SOURCES as readonly string[]).includes(s)))] : [];
  if (!TYPE.test(type) || typeof which !== "string" || !(SEND_WHICH as readonly string[]).includes(which) || (which === "sources" && (list.length < 1 || list.length > 8))) return { ok: false, error: "other" };
  try {
    const connection = await setSend(g.token, tenantId, type, { which: which as (typeof SEND_WHICH)[number], sources: list });
    again(tenantId);
    return { ok: true, connection };
  } catch (error) {
    if (error instanceof ApiRequestError && error.status === 404) return { ok: false, error: "unavailable" };
    return failOf(error);
  }
}
