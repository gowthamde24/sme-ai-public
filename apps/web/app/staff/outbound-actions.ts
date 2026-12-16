"use server";

import { redirect } from "next/navigation";

import { loadStaff } from "@/lib/staff/load";
import { pressPause, setDailyCap } from "@/lib/staff/outbound";
import type { OutOutcome } from "@/lib/staff/outbound-words";

/**
 * The "Outgoing calls" page's two forms (plain server-action forms: no script on the page): pause or resume ALL real outbound calls (typed PAUSE / RESUME and a reason) and the default daily limit per workspace (a reason).
 * Owner only: checked here for the made-up console, and by the API for the real one. The page then says what happened (`?done=`).
 */
function back(out: OutOutcome, keep: string): never {
  if (out === "signed_out") redirect("/staff/signed-out");
  const role = new URLSearchParams(keep.replace(/^\?/, "")).get("role");
  redirect(`/staff/outbound?${new URLSearchParams({ done: out, ...(role ? { role } : {}) }).toString()}`);
}

export async function outboundPauseAction(formData: FormData): Promise<void> {
  const keep = String(formData.get("keep") ?? "");
  const state = await loadStaff();
  if (!state.ok) back("signed_out", keep);
  const kind = formData.get("kind") === "resume" ? "resume" : "pause";
  back(await pressPause(state.data.overview.role, kind, String(formData.get("confirm") ?? ""), String(formData.get("reason") ?? "")), keep);
}

export async function outboundCapAction(formData: FormData): Promise<void> {
  const keep = String(formData.get("keep") ?? "");
  const state = await loadStaff();
  if (!state.ok) back("signed_out", keep);
  back(await setDailyCap(state.data.overview.role, String(formData.get("cap") ?? ""), formData.get("no_cap") === "on", String(formData.get("reason") ?? "")), keep);
}
