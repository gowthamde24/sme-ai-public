/**
 * The day-one checklist (design system v6, owner 13 Nov 2026): seven steps with their time estimates, the three middle ones optional (the assistant starts with working defaults), and what is needed to go live (a business name and a connected phone number; nothing else).
 * Pure: no fetch, no React. The server decides which steps are done from what it can read; a step it cannot read is not done.
 */
export const STEP_IDS = ["shop", "catalogue", "speaks", "rules", "practise", "phone", "sources"] as const;
export type StepId = (typeof STEP_IDS)[number];
/** Minutes each step takes (together "about 15 minutes"). */
export const STEP_MINUTES: Readonly<Record<StepId, number>> = { shop: 2, catalogue: 4, speaks: 2, rules: 2, practise: 2, phone: 1, sources: 2 };
/** Steps 3 to 5: "Optional · defaults are set". */
export const OPTIONAL_STEPS: ReadonlySet<StepId> = new Set<StepId>(["speaks", "rules", "practise"]);
export const TOTAL_MINUTES = STEP_IDS.reduce((sum, id) => sum + STEP_MINUTES[id], 0);

/** `waiting`: the step is under way but not finished by us or the owner (the phone number while the phone network switches it on, C1 18 Dec 2026): never drawn as done, never the next step, and it does not hold up "Go live". */
export type StepView = { id: StepId; minutes: number; optional: boolean; done: boolean; current: boolean; href: string; waiting?: boolean };

/**
 * Where each step opens (existing pages; the My assistant tabs are the assistant slice's). "Add your catalogue & prices" opens the catalogue only for a business type that HAS one (the `catalogue` module: the
 * saree catalogue, or the materials list of a building-materials business); every other type opens "What you sell" (a page that is on for every type), never the saree catalogue and never a page that says
 * "This part is not switched on" (owner, 25 Nov 2026).
 * Guided setup v1 (22 Dec 2026, no double asking): the steps the guided setup asks (the business's name, what it sells, the rules = what it must never say, and the opening hours of the Get started card) open that
 * question of /setup (`?q=`); the setup page sends a question it does not ask for this workspace to the page that always held it.
 */
export function stepHref(id: StepId, base: string, hasCatalogue = true): string {
  switch (id) {
    case "shop":
      return `${base}/setup?q=name`;
    case "catalogue":
      return hasCatalogue ? `${base}/setup?q=saree` : `${base}/setup?q=sell`;
    case "speaks":
      return `${base}/ai-team/training?section=voice`;
    case "rules":
      return `${base}/setup?q=promises`;
    case "practise":
      return `${base}/ai-team/training?section=practice`;
    case "phone":
      return `${base}/phone-number`;
    case "sources":
      return `${base}/lead-sources`;
  }
}

/** The seven steps with the first one not done (and not waiting) marked as the current one. */
export function stepViews(done: Readonly<Partial<Record<StepId, boolean>>>, base: string, hasCatalogue = true, waiting: Readonly<Partial<Record<StepId, boolean>>> = {}): StepView[] {
  const isWaiting = (id: StepId) => !done[id] && waiting[id] === true;
  const first = STEP_IDS.find((id) => !done[id] && !isWaiting(id)) ?? null;
  return STEP_IDS.map((id) => ({ id, minutes: STEP_MINUTES[id], optional: OPTIONAL_STEPS.has(id), done: done[id] === true, current: id === first, href: stepHref(id, base, hasCatalogue), ...(isWaiting(id) ? { waiting: true } : {}) }));
}
export const doneCount = (steps: readonly { done: boolean }[]): number => steps.filter((s) => s.done).length;

/**
 * Two more steps the Get started card may show (9 Dec 2026), read from the morning page's `get_started` (C1's today-morning.md): `opening_hours` is done when the shop's hours were saved (not the defaults),
 * `handover_rules` when at least one person is set to take over. Both are optional and live only on the card: they are not among the seven of the day-one screen. A step the API does not send is not drawn.
 */
export const EXTRA_STEP_IDS = ["opening_hours", "handover_rules"] as const;
export type ExtraStepId = (typeof EXTRA_STEP_IDS)[number];
export type StartedStep = Omit<StepView, "id"> & { id: StepId | ExtraStepId };
const EXTRA_MINUTES: Readonly<Record<ExtraStepId, number>> = { opening_hours: 1, handover_rules: 2 };
export function extraStepViews(done: Readonly<Partial<Record<ExtraStepId, boolean>>> | null, base: string): StartedStep[] {
  if (!done) return [];
  return EXTRA_STEP_IDS.filter((id) => typeof done[id] === "boolean").map((id) => ({ id, minutes: EXTRA_MINUTES[id], optional: true, done: done[id] === true, current: false, href: id === "opening_hours" ? `${base}/setup?q=hours` : `${base}/my-assistant?tab=rules` }));
}

/** What the person chose about the checklist, kept per workspace in a cookie: `skipped` = "Skip for now" (Today shows the "Finish setup" chip), `dismissed` = the chip was put away. Anything else is "open". */
export type SetupChoice = "open" | "skipped" | "dismissed";

/**
 * Whether Today shows the checklist instead of the command band: until the assistant is live, unless it was skipped or the chip dismissed; `reopen` (the chip's link) shows it again whatever the state, once. Only for the people who set the business up (owner, admin).
 */
/** Whether the assistant is, or was, live. A paused one was live before: Today keeps its band with "Your assistant is off" (the first-day checklist would take the band's place and hide that line). null = not known, taken as live. */
export const pastFirstDay = (state: string | null): boolean => state === null || state === "live" || state === "paused";
export function showChecklist({ live, choice, reopen, manages }: { live: boolean; choice: SetupChoice; reopen: boolean; manages: boolean }): boolean {
  if (!manages) return false;
  if (reopen) return true;
  return !live && choice === "open";
}
/** The small "Finish setup · N/7" chip: shown on the normal Today while steps are left and it was not dismissed (it disappears when all seven are done). */
export function showChip({ done, choice, checklistShown, manages }: { done: number; choice: SetupChoice; checklistShown: boolean; manages: boolean }): boolean {
  return manages && !checklistShown && choice !== "dismissed" && done < STEP_IDS.length;
}
