import { ApiContractError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";
import { bad, bool, list, oneOf, optIso, optStr, rec, word } from "./shape";

/**
 * WhatsApp provider connectors, Interakt and AiSensy (C1's docs/contracts/wa-provider-connectors.md, 2 Dec 2026; API flag WA_PROVIDERS, 404 while off, one switch per provider). A shop that already runs WhatsApp on one of them connects that account:
 * we send only APPROVED TEMPLATES through it and the provider bills the shop. SERVER ONLY, the signed-in person's own token. THE KEY IS WRITE-ONLY: it goes out in `connectProvider` and is never read back, stored, logged or put in an
 * error here; the API answers with its last four characters only.
 */
export const PROVIDERS = ["interakt", "aisensy", "wati", "gupshup", "other"] as const;
export type Provider = (typeof PROVIDERS)[number];
/** The two that can be connected; the others are listed as "Coming soon". */
export const CONNECTABLE = ["interakt", "aisensy"] as const satisfies readonly Provider[];
export const STATUSES = ["not_connected", "connected", "needs_attention"] as const;
export type ProviderStatus = (typeof STATUSES)[number];
export const CHECKLIST_IDS = ["provider_autoreply_off", "webhook_set"] as const;
export type ProviderRow = {
  provider: Provider;
  available: boolean;
  status: ProviderStatus;
  /** The last four characters of the stored key, nothing more. */
  keyLast4: string | null;
  connectedAt: string | null;
  capabilities: { sendTemplate: boolean; receiveMessages: boolean; deliveryStatus: boolean };
  /** The server's own sentence about the provider's plan (English). */
  planNote: string | null;
  checklist: { id: (typeof CHECKLIST_IDS)[number]; done: boolean }[];
  /** Interakt only: the address to paste into Interakt's webhook settings (when the API sends it). */
  webhookUrl: string | null;
};
export type ConnectBody = { apiKey: string; webhookSecret?: string; campaigns?: { template: string; campaignName: string }[] };

const base = (tenantId: string): string => {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("tenant id");
  return `/v1/tenants/${tenantId}/wa-providers`;
};
const pathOf = (tenantId: string, provider: string, tail = ""): string => `${base(tenantId)}/${oneOf(provider, CONNECTABLE, "provider")}${tail}`;
const webhook = (v: unknown): string | null => (typeof v === "string" && v.length <= 300 && /^https:\/\/[^\s"'<>]+\/v1\/webhooks\/interakt\/[A-Za-z0-9_-]{8,200}$/.test(v) ? v : null);

export function parseProviderRow(raw: unknown): ProviderRow {
  const x = rec(raw, "provider");
  const caps = rec(x.capabilities ?? {}, "capabilities");
  return {
    provider: oneOf(x.provider, PROVIDERS, "provider"),
    available: bool(x.available, "available"),
    status: oneOf(x.status, STATUSES, "status"),
    keyLast4: typeof x.key_last4 === "string" && /^[A-Za-z0-9]{1,8}$/.test(x.key_last4) ? x.key_last4 : null,
    connectedAt: optIso(x.connected_at, "connected_at"),
    capabilities: { sendTemplate: caps.send_template === true, receiveMessages: caps.receive_messages === true, deliveryStatus: caps.delivery_status === true },
    planNote: optStr(x.plan_note, "plan_note", 300),
    checklist: list(x.checklist ?? [], "checklist", 10).flatMap((c) => {
      const r = rec(c, "checklist item");
      return (CHECKLIST_IDS as readonly unknown[]).includes(r.id) ? [{ id: r.id as (typeof CHECKLIST_IDS)[number], done: r.done === true }] : [];
    }),
    webhookUrl: webhook(x.webhook_url),
  };
}
export function parseProviders(raw: unknown): ProviderRow[] {
  const x = rec(raw, "wa providers");
  return list(x.providers, "providers", 10).map(parseProviderRow);
}
/** What a connect sends: Interakt takes the key (and the webhook secret to receive); AiSensy the key and, for each template used, the name of its Live API campaign. A key with spaces or an absurd length is refused here. */
export function connectBody(provider: string, b: ConnectBody): Record<string, unknown> {
  oneOf(provider, CONNECTABLE, "provider");
  const key = b.apiKey.trim();
  if (key.length < 8 || key.length > 400 || /\s/.test(key)) bad("api key");
  const body: Record<string, unknown> = { api_key: key };
  if (provider === "interakt" && b.webhookSecret !== undefined && b.webhookSecret.trim() !== "") {
    const s = b.webhookSecret.trim();
    if (s.length < 8 || s.length > 400 || /\s/.test(s)) bad("webhook secret");
    body.webhook_secret = s;
  }
  if (provider === "aisensy") {
    const rows = (b.campaigns ?? []).filter((c) => c.template.trim() !== "" || c.campaignName.trim() !== "");
    if (rows.length === 0 || rows.length > 20 || rows.some((c) => word(c.template.trim(), "template", 80) === "" || c.campaignName.trim().length < 2 || c.campaignName.length > 120)) bad("campaigns");
    body.campaigns = rows.map((c) => ({ template: c.template.trim(), campaign_name: c.campaignName.trim() }));
  }
  return body;
}
export const getWaProviders = async (token: string, tenantId: string): Promise<ProviderRow[]> => parseProviders(await apiRequest(base(tenantId), token));
export async function connectProvider(token: string, tenantId: string, provider: string, b: ConnectBody): Promise<void> {
  await apiRequest(pathOf(tenantId, provider), token, { method: "PUT", body: JSON.stringify(connectBody(provider, b)) });
}
export async function testProvider(token: string, tenantId: string, provider: string, template: string, language: string): Promise<void> {
  if (!/^[A-Za-z0-9_]{1,80}$/.test(template) || !/^[a-z]{2}(_[A-Z]{2})?$/.test(language)) bad("test template");
  await apiRequest(pathOf(tenantId, provider, "/test"), token, { method: "POST", body: JSON.stringify({ template, language }) });
}
export async function disconnectProvider(token: string, tenantId: string, provider: string): Promise<void> {
  await apiRequest(pathOf(tenantId, provider), token, { method: "DELETE" });
}
/** The owner confirms one thing on the checklist (C1: `PUT /{provider}/checklist {id, done}`): that the provider's own auto-replies are off, or that the webhook is set. Owner, second factor. */
export async function setChecklist(token: string, tenantId: string, provider: string, id: string, done: boolean): Promise<void> {
  if (!(CHECKLIST_IDS as readonly string[]).includes(id)) bad("checklist id");
  await apiRequest(pathOf(tenantId, provider, "/checklist"), token, { method: "PUT", body: JSON.stringify({ id, done }) });
}
