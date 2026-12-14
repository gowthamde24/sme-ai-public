"use server";

import { redirect } from "next/navigation";

import { loadStaff } from "@/lib/staff/load";
import { type PromoOutcome, createPromo, readDraft, setPromoStatus } from "@/lib/staff/promo";

/** The Promo codes page's two forms (plain server-action forms: no script on the page): create a code, pause or resume one. The API checks the role and every value again and writes the audit row. */
function back(out: PromoOutcome, keep: string, extra: Record<string, string> = {}): never {
  if (out === "signed_out") redirect("/staff/signed-out");
  const role = new URLSearchParams(keep.replace(/^\?/, "")).get("role");
  redirect(`/staff/promo-codes?${new URLSearchParams({ done: out, ...extra, ...(role ? { role } : {}) }).toString()}`);
}

export async function createPromoAction(formData: FormData): Promise<void> {
  const state = await loadStaff();
  const keep = String(formData.get("keep") ?? "");
  if (!state.ok) back("signed_out", keep);
  const draft = readDraft(formData);
  if (!draft) back("invalid", keep);
  back(await createPromo(state.data.overview.role, draft), keep);
}

export async function promoStatusAction(formData: FormData): Promise<void> {
  const state = await loadStaff();
  const keep = String(formData.get("keep") ?? "");
  if (!state.ok) back("signed_out", keep);
  const code = String(formData.get("code") ?? "");
  const status = formData.get("status") === "paused" ? "paused" : "active";
  back(await setPromoStatus(state.data.overview.role, code, status, String(formData.get("reason") ?? "")), keep, { code });
}
