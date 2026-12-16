/**
 * The words of the Launch page's "Sign-up settings" card (staff console: English only, no i18n; see ./words.ts). Client-safe: nothing imported.
 */
export type SettingKey = "phone_required" | "free_start_paise" | "email_only_paise" | "free_start_daily_cap" | "email_only_daily_cap";

export const SETTINGS_TEXT = {
  title: "Sign-up settings",
  label: {
    phone_required: "Phone step required",
    free_start_paise: "Free start with a checked phone",
    email_only_paise: "E-mail-only free start",
    free_start_daily_cap: "Free starts a day (checked phone)",
    email_only_daily_cap: "E-mail-only free starts a day",
  } satisfies Record<SettingKey, string>,
  today: "Free starts given today",
  todayUnknown: "Not known",
  todayNote: "“Today” starts at 05:30 India time (midnight UTC), the day the database counts.",
  yes: "Yes",
  no: "No",
  phoneOn: "New customers check their phone number (“One quick check”) and get the full free start.",
  phoneOff: (emailOnly: string) => `New customers get the e-mail-only free start (${emailOnly}) and no “One quick check” screen.`,
  ownerOnly: "Only the owner can change these settings.",
  change: "Change",
  formIntro: "Change only what you need: fields you leave as they are are not sent.",
  rupeesHint: "In ₹",
  capsHint: "Whole number",
  reason: "Reason (for the audit log)",
  typeWord: "Type",
  toConfirm: "to confirm",
  save: "Save sign-up settings",
  changedPrefix: "Changed:",
} as const;

/** What the screen says after the owner pressed Save: done, or one plain sentence per refusal. */
export const SETTINGS_OUTCOMES = ["changed", "nothing", "invalid", "confirm_mismatch", "reason", "not_owner", "second_factor", "off", "unclear", "failed", "signed_out"] as const;
export type SettingsOutcome = (typeof SETTINGS_OUTCOMES)[number];

export const SETTINGS_DONE: Record<SettingsOutcome, { tone: "ok" | "warn" | "bad"; text: string }> = {
  changed: { tone: "ok", text: "Sign-up settings saved." },
  nothing: { tone: "warn", text: "You did not change any setting. Nothing was sent." },
  invalid: { tone: "bad", text: "A value is not allowed: amounts in rupees (e-mail-only up to ₹1,000, free start up to ₹10,00,000), daily numbers from 0 to 1,00,000. Nothing changed." },
  confirm_mismatch: { tone: "bad", text: "The word did not match LAUNCH-SETTINGS. Nothing changed." },
  reason: { tone: "bad", text: "Write a reason (3 to 300 characters). Nothing changed." },
  not_owner: { tone: "bad", text: "Only the owner can change sign-up settings. Nothing changed." },
  second_factor: { tone: "bad", text: "This change needs your second sign-in step first. Sign in again, then try. Nothing changed." },
  off: { tone: "bad", text: "Changing sign-up settings is not switched on yet. Nothing changed." },
  unclear: { tone: "warn", text: "The API answered in a way this page does not understand, so the change may or may not have gone through. The values below are as they are now." },
  failed: { tone: "bad", text: "That did not go through. Nothing changed; try again in a minute." },
  signed_out: { tone: "bad", text: "You were signed out." },
};
