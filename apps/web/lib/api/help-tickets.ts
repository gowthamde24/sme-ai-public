import { ApiContractError, apiRequest } from "./client";

/**
 * "Get help": a shop writes to Stack19 from inside the app (docs/contracts/help-tickets.md, C1's #1398; off unless the API has HELP_TICKETS=on, every route then answers 404). Owner or Admin. Nothing is e-mailed or
 * messaged: the shop reads our answers here. Never shown: internal notes, and which of us wrote.
 */
export const HELP_TOPICS = ["calls", "messages", "billing", "setup", "other"] as const;
export type HelpTopic = (typeof HELP_TOPICS)[number];
export type HelpState = "open" | "answered" | "closed";
export type HelpItem = { id: string; topic: HelpTopic; state: HelpState; createdAt: string; lastMessageAt: string };
export type HelpMessage = { id: string; from: "shop" | "stack19"; body: string; at: string };
export type HelpTicket = HelpItem & { messages: HelpMessage[] };

const rec = (v: unknown, what: string): Record<string, unknown> => {
  if (typeof v !== "object" || v === null || Array.isArray(v)) throw new ApiContractError(`Unexpected ${what} in a help response.`);
  return v as Record<string, unknown>;
};
const str = (v: unknown, what: string, max = 4000): string => {
  if (typeof v !== "string" || v.length === 0 || v.length > max) throw new ApiContractError(`Unexpected ${what} in a help response.`);
  return v;
};
const one = <T extends string>(v: unknown, all: readonly T[], what: string): T => {
  if (typeof v !== "string" || !(all as readonly string[]).includes(v)) throw new ApiContractError(`Unexpected ${what} in a help response.`);
  return v as T;
};

function item(v: unknown): HelpItem {
  const o = rec(v, "request");
  return { id: str(o.id, "id", 64), topic: one(o.topic, HELP_TOPICS, "topic"), state: one(o.state, ["open", "answered", "closed"] as const, "state"), createdAt: str(o.created_at, "created_at", 40), lastMessageAt: str(o.last_message_at, "last_message_at", 40) };
}
export function parseHelpList(json: unknown): HelpItem[] {
  const o = rec(json, "list");
  if (!Array.isArray(o.items)) throw new ApiContractError("Unexpected items in a help response.");
  return o.items.slice(0, 50).map(item);
}
export function parseHelpTicket(json: unknown): HelpTicket {
  const o = rec(rec(json, "answer").ticket ?? json, "ticket");
  const msgs = Array.isArray(o.messages) ? o.messages : [];
  return { ...item(o), messages: msgs.map((m) => { const r = rec(m, "message"); return { id: str(r.id, "message id", 64), from: one(r.from, ["shop", "stack19"] as const, "from"), body: str(r.body, "body", 4000), at: str(r.at, "at", 40) }; }) };
}

const base = (t: string) => `/v1/tenants/${encodeURIComponent(t)}/support/help`;
export const listHelp = async (token: string, t: string): Promise<HelpItem[]> => parseHelpList(await apiRequest(base(t), token));
export const getHelp = async (token: string, t: string, id: string): Promise<HelpTicket> => parseHelpTicket(await apiRequest(`${base(t)}/${encodeURIComponent(id)}`, token));
export const createHelp = async (token: string, t: string, topic: HelpTopic, message: string): Promise<HelpTicket> => parseHelpTicket(await apiRequest(base(t), token, { method: "POST", body: JSON.stringify({ topic, message }) }));
export const writeHelp = async (token: string, t: string, id: string, message: string): Promise<HelpTicket> => parseHelpTicket(await apiRequest(`${base(t)}/${encodeURIComponent(id)}/messages`, token, { method: "POST", body: JSON.stringify({ message }) }));
