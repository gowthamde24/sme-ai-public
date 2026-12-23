import { ApiAuthError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";

/**
 * What the phone assistant already knows about the business and what is missing (C1's `GET /v1/tenants/{id}/ai-assistant/knows`, Owner and Admin): read from the same facts a phone call uses, always the seven things
 * below in this order. THE ONE FILE that knows the wire shape. "Known" is the API's word only, never worked out here. An odd answer is null (nothing is drawn); an item whose `data` is odd keeps its place and only loses
 * its detail (`fact` null). `summary` is the server's English. SERVER ONLY: a client screen takes the types from here and gets the answer as a prop.
 */
export const KNOWS_KEYS = ["name_town", "address_map", "hours", "sells", "prices", "never_promise", "call_back"] as const;
export type KnowsKey = (typeof KNOWS_KEYS)[number];
export const WEEK = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"] as const;
export type Weekday = (typeof WEEK)[number];
/** null = closed on that day. */
export type Week = Record<Weekday, { open: string; close: string } | null>;
export type KnowsFact =
  | { kind: "name"; name: string; town: string | null }
  | { kind: "address"; mapSet: boolean }
  | { kind: "hours"; week: Week }
  | { kind: "count"; count: number }
  | { kind: "prices"; fromPaise: number; upToPaise: number }
  | { kind: "person"; name: string; /** who calls back, when the API says it (`choice`) */ who?: "team" | "owner" | "name"; /** with `choice`: false = the business type's default, nobody chose */ saved?: boolean };
export type KnowsItem = { key: KnowsKey; known: boolean; summary: string | null; fact: KnowsFact | null };
/** `available: false` = the API answered that it cannot tell just now. */
/** `setupDraft` (C1 #1709): true = this API has "talk once, confirm" (POST /ai-assistant/setup/draft); missing or anything else (an older API) = left out, and the setup page hides the one-go start. */
export type Knows = ({ available: false } | { available: true; items: KnowsItem[]; /** false = calls can use only the first part of the notes */ notesFit: boolean }) & { setupDraft?: true };

const isRec = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const text = (v: unknown): string | null => (typeof v === "string" && v.trim() !== "" && v.length <= 300 ? v.trim() : null);
const time = (v: unknown): v is string => typeof v === "string" && /^(([01]\d|2[0-3]):[0-5]\d|24:00)$/.test(v);
const rupees = (v: unknown): v is number => typeof v === "number" && v >= 0 && Number.isSafeInteger(Math.round(v * 100));

function countOf(v: unknown): KnowsFact | null {
  return typeof v === "number" && Number.isSafeInteger(v) && v > 0 ? { kind: "count", count: v } : null;
}

/** Either all seven days by name, or `days` (1 = Monday to 7 = Sunday) that share one opening time. */
function hoursOf(d: Record<string, unknown>): KnowsFact | null {
  if ("days" in d) {
    const { days, from, to } = d;
    if (!Array.isArray(days) || days.length === 0 || !days.every((n) => Number.isInteger(n) && n >= 1 && n <= 7) || !time(from) || !time(to)) return null;
    return { kind: "hours", week: Object.fromEntries(WEEK.map((day, i) => [day, days.includes(i + 1) ? { open: from, close: to } : null])) as Week };
  }
  const week: Partial<Week> = {};
  for (const day of WEEK) {
    const h = d[day];
    if (h === null) week[day] = null;
    else if (isRec(h) && time(h.open) && time(h.close)) week[day] = { open: h.open, close: h.close };
    else return null;
  }
  return { kind: "hours", week: week as Week };
}

function factOf(key: KnowsKey, d: unknown): KnowsFact | null {
  if (!isRec(d)) return null;
  switch (key) {
    case "name_town": {
      const name = text(d.name);
      return name ? { kind: "name", name, town: text(d.town) } : null;
    }
    case "address_map":
      return d.address_set === true && typeof d.map_set === "boolean" ? { kind: "address", mapSet: d.map_set } : null;
    case "hours":
      return hoursOf(d);
    case "prices":
      if (rupees(d.from_rupees) && rupees(d.up_to_rupees) && d.from_rupees <= d.up_to_rupees) return { kind: "prices", fromPaise: Math.round(d.from_rupees * 100), upToPaise: Math.round(d.up_to_rupees * 100) };
      return countOf(d.count);
    case "sells":
    case "never_promise":
      return countOf(d.count);
    case "call_back": {
      // C1's newer answer: `choice` team | owner | name (always known=true; `saved` false = the business type's default), `name` only meant when the choice is "name".
      // The live answer before it: `name` alone, the screen's word ("owner") or the typed name.
      const saved = typeof d.saved === "boolean" ? { saved: d.saved } : {};
      if (d.choice === "team" || d.choice === "owner") return { kind: "person", name: d.choice, who: d.choice, ...saved };
      const name = text(d.name);
      if (d.choice === "name") return name ? { kind: "person", name, who: "name", ...saved } : null;
      return name ? { kind: "person", name } : null;
    }
  }
}

export function parseKnows(json: unknown): Knows | null {
  if (!isRec(json)) return null;
  const draft = json.setup_draft === true ? { setupDraft: true as const } : {};
  if (json.available === false) return { available: false, ...draft };
  if (json.available !== true || !Array.isArray(json.items) || json.items.length !== KNOWS_KEYS.length || typeof json.notes_fit !== "boolean") return null;
  const items: KnowsItem[] = [];
  for (const [i, key] of KNOWS_KEYS.entries()) {
    const it: unknown = json.items[i];
    if (!isRec(it) || it.key !== key || typeof it.known !== "boolean" || !(it.summary === null || typeof it.summary === "string")) return null;
    // who calls back is read whether or not the API counts it as known (C1 may send the effective choice with known=false): the screen never lists it as missing
    // (and the name of "name and town" without its town: C1 #1709 sends data {name, town: null} with known=false; the list still shows it as missing, the one-go setup does not ask the name again)
    items.push({ key, known: it.known, summary: text(it.summary), fact: it.known || key === "call_back" || key === "name_town" ? factOf(key, it.data) : null });
  }
  return { available: true, items, notesFit: json.notes_fit, ...draft };
}

/** null = not there (an older API answers 404), refused, odd or failed: nothing is drawn. Only an expired sign-in is passed on, as in Today's other reads. */
export async function readKnows(token: string, tenantId: string): Promise<Knows | null> {
  if (!isCanonicalUuid(tenantId)) return null;
  try {
    return parseKnows(await apiRequest(`/v1/tenants/${tenantId}/ai-assistant/knows`, token));
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return null;
  }
}
