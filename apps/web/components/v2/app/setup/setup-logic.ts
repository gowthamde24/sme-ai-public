import type { SellForm, SellStyle } from "@/lib/sell/types";

import type { SetupFacts } from "./types";

/**
 * Every step the setup can have, in order (guided setup v1, owner 22 Dec 2026: one plain question at a time). Which of them a workspace gets follows its facts (`stepsOf`): a question whose API could not be read, or that the
 * person may not answer, is left out instead of shown broken. A step for inviting the family is not here: the API has no invitation route yet (see the job BJ report). There is no "who calls you back" question: no
 * existing setting holds that person (guided setup v1 report).
 */
export const STEP_IDS = ["shop", "name", "address", "hours", "saree", "sell", "prices", "promises", "ask", "agent", "ready"] as const;
export type StepId = (typeof STEP_IDS)[number];
/** The four-step wizard of job BJ: what a workspace gets when none of the guided facts were read (and what the older tests are written against). */
export const STEPS = ["shop", "hours", "saree", "agent", "ready"] as const satisfies readonly StepId[];
/** The steps that carry a number in the four-step wizard ("Step 2 of 4"): every one but the last. */
export const NUMBERED = 4;
/** The guided questions that save something of their own (their "done" is remembered on this device until the page reads the API again). */
export const GUIDED = ["name", "address", "sell", "prices", "promises"] as const;
export type GuidedId = (typeof GUIDED)[number];

/**
 * The steps of THIS workspace, in order. Without the guided facts (`profile`, `sell`, `assistant`, `canAsk` left out) it is exactly the four-step wizard of job BJ. With them:
 *  - name and town: when the business profile was read; the street address only for the Owner (the API takes it from the Owner only);
 *  - what you sell: the saree step for a business whose list is the catalogue (the textile shop's flow, unchanged); for the other styles the names, then their prices; a products business without the catalogue gets
 *    neither (its list cannot be saved anywhere yet: "What you sell" says "not ready" for it too);
 *  - what it must not promise: when the assistant's never-say list was read; "try it": when the assistant's notes test is on.
 */
export function stepsOf(facts: SetupFacts): StepId[] {
  const out: StepId[] = ["shop"];
  if (facts.profile) out.push("name");
  if (facts.profile && facts.role === "owner") out.push("address");
  out.push("hours");
  if (facts.sell === undefined || (facts.sell !== null && facts.sell.style === "products" && facts.sell.catalogue)) out.push("saree");
  else if (facts.sell !== null && facts.sell.style !== "products") out.push("sell", "prices");
  if (facts.assistant) out.push("promises");
  if (facts.canAsk === true) out.push("ask");
  out.push("agent", "ready");
  return out;
}

/** The step to open: the one this device remembers by its id (`at`), else its number (an older memory), kept inside the list. */
export function stepIndex(steps: readonly StepId[], local: Pick<Local, "at" | "step">): number {
  const byId = local.at ? steps.indexOf(local.at as StepId) : -1;
  return byId >= 0 ? byId : Math.min(Math.max(local.step, 0), steps.length - 1);
}

/** One thing the person typed in "What do you sell?", with the id it is saved under (made once, on this device, so a second press of Save is a retry and never a second entry). */
export type SoldName = { name: string; id: string; saved: boolean };

/** What this browser remembers about the setup of one workspace (a convenience of this device: the API keeps no setup state). */
export type Local = {
  /** `new`: not started or in progress; `skipped`: "Set up later"; `done`: the last screen was reached; `dismissed`: the checklist was hidden. */
  state: "new" | "skipped" | "done" | "dismissed";
  step: number;
  /** The id of the step the person is on (the list of steps depends on the workspace, so the id is what resumes). */
  at: StepId | null;
  /** The Agent OWL step has been seen. */
  agentSeen: boolean;
  /** Done in this session, before the page has read the API again. */
  hoursDone: boolean;
  sareeDone: boolean;
  /** The guided questions saved on this device. */
  saved: GuidedId[];
  /** The names typed in "What do you sell?", waiting for their prices (at most 20). */
  names: SoldName[];
};
export const NEW_LOCAL: Local = { state: "new", step: 0, at: null, agentSeen: false, hoursDone: false, sareeDone: false, saved: [], names: [] };

export type ItemId = "hours" | "saree" | "agent";
export type Item = { id: ItemId; done: boolean; step: number };

