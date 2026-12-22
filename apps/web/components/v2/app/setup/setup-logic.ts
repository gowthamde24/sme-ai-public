
import type { SetupFacts } from "./types";

/**
 * Every step the setup can have, in order (guided setup v1, owner 22 Dec 2026: one plain question at a time). Which of them a workspace gets follows its facts (`stepsOf`): a question whose API could not be read, or that the
 * person may not answer, is left out instead of shown broken. A step for inviting the family is not here: the API has no invitation route yet (see the job BJ report). There is no "who calls you back" question: no
 * "Who gets back to customers" is the Voice & tone setting "who should the assistant say it will check with" (`follow_up_with`).
 */
export const STEP_IDS = ["shop", "name", "address", "hours", "saree", "sell", "prices", "promises", "callback", "ask", "agent", "ready"] as const;
export type StepId = (typeof STEP_IDS)[number];
/** The four-step wizard of job BJ: what a workspace gets when none of the guided facts were read (and what the older tests are written against). */
export const STEPS = ["shop", "hours", "saree", "agent", "ready"] as const satisfies readonly StepId[];
/** The steps that carry a number in the four-step wizard ("Step 2 of 4"): every one but the last. */
export const NUMBERED = 4;
/** The guided questions that save something of their own (their "done" is remembered on this device until the page reads the API again). */
export const GUIDED = ["name", "address", "sell", "prices", "promises", "callback"] as const;
export type GuidedId = (typeof GUIDED)[number];

/**
 * The steps of THIS workspace, in order. Without the guided facts (`profile`, `sell`, `assistant`, `canAsk` left out) it is exactly the four-step wizard of job BJ. With them:
 *  - name and town: when the business profile was read; the street address only for the Owner (the API takes it from the Owner only);
 *  - what you sell: the saree step for a business whose list is the catalogue (the textile shop's flow, unchanged); for the other styles the names, then their prices; a products business without the catalogue gets
 *    neither (its list cannot be saved anywhere yet: "What you sell" says "not ready" for it too);
 *  - what it must never say (the Voice & tone never-say phrases) and who gets back to customers (Voice & tone's "check with"): when they were read (both are the Owner's to change); "try it": when the assistant's notes test is on.
 */
export function stepsOf(facts: SetupFacts): StepId[] {
  const out: StepId[] = ["shop"];
  if (facts.profile) out.push("name");
  if (facts.profile && facts.role === "owner") out.push("address");
  out.push("hours");
  if (facts.sell === undefined || (facts.sell !== null && facts.sell.style === "products" && facts.sell.catalogue)) out.push("saree");
  else if (facts.sell !== null && facts.sell.style !== "products") out.push("sell", "prices");
  if (facts.talk) out.push("promises");
  if (facts.callback) out.push("callback");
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

/** At most this many names in "What do you sell?" (the device memory keeps no more). */
export const MAX_NAMES = 20;
