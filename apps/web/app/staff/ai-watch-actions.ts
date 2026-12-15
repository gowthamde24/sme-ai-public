"use server";

import { redirect } from "next/navigation";

import { type AiLimitOutcome, readLimitForm, setAiLimit } from "@/lib/staff/ai-watch";
import { loadStaff } from "@/lib/staff/load";

/** AI watch's one form (plain server-action form: no script on the page): a business's AI day limit, or back to the plan's own. The API checks the role and the value again and writes the audit row. */
function back(out: AiLimitOutcome, keep: string): never {
  if (out === "signed_out") redirect("/staff/signed-out");
  const role = new URLSearchParams(keep.replace(/^\?/, "")).get("role");
  redirect(`/staff/ai-watch?${new URLSearchParams({ done: out, ...(role ? { role } : {}) }).toString()}`);
}

export async function aiLimitAction(tenantId: string, formData: FormData): Promise<void> {
  const state = await loadStaff();
  const keep = String(formData.get("keep") ?? "");
  if (!state.ok) back("signed_out", keep);
  const form = readLimitForm(tenantId, formData);
  if (!form) back("invalid", keep);
  back(await setAiLimit(state.data.overview.role, form.tenantId, form.dayRupees, form.reason), keep);
}
