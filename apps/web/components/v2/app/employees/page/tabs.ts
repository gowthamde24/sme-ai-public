/** "calls" (Calls to people) is shown only where the page was given its moves (OUTGOING_CALL_SCREENS and an API that has it). */
export const TAB_KEYS = ["overview", "own", "voice", "rules", "responsibilities", "activity", "phone", "calls"] as const;
export type TabKey = (typeof TAB_KEYS)[number];
/** A copy of the main assistant takes its languages, rules, hours and work from the shop at every call, and calls nobody: only what is its own ("own"), its calls and its number. Everybody else has no "own". */
const OF_A_COPY: readonly TabKey[] = ["overview", "own", "activity", "phone"];
export const tabsFor = (copy: boolean, calls: boolean): readonly TabKey[] => (copy ? OF_A_COPY : TAB_KEYS.filter((k) => k !== "own" && (k !== "calls" || calls)));
export const isTab = (v: unknown): v is TabKey => (TAB_KEYS as readonly unknown[]).includes(v);
