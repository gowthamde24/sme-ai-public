import type { SetupFacts } from "./types";

/*
 * The steps of the guided setup (guided setup v1, owner 22 Dec 2026): no runtime import at all, so the /setup page's first script stays small (the wizard and the questions' checks are chunks of their own:
 * guided-logic.ts, GuidedSteps.tsx, SetupWizard.tsx). Kept out of setup-logic.ts on purpose: Today's first-run gate loads that file with every Today page.
 */

/**
 * Every step the setup can have, in order. Which of them a workspace gets follows its facts (`stepsOf`): a question whose API could not be read, or that the person may not answer, is left out instead of shown
 * broken. No family-invitation step (the API has no invitation route). "Who gets back to customers" is Voice & tone's "who should the assistant say it will check with" (`follow_up_with`).
 */
export const STEP_IDS = ["shop", "name", "address", "hours", "saree", "sell", "prices", "promises", "callback", "ask", "agent", "ready"] as const;
export type StepId = (typeof STEP_IDS)[number];
/** The guided questions that save something of their own (remembered on this device as "saved"). */
export const GUIDED = ["name", "address", "sell", "prices", "promises", "callback"] as const;
export type GuidedId = (typeof GUIDED)[number];

/**
 * The steps of THIS workspace, in order. Without the guided facts (`profile`, `sell`, `talk`, `callback`, `canAsk` left out: the first-run setup on Today) it is exactly the four-step wizard of job BJ
 * (shop, hours, saree, agent, ready). With them: name and town when the business profile was read; the street address only for the Owner; what you sell as the saree step for a business whose list is the
 * catalogue, or the names then their prices for the other styles (a products business without the catalogue gets neither: its list cannot be saved anywhere yet); never say and who gets back when Voice & tone
 * was read (the Owner's); "try it" when the assistant's notes test is on.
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
/** The step to open: the one this device remembers by its id, kept inside the list; else the first. */
export function stepIndex(steps: readonly StepId[], at: StepId | null): number {
  const i = at ? steps.indexOf(at) : -1;
  return i >= 0 ? i : 0;
}

/** One thing typed in "What do you sell?", with the id it is saved under (made once, on this device, so a second press of Save is a retry and never a second entry). */
export type SoldName = { name: string; id: string; saved: boolean };
export const MAX_NAMES = 20;
/** What this device remembers of the guided questions (guided-store.ts): the step it is on, the questions saved, the names waiting for their prices. */
export type GuidedLocal = { at: StepId | null; saved: GuidedId[]; names: SoldName[] };
export const NEW_GUIDED: GuidedLocal = { at: null, saved: [], names: [] };

