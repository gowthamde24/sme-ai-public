import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { getAwayReply, putAwayReply } from "@/lib/api/away-reply";
import { readJar, writeJar } from "@/lib/mock/jar";
import { awayReplyScreens } from "@/lib/screens/flag";

import { cleanInput, type AwayReply, type AwayReplyError } from "./types";

/**
 * Where the "assistant is away" message is read and changed. `mock` = the switch in ONE small cookie (made-up counts, built-in sentences that stand for the API's; the words typed are not kept), `1` = C1's API,
 * off = the part is not there. Every refusal is a closed word the screen has a sentence for. SERVER ONLY; the Owner's role is checked by the caller.
 */
export type Ctx = { token: string; tenantId: string };
export type Read = { mode: "off" } | { mode: "unavailable" } | { mode: "ok"; data: AwayReply };
export type Change = { ok: true; data: AwayReply } | { ok: false; error: AwayReplyError };
export const MOCK_COOKIE = "sme_awayreply_mock";
const DEFAULTS = {
  en: "Thank you for writing. We are away right now and will reply as soon as we are back.",
  te: "మెసేజ్ చేసినందుకు ధన్యవాదాలు. ప్రస్తుతం మేము అందుబాటులో లేము, వచ్చిన వెంటనే మీకు రిప్లై ఇస్తాం.",
  hi: "संदेश के लिए धन्यवाद। अभी हम उपलब्ध नहीं हैं, लौटते ही आपको जवाब देंगे।",
  kn: "ಸಂದೇಶ ಕಳುಹಿಸಿದ್ದಕ್ಕೆ ಧನ್ಯವಾದಗಳು. ಈಗ ನಾವು ಲಭ್ಯರಿಲ್ಲ, ಬಂದ ಕೂಡಲೇ ನಿಮಗೆ ಉತ್ತರಿಸುತ್ತೇವೆ.",
};
const mockState = (enabled: boolean, texts: AwayReply["texts"] = {}): AwayReply => ({ enabled, texts, defaults: DEFAULTS, changedAt: null, sentToday: enabled ? 3 : 0, dailyLimit: 200 });

export async function readAwayReply(ctx: Ctx): Promise<Read> {
  const mode = awayReplyScreens();
  if (mode === "off") return { mode: "off" };
  if (mode === "mock") return { mode: "ok", data: mockState(await readJar(MOCK_COOKIE, (v) => (typeof v === "object" && v !== null && (v as { on?: unknown }).on === true ? true : null), false)) };
  try {
    return { mode: "ok", data: await getAwayReply(ctx.token, ctx.tenantId) };
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return { mode: "unavailable" };
  }
}

export async function changeAwayReply(ctx: Ctx, input: unknown): Promise<Change> {
  const clean = cleanInput(input);
  if (clean === null) return { ok: false, error: "invalid" };
  const mode = awayReplyScreens();
  if (mode === "off") return { ok: false, error: "not_available" };
  if (mode === "mock") {
    await writeJar(MOCK_COOKIE, { on: clean.enabled });
    return { ok: true, data: mockState(clean.enabled, clean.texts) };
  }
  try {
    return { ok: true, data: await putAwayReply(ctx.token, ctx.tenantId, clean) };
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    if (error instanceof ApiRequestError) {
      if (error.code === "mfa_required") return { ok: false, error: "mfa" };
      if (error.code === "away_reply_unavailable" || error.status === 503) return { ok: false, error: "not_available" };
      if (error.status === 403) return { ok: false, error: "forbidden" };
      if (error.status === 422) return { ok: false, error: "invalid" };
    }
    return { ok: false, error: "down" };
  }
}
