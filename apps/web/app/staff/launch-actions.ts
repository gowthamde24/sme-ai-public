"use server";

import { redirect } from "next/navigation";

import { type LaunchKind, pressLaunch } from "@/lib/staff/launch";

/**
 * The Launch page's two forms (plain server-action forms: no script on the page): LAUNCH opens public sign-up, CLOSE closes it. The owner types the word and a reason; the API checks both again and writes the audit row.
 * The page then shows what happened (`?done=`); a refusal keeps the reason typed out of the address (it is short and the owner's own words are not put in a link).
 */
export async function launchFormAction(formData: FormData): Promise<void> {
  const kind: LaunchKind = formData.get("kind") === "close" ? "close" : "open";
  const out = await pressLaunch(kind, String(formData.get("confirm") ?? ""), String(formData.get("reason") ?? ""));
  if (out === "signed_out") redirect("/staff/signed-out");
  const keep = String(formData.get("keep") ?? "");
  const role = new URLSearchParams(keep.replace(/^\?/, "")).get("role");
  redirect(`/staff/launch?${new URLSearchParams({ done: out, ...(role ? { role } : {}) }).toString()}`);
}
