"use server";

import { redirect } from "next/navigation";

import { type LaunchKind, pressLaunch } from "@/lib/staff/launch";
import { SETTING_KEYS, changeSignupSettings } from "@/lib/staff/launch-settings";

/**
 * The Launch page's two forms (plain server-action forms: no script on the page): LAUNCH opens public sign-up, CLOSE closes it. The owner types the word and a reason; the API checks both again and writes the audit row.
 * The page then shows what happened (`?done=`); a refusal keeps the reason typed out of the address (it is short and the owner's own words are not put in a link).
 */
export async function launchFormAction(formData: FormData): Promise<void> {
  const kind: LaunchKind = formData.get("kind") === "close" ? "close" : "open";
  const out = await pressLaunch(kind, String(formData.get("confirm") ?? ""), String(formData.get("reason") ?? ""));
  if (out === "signed_out") redirect("/staff/signed-out");
  redirect(`/staff/launch?${new URLSearchParams({ done: out, ...roleOf(formData) }).toString()}`);
}

/** The mock console's `?role=` survives the round trip (the form carries the page's query as `keep`). */
function roleOf(formData: FormData): Record<string, string> {
  const role = new URLSearchParams(String(formData.get("keep") ?? "").replace(/^\?/, "")).get("role");
  return role ? { role } : {};
}

/**
 * The "Sign-up settings" form (owner): the five fields, each with a hidden `was_<key>` (what the form started with) so only the changed settings are sent; the typed word LAUNCH-SETTINGS and a reason. The page then
 * says what happened (`?settings=` and, when done, `&changed=` with the setting names; the new values are the page's fresh read).
 */
export async function signupSettingsFormAction(formData: FormData): Promise<void> {
  const field = (name: string) => String(formData.get(name) ?? "");
  const values = Object.fromEntries(SETTING_KEYS.map((k) => [k, field(k)]));
  const was = Object.fromEntries(SETTING_KEYS.map((k) => [k, field(`was_${k}`)]));
  const out = await changeSignupSettings({ values, was, confirm: field("confirm"), reason: field("reason") });
  if (out.outcome === "signed_out") redirect("/staff/signed-out");
  redirect(`/staff/launch?${new URLSearchParams({ settings: out.outcome, ...(out.changed.length > 0 ? { changed: out.changed.join(",") } : {}), ...roleOf(formData) }).toString()}`);
}
