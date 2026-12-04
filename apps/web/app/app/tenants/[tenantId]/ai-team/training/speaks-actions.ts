"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { getAiUndertaking } from "@/lib/api/ai-undertaking";
import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { requireUser } from "@/lib/auth/session";
import { speaksPanelScreens, talkTrainingScreens } from "@/lib/screens/flag";
import { MOCK_UNDERTAKING, type AiUndertaking } from "@/lib/talk-training/ai-undertaking";
import { cleanIntroduce } from "@/lib/talk-training/introduce";
import { speaksProblem, type HowSpeaks, type SpeaksChange, type SpeaksProblem } from "@/lib/talk-training/speaks";
import { saveSpeaks, type Facts } from "@/lib/talk-training/speaks-source";

import { readFacts } from "./speaks-facts";

/**
 * "How your assistant speaks": the Owner or an Admin saves any subset of Tone, Words, Introduce as, the background and "Say AI assistant when greeting" (job speaks-panel; C1's contract docs/contracts/how-assistant-speaks.md: Owner and the second factor, `403 mfa_required`; `422 validation_error`). Checked here first with the contract's rules.
 * The answer is the whole object as it now stands.
 */
export type SpeaksResult = { ok: true; data: HowSpeaks } | { ok: false; error: SpeaksProblem | "say_ai_stale" | "forbidden" | "mfa" | "not_available" | "down" | "rejected" };
export type UndertakingResult = { ok: true; data: AiUndertaking } | { ok: false; error: "forbidden" | "mfa" | "not_available" | "down" };

/** The promise, as the API words it, read when the Owner is about to take the AI mention out of the opening line. */
export async function readUndertakingAction(tenantId: string): Promise<UndertakingResult> {
  if (!talkTrainingScreens() || speaksPanelScreens() === "off") return { ok: false, error: "not_available" };
  if (!isCanonicalUuid(tenantId)) return { ok: false, error: "forbidden" };
  const user = await requireUser();
  try {
    if ((await fetchTenant(user.accessToken, tenantId)).role !== "owner") return { ok: false, error: "forbidden" };
    return { ok: true, data: speaksPanelScreens() === "mock" ? MOCK_UNDERTAKING : await getAiUndertaking(user.accessToken, tenantId) };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError) {
      if (error.code === "mfa_required") return { ok: false, error: "mfa" };
      if (error.status === 403) return { ok: false, error: "forbidden" };
      if (error.status === 404) return { ok: false, error: "not_available" };
    }
    return { ok: false, error: "down" };
  }
}

export async function saveSpeaksAction(tenantId: string, input: unknown): Promise<SpeaksResult> {
  if (!talkTrainingScreens() || speaksPanelScreens() === "off") return { ok: false, error: "not_available" };
  if (!isCanonicalUuid(tenantId)) return { ok: false, error: "forbidden" };
  const problem = speaksProblem(input);
  if (problem) return { ok: false, error: problem };
  const c = input as SpeaksChange;
  const change: SpeaksChange = { ...c, ...(c.introduceAs ? { introduceAs: cleanIntroduce(c.introduceAs) } : {}) };
  const user = await requireUser();
  try {
    const tenant = await fetchTenant(user.accessToken, tenantId);
    if (tenant.role !== "owner" && tenant.role !== "admin") return { ok: false, error: "forbidden" }; // (the API checks again and answers 403 / mfa_required itself)
    if (change.sayAi !== undefined && tenant.role !== "owner") return { ok: false, error: "forbidden" }; // the AI mention is the Owner's alone (C1, greeting-disclosure.md, 30 Nov 2026)
    if (change.followUp !== undefined && tenant.role !== "owner") return { ok: false, error: "forbidden" }; // who the assistant names is the Owner's (C1, follow-up.md: PUT is Owner)
    if (change.callerAddress !== undefined && tenant.role !== "owner") return { ok: false, error: "forbidden" }; // how callers are addressed is the Owner's (C1, how-assistant-speaks.md: PUT is Owner)
    const facts: Facts = await readFacts(user.accessToken, tenantId, user.id);
    const data = await saveSpeaks({ token: user.accessToken, tenantId }, change, facts);
    revalidatePath(`/app/tenants/${tenantId}/ai-team/training`);
    return { ok: true, data };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError) {
      if (error.code === "mfa_required") return { ok: false, error: "mfa" };
      if (error.status === 403) return { ok: false, error: "forbidden" };
      if (error.status === 409 && error.code === "ai_undertaking_required") return { ok: false, error: "say_ai_undertaking" }; // the mention cannot go without the written promise
      if (error.status === 409 && error.code === "ai_promise_stale") return { ok: false, error: "say_ai_stale" }; // its words changed since they were shown
      if (error.status === 422) {
        // a refusal of a save that carried Introduce as is most likely that; any other refusal is "not accepted" (nothing was saved)
        return { ok: false, error: change.introduceAs ? "introduce" : change.followUp?.value === "name" ? "follow_up" : "rejected" };
      }
    }
    return { ok: false, error: "down" };
  }
}
