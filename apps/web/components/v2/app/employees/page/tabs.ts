/** "calls" (Calls to people) is shown only where the page was given its moves (OUTGOING_CALL_SCREENS and an API that has it). */
export const TAB_KEYS = ["overview", "voice", "rules", "responsibilities", "activity", "phone", "calls"] as const;
export type TabKey = (typeof TAB_KEYS)[number];
export const isTab = (v: unknown): v is TabKey => (TAB_KEYS as readonly unknown[]).includes(v);
