/** What ONE AI employee has now, one thing at a time (docs/contracts/employees.md, "One thing at a time"; GET /employees/{id}/own). */
export const OWN_PARTS = ["name", "voice", "greeting", "tone", "job", "never_say"] as const;
export type OwnPart = (typeof OWN_PARTS)[number];
/** `fromMain`: this copy has none of its own and speaks as the main assistant does. */
export type OwnItem = { part: OwnPart; shown: string | string[] | null; fromMain: boolean };
/** `byChat`: the assistant can change them here (its plan cards are on for this workspace). */
export type OwnNow = { byChat: boolean; items: OwnItem[] };
