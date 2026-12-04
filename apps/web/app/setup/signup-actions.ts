"use server";

import { isPolicyVersion, recordConsent, startPhone, verifyPhone, type Step } from "@/lib/api/signup-open";
import { requireUser } from "@/lib/auth/session";

/** The steps of opening sign-up (C1's docs/contracts/signup.md), as server actions: the three ticks (terms, privacy, acceptable use), the phone code and its check. Each answer is a closed word the screen draws in plain language. */
/**
 * What is recorded is the versions the person was SHOWN beside the boxes (review C2, 1 Dec 2026: reading "the versions in force" here could record agreement to a text published after the page was drawn). The browser's word is
 * safe: the API and the database accept only the versions in force, so an old one is refused (`version_outdated`) and the page is drawn again. All three are recorded: the API counts the step as done only with all of them.
 */
export async function acceptConsentAction(ticks: { terms: unknown; privacy: unknown; aup: unknown }, shown: { terms: unknown; privacy: unknown; aup: unknown }): Promise<Step> {
  const user = await requireUser();
  if (ticks.terms !== true || ticks.privacy !== true || ticks.aup !== true) return { ok: false, reason: "validation_error" };
  const { terms, privacy, aup } = shown ?? {};
  if (!isPolicyVersion(terms) || !isPolicyVersion(privacy) || !isPolicyVersion(aup)) return { ok: false, reason: "validation_error" };
  const a = await recordConsent(user.accessToken, "terms", terms);
  if (!a.ok) return a;
  const b = await recordConsent(user.accessToken, "privacy", privacy);
  if (!b.ok) return b;
  return recordConsent(user.accessToken, "aup", aup);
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
