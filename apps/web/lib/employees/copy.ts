import examples from "./copy-examples.json";

/**
 * "Another assistant like the main one" (C1's docs/contracts/employees.md, "A copy of the main assistant"; web flag EMPLOYEE_COPY). The closed words, the limits and the shapes the form and the numbers list share.
 */
export const COPY_RULES = ["prices", "discounts", "refunds"] as const;
export type CopyRule = (typeof COPY_RULES)[number];
export const GENDERS = ["female", "male"] as const;
export type Gender = (typeof GENDERS)[number];
export const JOB_MAX = 500;

export type CopyVoice = { readonly id: string; readonly name: string; readonly gender: Gender; readonly language: string; readonly suggested: boolean };
/** What the form starts with. `rules` = only those the shop has not set itself. */
export type CopyStart = {
  readonly main: { readonly id: string; readonly name: string };
  readonly language: string;
  readonly businessType: string;
  readonly gender: Gender;
  readonly names: Readonly<Record<Gender, readonly string[]>>;
  readonly voices: readonly CopyVoice[];
  readonly rules: readonly CopyRule[];
};
/** What is the copy's own. A phone number is never part of it: a copy is on at once, so a number would let it answer customers before anybody has tried it. */
export type CopyInput = { readonly name: string; readonly gender: Gender; readonly voiceId: string | null; readonly job: string; readonly neverSay: readonly string[]; readonly rules: readonly CopyRule[] };

/** One number of the shop. `employeeId: null` = the main assistant; `answering: false` with an id = that employee is off, so the main assistant answers now. */
export type AnsweredLine = { readonly id: string; readonly display: string; readonly employeeId: string | null; readonly answering: boolean };
export type AnsweredLines = { readonly lines: readonly AnsweredLine[]; /** of the SHOP, over all its numbers */ readonly callsAtOnce: number };
/** A name for each employee's id, and whether it can be chosen for a number (it is on). */
export type Teammate = { readonly id: string; readonly name: string; readonly isDefault: boolean; readonly on: boolean };

/**
 * The example sentences to tap, for the kind of business (data, like lib/examples: ./copy-examples.json; a type that is not in it gets the general ones). Jobs of an INCOMING call only: a copy makes no calls and writes no WhatsApp.
 * The words: `emp.copy.ex.<id>`.
 */
export function examplesFor(businessType: string): readonly string[] {
  const types: Readonly<Record<string, string>> = examples.types;
  const groups: Readonly<Record<string, readonly string[]>> = examples.groups;
  return groups[Object.hasOwn(types, businessType) ? types[businessType] : "general"];
}
