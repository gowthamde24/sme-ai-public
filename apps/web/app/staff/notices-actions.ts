"use server";

import { redirect } from "next/navigation";

import { loadStaff } from "@/lib/staff/load";
import { type NoticeOutcome, createNotice, endNotice, readNoticeForm } from "@/lib/staff/notices";

/** The Notices page's forms (plain server-action forms: no script on the page). "Preview" goes back to the page with the typed fields in the address (nothing is sent); "Publish" sends it. */
const FIELDS = ["kind", "audience", "businesses", "starts", "ends", "text_en", "text_te", "text_hi", "text_kn", "reason"] as const;
const roleOf = (keep: string) => new URLSearchParams(keep.replace(/^\?/, "")).get("role");
function back(out: NoticeOutcome | null, keep: string, draft?: string): never {
  if (out === "signed_out") redirect("/staff/signed-out");
  const role = roleOf(keep);
  redirect(`/staff/notices?${new URLSearchParams({ ...(out ? { done: out } : {}), ...(draft ? { draft } : {}), ...(role ? { role } : {}) }).toString()}`);
}

/** The typed fields, packed for the address (base64url JSON; at most a few kilobytes). */
async function packDraft(form: FormData): Promise<string> {
  const raw = Object.fromEntries(FIELDS.map((k) => [k, String(form.get(k) ?? "").slice(0, k === "businesses" ? 8000 : 400)]));
  return Buffer.from(JSON.stringify(raw)).toString("base64url");
}

export async function noticeAction(formData: FormData): Promise<void> {
  const state = await loadStaff();
  const keep = String(formData.get("keep") ?? "");
  if (!state.ok) back("signed_out", keep);
  const draft = await packDraft(formData);
  if (formData.get("go") !== "publish") back(null, keep, draft);
  const read = readNoticeForm(formData);
  if (!read.ok) back("invalid", keep, draft);
  back(await createNotice(state.data.overview.role, read.draft), keep);
}

export async function endNoticeAction(id: string, formData: FormData): Promise<void> {
  const state = await loadStaff();
  const keep = String(formData.get("keep") ?? "");
  if (!state.ok) back("signed_out", keep);
  back(await endNotice(state.data.overview.role, id), keep);
}
