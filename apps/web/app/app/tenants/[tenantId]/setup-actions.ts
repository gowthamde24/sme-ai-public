"use server";

import { redirect } from "next/navigation";

import { getLang } from "@/i18n/get-lang";
import { ApiAuthError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { requireUser } from "@/lib/auth/session";
import { apiFor, contextMode } from "@/lib/context/server";

import { writeSetupProgress, type SetupProgress } from "./setup-progress";

/**
 * "Try it" of the guided setup (guided setup v1): ONE question to the assistant's notes test (`POST /ai-assistant/context/test`, the same door the About my business screen uses), Owner and Admin only. Nothing is
 * sent to anyone and nothing is saved. A refusal is a closed word the step has a sentence for (`gs.err.*`); the API's own English is never passed on.
 */
export async function askSetupAction(tenantId: string, question: unknown): Promise<{ ok: true; answer: string; handOver: boolean } | { ok: false; error: string }> {
  const text = typeof question === "string" ? question.trim().slice(0, 500) : "";
  if (!isCanonicalUuid(tenantId) || text === "") return { ok: false, error: "invalid" };
  const mode = contextMode();
  if (mode === "off") return { ok: false, error: "failed" };
  const user = await requireUser();
  try {
    const role = (await fetchTenant(user.accessToken, tenantId)).role;
    if (role !== "owner" && role !== "admin") return { ok: false, error: "role" };
    const api = apiFor(mode, user.accessToken, tenantId);
    if (!api) return { ok: false, error: "failed" };
    const done = await api.test(text, await getLang());
    if (!done.ok) return { ok: false, error: done.error === "slow" ? "slow" : done.error === "busy" ? "busy" : done.error === "forbidden" ? "role" : "failed" };
    return { ok: true, answer: done.data.answer, handOver: done.data.wouldHandOver };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    return { ok: false, error: "failed" };
  }
}

/** The guided setup's progress for Today's button (setup-progress.ts): Owner and Admin, this browser only. */
export async function markSetupAction(tenantId: string, state: unknown): Promise<{ ok: boolean; progress?: SetupProgress }> {
  if (!isCanonicalUuid(tenantId) || (state !== "started" && state !== "done" && state !== "skipped")) return { ok: false };
  const user = await requireUser();
  try {
    const role = (await fetchTenant(user.accessToken, tenantId)).role;
    if (role !== "owner" && role !== "admin") return { ok: false };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    return { ok: false };
  }
  return { ok: true, progress: await writeSetupProgress(tenantId, state) };
}
