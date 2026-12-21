import { WRITTEN_SOURCES, type SourceTag } from "./types";

/**
 * The lead source a new rule starts with when it is opened from a plan: the one the plan names, else one that is connected, else the website form, but never one that has a rule already: the API refuses a second rule for a source, and the
 * Owner's one press would fail (seen on staging, 21 Dec 2026). When every source has a rule, the plan's own choice stays and the form says why it cannot be saved.
 */
export function startSource(asked: SourceTag | null, connected: readonly SourceTag[], taken: readonly string[]): SourceTag | null {
  const order: SourceTag[] = [...(asked ? [asked] : []), ...connected, "website_form", ...WRITTEN_SOURCES];
  return order.find((s) => !taken.includes(s)) ?? asked;
}
