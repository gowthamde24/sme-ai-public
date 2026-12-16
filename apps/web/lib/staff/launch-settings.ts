import { ApiContractError, ApiRequestError, apiRequest } from "@/lib/api/client";
import { bool, int, list, oneOf, optInt, rec } from "@/lib/api/shape";
import { requireUser } from "@/lib/auth/session";
import { rupeesToPaise } from "@/lib/money";
import { staffConsole } from "@/lib/screens/flag";

import type { SettingKey, SettingsOutcome } from "./launch-settings-words";

/**
 * The sign-up settings on the Launch page (C1's docs/contracts/admin-launch-settings.md, 16 Dec 2026): `GET /v1/admin/launch` (owner, support) carries `signup` (the five settings and `free_starts_today`, counted from UTC
 * midnight = 05:30 India time); `PUT /v1/admin/launch/signup-settings {confirm: "LAUNCH-SETTINGS", reason, ...only the settings that change}` is the OWNER's and answers `{signup, changed}`. An API without `signup` (today's
 * production) or with a broken one draws no card; the rest of the Launch page still draws. SERVER ONLY.
 */
export const SETTING_KEYS = ["phone_required", "free_start_paise", "email_only_paise", "free_start_daily_cap", "email_only_daily_cap"] as const satisfies readonly SettingKey[];
export const SETTINGS_WORD = "LAUNCH-SETTINGS";
/** The tables' own CHECKs (the API and the database check them again). */
export const MAX = { free_start_paise: 100_000_000, email_only_paise: 100_000, free_start_daily_cap: 100_000, email_only_daily_cap: 100_000 } as const;

export type SignupSettings = {
  phoneRequired: boolean;
  freeStartPaise: number;
  emailOnlyPaise: number;
  freeStartDailyCap: number;
  emailOnlyDailyCap: number;
  /** null when the database did not answer it */
  freeStartsToday: number | null;
};
export type SettingsChange = Partial<{ phone_required: boolean; free_start_paise: number; email_only_paise: number; free_start_daily_cap: number; email_only_daily_cap: number }>;

/** Strict: a wrong shape is an ApiContractError. */
export function parseSignupSettings(raw: unknown): SignupSettings {
  const o = rec(raw, "signup");
  return {
    phoneRequired: bool(o.phone_required, "phone_required"),
    freeStartPaise: int(o.free_start_paise, "free_start_paise", 0, MAX.free_start_paise),
    emailOnlyPaise: int(o.email_only_paise, "email_only_paise", 0, MAX.email_only_paise),
    freeStartDailyCap: int(o.free_start_daily_cap, "free_start_daily_cap", 0, MAX.free_start_daily_cap),
    emailOnlyDailyCap: int(o.email_only_daily_cap, "email_only_daily_cap", 0, MAX.email_only_daily_cap),
    freeStartsToday: optInt(o.free_starts_today, "free_starts_today"),
  };
}

/** For the GET: missing (an API before C1's #1518) or malformed = null, so the page draws without the card instead of failing. */
export function readSignup(raw: unknown): SignupSettings | null {
  if (raw === undefined || raw === null) return null;
  try {
    return parseSignupSettings(raw);
  } catch {
    return null;
  }
}

/** The PUT's answer, strict. */
export function parseSettingsAnswer(raw: unknown): { signup: SignupSettings; changed: SettingKey[] } {
  const o = rec(raw, "signup settings answer");
  return { signup: parseSignupSettings(o.signup), changed: list(o.changed, "changed", SETTING_KEYS.length).map((k) => oneOf(k, SETTING_KEYS, "changed key")) };
}

/** What the form's inputs hold for a setting (the inputs' starting text and the hidden `was_` fields). */
export function formValues(s: SignupSettings): Record<SettingKey, string> {
  return {
    phone_required: s.phoneRequired ? "true" : "false",
    free_start_paise: String(s.freeStartPaise / 100),
    email_only_paise: String(s.emailOnlyPaise / 100),
    free_start_daily_cap: String(s.freeStartDailyCap),
    email_only_daily_cap: String(s.emailOnlyDailyCap),
  };
}

const capOf = (text: string, max: number): number | null => (/^\d{1,6}$/.test(text.trim()) && Number(text.trim()) <= max ? Number(text.trim()) : null);
const flagOf = (text: string): boolean | null => (text === "true" ? true : text === "false" ? false : null);
function valueOf(key: SettingKey, text: string): boolean | number | null {
  if (key === "phone_required") return flagOf(text.trim());
  if (key === "free_start_paise" || key === "email_only_paise") return text.trim() === "" ? null : rupeesToPaise(text, MAX[key]);
  return capOf(text, MAX[key]);
}

/**
 * Only the settings the owner changed on the form: each field's value against what the form started with (`was`). "invalid" when a field is empty or out of range. A missing or garbled `was` counts as changed (the
 * value is still range-checked here, by the API and by the database).
 */
export function changesFrom(values: Partial<Record<SettingKey, string>>, was: Partial<Record<SettingKey, string>>): SettingsChange | "invalid" {
  const out: Record<string, boolean | number> = {};
  for (const key of SETTING_KEYS) {
    const now = valueOf(key, values[key] ?? "");
    if (now === null) return "invalid";
    const before = valueOf(key, was[key] ?? "");
    if (before !== now) out[key] = now;
  }
  return out as SettingsChange;
}

export type SettingsForm = { values: Partial<Record<SettingKey, string>>; was: Partial<Record<SettingKey, string>>; confirm: string; reason: string };

/** Save (the owner): the typed word and the reason are checked here and again by the API; only the changed settings are sent. */
export async function changeSignupSettings(form: SettingsForm): Promise<{ outcome: SettingsOutcome; changed: SettingKey[] }> {
  const no = (outcome: SettingsOutcome) => ({ outcome, changed: [] });
  if (form.confirm.trim() !== SETTINGS_WORD) return no("confirm_mismatch");
  const why = form.reason.trim();
  if (why.length < 3 || why.length > 300) return no("reason");
  const changes = changesFrom(form.values, form.was);
  if (changes === "invalid") return no("invalid");
  const keys = SETTING_KEYS.filter((k) => k in changes);
  if (keys.length === 0) return no("nothing");
  if (staffConsole() !== "on") return { outcome: "changed", changed: keys }; // the made-up console: nothing is sent
  const t = (await requireUser()).accessToken;
  try {
    const got = parseSettingsAnswer(await apiRequest("/v1/admin/launch/signup-settings", t, { method: "PUT", body: JSON.stringify({ confirm: SETTINGS_WORD, reason: why, ...changes }) }));
    return { outcome: "changed", changed: got.changed };
  } catch (error) {
    if (error instanceof ApiRequestError) {
      if (error.status === 401) return no("signed_out");
      if (error.status === 404) return no("off");
      if (error.status === 403) return no(error.code === "second_factor_required" ? "second_factor" : "not_owner");
      if (error.code === "confirm_mismatch") return no("confirm_mismatch");
      if (error.code === "reason_required") return no("reason");
      if (error.code === "validation_error" || error.status === 422) return no("invalid");
    }
    if (error instanceof ApiContractError) return no("unclear"); // the API said yes in a shape we do not know: it may have changed
    return no("failed");
  }
}
