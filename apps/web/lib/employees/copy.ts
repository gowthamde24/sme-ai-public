import type { AssistantStatus } from "@/lib/assistant-status/types";

import examples from "./copy-examples.json";
import type { Employee } from "./types";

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
  readonly main: { readonly id: string; readonly name: string; readonly gender: Gender | null };
  readonly language: string;
  readonly businessType: string;
  readonly gender: Gender;
  readonly names: Readonly<Record<Gender, readonly string[]>>;
  readonly voices: readonly CopyVoice[];
  readonly rules: readonly CopyRule[];
  /** May the form ask what the job needs (EMPLOYEE_QUESTIONS on the API)? */
  readonly questions: boolean;
};
/** What is the copy's own. A phone number is never part of it: a copy is on at once, so a number would let it answer customers before anybody has tried it. */
export type CopyInput = { readonly name: string; readonly gender: Gender; readonly voiceId: string | null; readonly job: string; readonly neverSay: readonly string[]; readonly rules: readonly CopyRule[] };

/** One number of the shop. `employeeId: null` = the main assistant; `answering: false` with an id = that employee is off, so the main assistant answers now. */
export type AnsweredLine = { readonly id: string; readonly display: string; readonly employeeId: string | null; readonly answering: boolean; /** false = calls are off on this number or it is still getting ready: nobody answers it, whoever is chosen; absent = an older API says nothing */ readonly callsOn?: boolean };
export type AnsweredLines = { readonly lines: readonly AnsweredLine[]; /** of the SHOP, over all its numbers */ readonly callsAtOnce: number };
/** A name for each employee's id, whether it can be chosen for a number (it is on), and whose voice it has (`null` = not known here). */
export type Teammate = { readonly id: string; readonly name: string; readonly isDefault: boolean; readonly on: boolean; readonly gender?: Gender | null };
export const teamOf = (list: readonly Employee[], mainGender: Gender | null): Teammate[] => list.map((e) => ({ id: e.id, name: e.name, isDefault: e.isDefault, on: e.status === "on", gender: e.isDefault ? mainGender : (e.copy?.gender ?? null) }));
/** Hindi says "देगी" of a woman and "देगा" of a man: the word key for this voice, or the plain one where the voice is not known. */
export const byVoice = (key: string, gender: Gender | null | undefined): string => (gender === "female" ? `${key}.f` : gender === "male" ? `${key}.m` : key);
/**
 * Why nobody answers. Only a PAUSED shop is silent, for every number and every employee (the inbound call path: `phone_line_find`, `inbound_on` false; the caller hears one sentence). A shop that never pressed Go live still answers on a number whose calls are
 * on, so `not_live` and `in_training` are not named here; a status that could not be read claims nothing.
 */
export type PausedBy = "shop" | "support" | null;
export const pausedBy = (s: AssistantStatus | null): PausedBy => (s?.state !== "paused" ? null : s.heldBySupport ? "support" : "shop");
/** What a number's own row says instead of "On. Your assistant answers.": nobody, while the business is paused; the employee's name, when it is not the main assistant that answers. null = the row as it is. */
export type RowAnswer = { readonly key: string; readonly name?: string } | null;
export function rowAnswer(number: { readonly id?: string | null; readonly display: string }, paused: PausedBy, answered: AnsweredLines | null, team: readonly Teammate[], other: string): RowAnswer {
  if (paused) return { key: "phn.calls.paused" };
  const line = answered?.lines.find((l) => (number.id ? l.id === number.id : l.display === number.display));
  if (!line || line.employeeId === null || !line.answering) return null;
  const who = team.find((p) => p.id === line.employeeId);
  return who?.isDefault ? null : { key: byVoice("phn.calls.on.by", who?.gender), name: who?.name ?? other };
}
/** Where the Owner adds a line, and its price for a month (only while extra lines are on). */
export type MoreLines = { readonly href: string; readonly price: number } | null;

/**
 * The example sentences to tap, for the kind of business (data, like lib/examples: ./copy-examples.json; a type that is not in it gets the general ones). Jobs of an INCOMING call only: a copy makes no calls and writes no WhatsApp.
 * The words: `emp.copy.ex.<id>`.
 */
export function examplesFor(businessType: string): readonly string[] {
  const types: Readonly<Record<string, string>> = examples.types;
  const groups: Readonly<Record<string, readonly string[]>> = examples.groups;
  return groups[Object.hasOwn(types, businessType) ? types[businessType] : "general"];
}
