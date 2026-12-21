import { CALL_LANGS, GOALS, RULE_CHANNELS, RULE_SOURCES, type Channel, type Goal, type RuleLang, type SourceTag } from "@/lib/outreach/types";

/**
 * The calling rule a plan asks for (`Plan.rule`, only "call every new enquiry"; C1's contract, 21 Dec 2026): what the Owner approves on the rules page, filled in for them. Tolerant: a value this app does not know falls back to the form's
 * own default, because the Owner reads the form before the one press that approves it.
 */
export type PlanHours = { fromMinute: number; toMinute: number };
export type PlanRule = { /** the lead sources that are connected; the Owner picks when there are several */ sources: SourceTag[]; source: SourceTag | null; withinMinutes: number; goal: Goal | null; channel: Channel | null; language: RuleLang | null; questions: string[]; /** other hours than the business's calling hours were asked for (a rule has none of its own) */ askedHours: PlanHours | null; hours: PlanHours | null };

const isRec = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const oneOf = <T extends string>(v: unknown, allowed: readonly T[]): T | null => ((allowed as readonly unknown[]).includes(v) ? (v as T) : null);
const minute = (v: unknown): number | null => (typeof v === "number" && Number.isInteger(v) && v >= 0 && v <= 1440 ? v : null);
function hoursOf(v: unknown): PlanHours | null {
  const from = isRec(v) ? minute(v.from_minute) : null;
  const to = isRec(v) ? minute(v.to_minute) : null;
  return from !== null && to !== null ? { fromMinute: from, toMinute: to } : null;
}

export function parsePlanRule(v: unknown): PlanRule | null {
  if (!isRec(v)) return null;
  const sources = (Array.isArray(v.sources) ? v.sources : []).flatMap((s) => {
    const tag = isRec(s) ? oneOf(s.source, RULE_SOURCES) : null;
    return tag ? [tag] : [];
  });
  const hours = hoursOf(v.hours);
  const asked = hoursOf(v.asked_hours);
  return {
    sources,
    source: oneOf(v.source, RULE_SOURCES) ?? (sources.length === 1 ? sources[0] : null),
    withinMinutes: typeof v.within_minutes === "number" && Number.isInteger(v.within_minutes) && v.within_minutes >= 0 && v.within_minutes <= 120 ? v.within_minutes : 0,
    goal: oneOf(v.goal, GOALS),
    channel: oneOf(v.channel, RULE_CHANNELS),
    language: oneOf(v.language, [...CALL_LANGS, "auto"] as const),
    questions: (Array.isArray(v.questions) ? v.questions : []).filter((q): q is string => typeof q === "string" && q.trim() !== "").map((q) => q.trim().slice(0, 300)).slice(0, 10),
    hours,
    askedHours: asked && hours && (asked.fromMinute !== hours.fromMinute || asked.toMinute !== hours.toMinute) ? asked : null,
  };
}
