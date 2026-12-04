"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { ApiAuthError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { requireUser } from "@/lib/auth/session";
import type { Preview } from "@/lib/opening-line/types";
import type { OptionsPreview } from "@/lib/voice-picker/options";
import { hearActive, hearWithOptions, saveVoiceChoice, saveVoiceGender, saveVoiceWithOptions, toneExample, type OptionsError, type SaveError } from "@/lib/voice-picker/source";

/** The voice picker's one move: the Owner or an Admin chooses the voice of a language (`null` = back to the default). The workspace is the one the page bound the action to; the language and the voice id are checked again in lib/voice-picker/source.ts. */
export type VoiceChoiceResult = { ok: true } | { ok: false; error: SaveError };

/** Only the Owner or an Admin of the workspace the page bound the action to may change the voice. */
async function gate(tenantId: string): Promise<{ ok: true; token: string } | { ok: false; error: SaveError }> {
  const user = await requireUser();
  if (!isCanonicalUuid(tenantId)) return { ok: false, error: "forbidden" };
  try {
    const tenant = await fetchTenant(user.accessToken, tenantId);
    if (tenant.role !== "owner" && tenant.role !== "admin") return { ok: false, error: "forbidden" };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    return { ok: false, error: "down" };
  }
  return { ok: true, token: user.accessToken };
}

export async function chooseVoiceAction(tenantId: string, language: unknown, voiceId: unknown): Promise<VoiceChoiceResult> {
  const g = await gate(tenantId);
  if (!g.ok) return g;
  const out = await saveVoiceChoice({ token: g.token, tenantId }, language, voiceId);
  if (out.ok) revalidatePath(`/app/tenants/${tenantId}/settings`);
  return out.ok ? { ok: true } : out;
}

/** Female or Male, for the whole workspace. */
export async function chooseVoiceGenderAction(tenantId: string, gender: unknown): Promise<VoiceChoiceResult> {
  const g = await gate(tenantId);
  if (!g.ok) return g;
  const out = await saveVoiceGender({ token: g.token, tenantId }, gender);
  if (out.ok) revalidatePath(`/app/tenants/${tenantId}/settings`);
  return out.ok ? { ok: true } : out;
}

/**
 * The voice card's live "Hear it" (a listed voice speaks the saved greeting, in the tone on the screen; spends characters, so only on a press): the Owner or an Admin. `rate` = too many in a minute or the day's allowance is used.
 */
export type HearResult = { ok: true; preview: Preview } | { ok: false; error: SaveError | "rate" | "unknown_voice" };
export async function hearVoiceAction(tenantId: string, language: unknown, voiceId?: unknown, tone?: unknown): Promise<HearResult> {
  const g = await gate(tenantId);
  if (!g.ok) return g;
  const out = await hearActive({ token: g.token, tenantId }, language, voiceId ?? null, tone ?? null);
  return out.ok ? { ok: true, preview: out.data } : out;
}

/** The example line under the three tones, in the voice language and tone chosen (text only, free): null = use the screen's own sentence. */
export async function toneExampleAction(tenantId: string, language: unknown, tone: unknown): Promise<string | null> {
  const g = await gate(tenantId);
  if (!g.ok) return null;
  return toneExample({ token: g.token, tenantId }, language, tone);
}

/**
 * The Adjust panel's ONE "Hear it": a short sample of the real call with ALL the chosen options together (spends provider credits, so only on a press). The Owner or an Admin.
 * The answer carries the audio (about 15 to 25 s, one file) and the lines of the sample; the page plays it from a blob and never keeps it.
 */
export type HearOptionsResult = { ok: true; preview: OptionsPreview } | { ok: false; error: OptionsError };
export async function hearOptionsAction(tenantId: string, language: unknown, voiceId: unknown, options: unknown): Promise<HearOptionsResult> {
  const g = await gate(tenantId);
  if (!g.ok) return g;
  const out = await hearWithOptions({ token: g.token, tenantId }, language, voiceId, options);
  return out.ok ? { ok: true, preview: out.data } : out;
}

/** "Use this voice" with exactly the options that were heard (`heard` = the preview id of the last Hear it). */
export async function useVoiceOptionsAction(tenantId: string, language: unknown, voiceId: unknown, options: unknown, heard: unknown): Promise<VoiceChoiceResult | { ok: false; error: OptionsError }> {
  const g = await gate(tenantId);
  if (!g.ok) return g;
  const out = await saveVoiceWithOptions({ token: g.token, tenantId }, language, voiceId, options, heard);
  if (out.ok) revalidatePath(`/app/tenants/${tenantId}/my-assistant`);
  if (out.ok) revalidatePath(`/app/tenants/${tenantId}/settings`);
  return out.ok ? { ok: true } : out;
}
