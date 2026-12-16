"use server";

import { revalidatePath } from "next/cache";
import { cookies } from "next/headers";

import { sendSignupAd } from "@/lib/ads/signup-ad-send";
import { submitAccountSetup } from "@/lib/api/account";
import { fetchAccountSetup } from "@/lib/api/account";
import { saveProfile } from "@/lib/api/profile";
import { signupT } from "@/i18n/signup";
import { claimReasonKey, claimTrial, getSignupStatus, readSignupState } from "@/lib/api/signup-open";
import { getCurrentPolicies } from "@/lib/api/policy";
import { requireUser } from "@/lib/auth/session";
import { SIGNUP_MARKETING_COOKIE } from "@/lib/dpdp/cookie";
import { changeMarketing } from "@/lib/dpdp/source";
import { dpdpScreens } from "@/lib/screens/flag";

import type { CompleteSetupInput, CompleteSetupResult } from "@/lib/api/signup";

import { runCompleteSetup } from "./setup-logic";

/**
 * First-login setup (job AD / D2): `completeSetup({ businessType, language })` -> `{ ok: true }` or `{ ok: false, error }`.
 * Makes the account's one business with the person as Owner and saves the name they typed. The logic is in setup-logic.ts.
 */
export async function completeSetup(input: CompleteSetupInput): Promise<CompleteSetupResult> {
  const user = await requireUser();
  // opening sign-up: while it is open nobody gets a business before agreeing to the three texts, and the page showing the step is not enough (review C3, 1 Dec 2026: this action can be called without it). A status that cannot be
  // read counts as not passed. `reload`: /setup then shows the step, or says it could not check. (The phone check only gates the free credit, which the database decides.)
  const signup = await readSignupState(user.accessToken);
  if (signup.kind === "unreadable" || (signup.kind === "status" && signup.status.open && !signup.status.consentDone)) return { ok: false, error: "", reload: true };
  // an account made by e-mail carries the versions it accepted on the sign-up page; one made through Google or Facebook has no form, and the person was shown "By continuing you agree to the Terms and the Privacy Policy" on the sign-up
  // page, so the setup records the versions in force (the database writes the acceptance before it makes the business, job CK). If they cannot be read the business is still made and the accept page asks.
  const policies = user.signupPolicies ?? (await getCurrentPolicies().catch(() => undefined));
  const result = await runCompleteSetup(input, { token: user.accessToken, submit: submitAccountSetup, saveName: (token, tenantId, name) => saveProfile(token, tenantId, { name }), policies });
  if (result.ok) {
    const refused = await claimTrialCredits(user.accessToken);
    await recordSignupMarketing(user.accessToken, user.signupMarketing === true);
    // "Tell Meta that I signed up", ticked on the sign-up form: the same event id as the browser's pixel, once (owner, 14 Dec 2026; never blocks the set-up)
    await sendSignupAd(user.accessToken);
    revalidatePath("/app");
    // the free start was not given for a reason the person can act on: one plain sentence in the language just chosen (the screen shows it with a Continue button); a word we do not know says nothing
    const key = claimReasonKey(refused);
    if (key) return { ok: true, notice: signupT(input.language)(key) };
  }
  return result;
}

/**
 * The person ticked the separate, unticked box for news and offers on the sign-up page (job DQ part 2): by e-mail it is in the account's metadata, through Google or Facebook it is in a cookie of the browser that went there. The first
 * sign-in records it with the API once (the same one call that gives and withdraws consent; "signup", or "google" for Google). A failure changes nothing: the box simply counts as not ticked, which is the safe side. Only while the consent API is on.
 */
async function recordSignupMarketing(token: string, byEmail: boolean): Promise<void> {
  if (dpdpScreens() === "off") return;
  let provider: string | undefined;
  try {
    const jar = await cookies();
    provider = jar.get(SIGNUP_MARKETING_COOKIE)?.value;
    if (provider !== undefined) jar.delete(SIGNUP_MARKETING_COOKIE);
  } catch {
    provider = undefined;
  }
  if (!byEmail && provider !== "google" && provider !== "facebook") return;
  await changeMarketing(token, true, provider === "google" ? "google" : "signup");
}

/**
 * The free credits (C1's trial-claim, once per person): claimed right after the business is made, only while sign-up is open (the status says so). The API answers 200 either way ("granted" or a closed reason); any failure here changes nothing, the business is never held up.
 * Answers the claim's closed reason when it was NOT granted (null when granted, not tried or unreadable). The amount is the database's (₹30 e-mail-only while no phone is required): nothing here names one.
 */
async function claimTrialCredits(token: string): Promise<string | null> {
  try {
    const status = await getSignupStatus(token);
    if (!status || !status.open || status.trialClaimed) return null;
    const setup = await fetchAccountSetup(token);
    if (!setup.tenantId) return null;
    const got = await claimTrial(token, setup.tenantId);
    return got.granted ? null : got.reason;
  } catch {
    return null; // never blocks the set-up
  }
}