/** The things still to do, from the API's facts and what this device saw. An unknown fact is not "done". The saree item is there only where the saree step is. */
export function itemsOf(facts: SetupFacts, local: Local): Item[] {
  const steps = stepsOf(facts);
  const items: Item[] = [{ id: "hours", done: facts.hours?.saved === true || local.hoursDone, step: steps.indexOf("hours") }];
  if (steps.includes("saree")) items.push({ id: "saree", done: (facts.sarees ?? 0) > 0 || local.sareeDone, step: steps.indexOf("saree") });
  items.push({ id: "agent", done: local.agentSeen, step: steps.indexOf("agent") });
  return items;
}

/** A brand-new workspace: the hours were never saved and the catalogue is empty, both read successfully. Anything unknown is "not new" (never block Today on a failed read). */
export const isFresh = (facts: SetupFacts): boolean => facts.hours !== null && !facts.hours.saved && facts.sarees === 0;

export type View = "wizard" | "checklist" | "plain";

/** What the Owner sees on Today: the wizard instead of an empty Today (a new workspace, not skipped), the checklist card above Today (something is left), or Today as it is. */
export function viewOf(facts: SetupFacts, local: Local): View {
  // in progress: the person has left the first step and not skipped or finished. The wizard stays until they do, even though what they save makes the facts say "not new" (and the Agent OWL step marks itself seen).
  if (local.state === "new" && (local.step > 0 || (local.at !== null && local.at !== "shop"))) return "wizard";
  const items = itemsOf(facts, local);
  if (items.every((i) => i.done)) return "plain";
  if (local.state === "dismissed") return "plain";
  if (local.state === "done" || local.state === "skipped") return "checklist";
  return isFresh(facts) ? "wizard" : "checklist";
}

/** The first step with something left (for "Continue setup"); the Agent OWL step if only that is left; 0 if all is done. */
export const firstOpenStep = (items: readonly Item[]): number => items.find((i) => !i.done)?.step ?? 0;

/** The saree-shop opening hours the hours step starts from when the business has not saved its own: Monday to Saturday, 10:00 to 20:30, visits of 30 minutes, two at once. */
export const SHOP_DEFAULTS = { open: "10:00", close: "20:30", days: ["mon", "tue", "wed", "thu", "fri", "sat"] as const, slot: 30, parallel: 2 };

/* ---- the guided questions (pure) ---- */

export const MAX_NAMES = 20;
/** "Type the names, one per line": the lines, trimmed and with inner spaces made single, empty and repeated ones dropped (case does not make a new one), each at most 120 letters, at most 20. */
export function namesOf(text: string): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const raw of text.split(/\r?\n/)) {
    const name = raw.trim().replace(/\s+/g, " ").slice(0, 120);
    if (name === "" || seen.has(name.toLocaleLowerCase())) continue;
    seen.add(name.toLocaleLowerCase());
    out.push(name);
    if (out.length === MAX_NAMES) break;
  }
  return out;
}
/** The names as SoldName rows: a name already there keeps its id (and whether it was saved), a new one gets a new id. */
export function withIds(names: readonly string[], before: readonly SoldName[], mint: () => string): SoldName[] {
  return names.map((name) => before.find((b) => b.name === name) ?? { name, id: mint(), saved: false });
}

/**
 * The fields the price question asks for each name, by style (no new API: only what the style's own entry holds). A service has ONE price and a "from" mark, so its lowest price is the price and a highest price above
 * it marks it "from" (the highest itself is not kept: the step says so). A course, a property and a price-list line cannot be saved with a price alone, so the one or two other things their entry needs are asked
 * beside it (the batch; where and how big; the smallest order), in the unit named in the label (sq ft, pieces).
 */
export type PriceField = "low" | "high" | "batch" | "location" | "size" | "moq";
export const PRICE_FIELDS: Readonly<Record<Exclude<SellStyle, "products">, readonly PriceField[]>> = {
  services: ["low", "high"],
  courses: ["low", "batch"],
  properties: ["low", "location", "size"],
  pricelist: ["low", "moq"],
};
export type PriceRow = Partial<Record<PriceField, string>>;

/** A typed amount in rupees ("8,500", "₹ 1200.50") as a number, or null. */
export function rupeesTyped(text: string | undefined): number | null {
  const t = (text ?? "").replace(/[,\s₹]/g, "");
  return /^\d{1,10}(\.\d{1,2})?$/.test(t) ? Number(t) : null;
}

