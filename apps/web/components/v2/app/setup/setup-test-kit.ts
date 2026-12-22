import { setupWords } from "@/app/app/tenants/[tenantId]/setup-words";
import type { StoreSettings } from "@/lib/api/visits";
import type { TalkTraining } from "@/lib/talk-training/types";

import type { SetupActions, SetupFacts } from "./types";

export const T = "11111111-1111-4111-8111-111111111111";
export const BASE = `/app/tenants/${T}`;
export const words = setupWords("en");

const DEFAULT_WEEK = Object.fromEntries(["mon", "tue", "wed", "thu", "fri", "sat", "sun"].map((d) => [d, { open: "10:00", close: "20:30" }])) as StoreSettings["weekly_hours"];
export const defaultHours: StoreSettings = { weekly_hours: DEFAULT_WEEK, closed_dates: [], slot_minutes: 30, max_parallel: 2, is_default: true };

/** A brand-new workspace: hours never saved, no saree. */
export const fresh = (over: Partial<SetupFacts> = {}): SetupFacts => ({
  shop: "Asha Silks",
  hours: { settings: defaultHours, saved: false },
  sarees: 0,
  sending: { auto: false, quietStart: 21, quietEnd: 9, platformOn: true },
  members: 1,
  ...over,
});

export function actions(over: Partial<SetupActions> = {}): SetupActions & { saved: unknown[] } {
  const saved: unknown[] = [];
  return {
    saved,
    saveHours: async (s) => {
      saved.push(["hours", s]);
      return { ok: true, message: "Hours saved. Visits already booked were not changed.", settings: { ...s, is_default: false } };
    },
    saveItem: async (id, input) => {
      saved.push(["item", id, input]);
      return { ok: true, item: { id, ...input } as never };
    },
    ...over,
  };
}

/** A talk-training document as Voice & tone reads it (the never-say question sends it back whole). */
export const TALK: TalkTraining = { greeting: { te: "నమస్కారం" }, address: "garu", questions: ["Which colour?"], neverSay: ["guaranteed delivery"], objections: [], examples: [], sayLike: null, introduceAs: null };

/** A workspace with every guided question (guided setup v1): the Owner of a salon (services), its profile, Voice & tone's document and "check with", the notes test on. */
export const guided = (over: Partial<SetupFacts> = {}): SetupFacts =>
  fresh({
    role: "owner",
    profile: { name: "Asha Salon", town: "Vijayawada", languages: ["te", "en"], address: { line: "", area: "", pincode: "" } },
    sell: { style: "services", catalogue: false },
    talk: { training: TALK },
    callback: { value: "owner", name: null },
    canAsk: true,
    ...over,
  });

/** The guided saves, each recording what it was given (the order of the calls is in `calls`). */
export function guidedActions(over: Partial<SetupActions> = {}): SetupActions & { calls: unknown[][]; saved: unknown[] } {
  const calls: unknown[][] = [];
  const base = actions();
  return {
    ...base,
    calls,
    saveBusiness: async (_p, form) => {
      calls.push(["business", Object.fromEntries([...new Set(form.keys())].map((k) => [k, k === "languages" ? form.getAll(k) : form.get(k)]))]);
      return { ok: true };
    },
    saveEntry: async (style, id, form, extra) => {
      calls.push(["entry", style, id, form, extra]);
      return { ok: true, data: {} };
    },
    saveTalk: async (doc) => {
      calls.push(["talk", doc]);
      return { ok: true, data: {} };
    },
    saveFollowUp: async (change) => {
      calls.push(["followUp", change]);
      return { ok: true, data: {} };
    },
    ask: async (q) => {
      calls.push(["ask", q]);
      return { ok: true, answer: "We open at 10 on Sunday.", handOver: false };
    },
    ...over,
  };
}
