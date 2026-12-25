"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { LANGS } from "@/i18n/lang";
import { ApiAuthError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import type { SavedAnswer } from "@/lib/api/not-answered";
import { requireUser } from "@/lib/auth/session";
import { dropQuestion, saveAnswer, type Saved } from "@/lib/not-answered/source";

/** The two moves of "Questions I couldn't answer": save the answer into the shop's notes, or take the question off the list. Owner and Admin (the API checks it again). The workspace is the one the page bound. */
async function asEditor<T>(tenantId: string, questionId: unknown, act: (token: string, id: string) => Promise<Saved<T>>): Promise<Saved<T>> {
  const user = await requireUser();
  if (!isCanonicalUuid(tenantId) || typeof questionId !== "string" || !isCanonicalUuid(questionId)) return { ok: false, error: "gone" };
  try {
    const role = (await fetchTenant(user.accessToken, tenantId)).role;
    if (role !== "owner" && role !== "admin") return { ok: false, error: "forbidden" };
    const out = await act(user.accessToken, questionId);
    if (out.ok) revalidatePath(`/app/tenants/${tenantId}/ai-team/training`); // (the notes box on the same page shows the new line)
    return out;
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    return { ok: false, error: "down" };
  }
}

export async function answerQuestionAction(tenantId: string, language: string, questionId: unknown, answer: unknown): Promise<Saved<SavedAnswer>> {
  if (typeof answer !== "string") return { ok: false, error: "empty" };
  return asEditor(tenantId, questionId, (token, id) => saveAnswer(token, tenantId, id, answer, (LANGS as readonly string[]).includes(language) ? language : "en"));
}
export async function questionNotNeededAction(tenantId: string, questionId: unknown): Promise<Saved<null>> {
  return asEditor(tenantId, questionId, (token, id) => dropQuestion(token, tenantId, id));
}
