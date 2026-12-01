"use server";

import { getSignupStatus, recordConsent, startPhone, verifyPhone, type Step } from "@/lib/api/signup-open";
import { requireUser } from "@/lib/auth/session";

/** The steps of opening sign-up (C1's docs/contracts/signup.md), as server actions: the three ticks (terms, privacy, acceptable use; with the versions IN FORCE, read here, never the browser's), the phone code and its check. Each answer is a closed word the screen draws in plain language. */
/** All three are recorded: the API counts the step as done, and grants the free credit, only with all of them (C1's docs/contracts/signup.md). */
export async function acceptConsentAction(ticks: { terms: unknown; privacy: unknown; aup: unknown }): Promise<Step> {
  const user = await requireUser();
  if (ticks.terms !== true || ticks.privacy !== true || ticks.aup !== true) return { ok: false, reason: "validation_error" };
  const status = await getSignupStatus(user.accessToken);
  if (!status) return { ok: false, reason: "signup_closed" };
  const a = await recordConsent(user.accessToken, "terms", status.termsVersion);
  if (!a.ok) return a;
  const b = await recordConsent(user.accessToken, "privacy", status.privacyVersion);
  if (!b.ok) return b;
  return recordConsent(user.accessToken, "aup", status.aupVersion);
}
export async function startPhoneAction(phone: unknown): Promise<Step> {
  const user = await requireUser();
  if (typeof phone !== "string" || phone.trim().length < 8 || phone.length > 20 || !/^[+\d][\d\s-]*$/.test(phone.trim())) return { ok: false, reason: "validation_error" };
  return startPhone(user.accessToken, phone.trim());
}
export async function verifyPhoneAction(code: unknown): Promise<Step> {
  const user = await requireUser();
  if (typeof code !== "string" || !/^\d{6}$/.test(code.trim())) return { ok: false, reason: "code_wrong" };
  return verifyPhone(user.accessToken, code.trim());
}