/** The form "What you sell" itself sends for one name and its row (the server action checks it with the same rules as the sheet and answers in words). */
export function sellFormOf(style: Exclude<SellStyle, "products">, name: string, row: PriceRow): SellForm[Exclude<SellStyle, "products">] {
  const low = (row.low ?? "").trim();
  switch (style) {
    case "services": {
      const lo = rupeesTyped(row.low);
      const hi = rupeesTyped(row.high);
      // no time typed here: "no fixed time", which the owner can change on What you sell
      return { name, minutes: "", price: low, priceFrom: lo !== null && hi !== null && hi > lo, booking: "any_day", place: "" } satisfies SellForm["services"];
    }
    case "courses":
      return { name, batch: (row.batch ?? "").trim(), startsOn: "", fee: low, seats: "", description: "" } satisfies SellForm["courses"];
    case "properties":
      return { name, location: (row.location ?? "").trim(), size: (row.size ?? "").trim(), sizeUnit: "sq_ft", price: low, status: "available", note: "" } satisfies SellForm["properties"];
    case "pricelist": {
      const moq = (row.moq ?? "").trim();
      return { name, moq, unit: "piece", rates: [{ fromQty: moq, rate: low }], goodUntil: "" } satisfies SellForm["pricelist"];
    }
  }
}
/** A row is filled when every field but the highest price has something in it (the highest is optional). */
export const rowFilled = (style: Exclude<SellStyle, "products">, row: PriceRow): boolean => PRICE_FIELDS[style].every((f) => f === "high" || (row[f] ?? "").trim() !== "");
/** A highest price below the lowest is a typing slip: said before anything is sent. */
export const rangeBackwards = (row: PriceRow): boolean => {
  const lo = rupeesTyped(row.low);
  const hi = rupeesTyped(row.high);
  return lo !== null && hi !== null && hi < lo;
};

/**
 * "What must your assistant never promise?": each tick is one line of the assistant's never-say list (the default employee's `never_say`, the one list of its rules the API lets this screen change: its ask-first
 * list and money limits answer `settings_elsewhere` there, and Settings > AI assistant asks for the second factor). The lines are fixed English sentences, so un-ticking finds and removes the same line again in
 * any language of the screen; every tick starts ON (the safe default). What else the list holds is kept as it is.
 */
export const PROMISES = ["discount", "date", "free", "refund"] as const;
export type PromiseId = (typeof PROMISES)[number];
export const PROMISE_LINE: Readonly<Record<PromiseId, string>> = {
  discount: "Promise a discount or a lower price",
  date: "Promise a delivery or ready date",
  free: "Promise free delivery or a free gift",
  refund: "Promise a refund or an exchange",
};
/** The contract's limits on the list (lib/employees/types.ts: 30 lines of at most 60 letters). */
export const NEVER_SAY_MAX = 30;
export const NEVER_SAY_LEN = 60;
/** The ticks as they stand for a list: ON when the list has the line, or when the assistant has no line of ours yet (the safe default for a list never touched here). */
export function ticksOf(neverSay: readonly string[]): Record<PromiseId, boolean> {
  const ours = PROMISES.filter((p) => neverSay.includes(PROMISE_LINE[p]));
  return Object.fromEntries(PROMISES.map((p) => [p, ours.length === 0 || ours.includes(p)])) as Record<PromiseId, boolean>;
}
/** The list the API gets: what was there (minus our lines un-ticked), then the ticked lines, then the person's own lines; no repeats, at most 30 lines of at most 60 letters. */
export function neverSayAfter(before: readonly string[], ticks: Record<PromiseId, boolean>, own: string): string[] {
  const ourLines = new Set<string>(Object.values(PROMISE_LINE));
  const kept = before.filter((l) => !ourLines.has(l));
  const extra = own.split(/\r?\n/).map((l) => l.trim().replace(/\s+/g, " ").slice(0, NEVER_SAY_LEN)).filter((l) => l !== "");
  const all = [...kept, ...PROMISES.filter((p) => ticks[p]).map((p) => PROMISE_LINE[p]), ...extra];
  const seen = new Set<string>();
  return all.filter((l) => (seen.has(l.toLocaleLowerCase()) ? false : (seen.add(l.toLocaleLowerCase()), true))).slice(0, NEVER_SAY_MAX);
}
/** The person's own lines already in the list (not ours): shown in the box so they can be read and changed. */
export const ownLinesOf = (neverSay: readonly string[]): string[] => neverSay.filter((l) => !(Object.values(PROMISE_LINE) as string[]).includes(l));
