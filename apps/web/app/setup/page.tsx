import type { Metadata } from "next";
import { authLang } from "@/i18n/auth";
import Link from "next/link";
import { redirect } from "next/navigation";

import { authAlert, authH1, authLead, authLink, authMain, authSubmit } from "@/components/v2/auth/ui";
import { getLang } from "@/i18n/get-lang";
import { signupT } from "@/i18n/signup";
import { ApiAuthError } from "@/lib/api/client";
import { fetchAccountSetup, type AccountSetup } from "@/lib/api/account";
import { readSignupState } from "@/lib/api/signup-open";
import { SignupSteps } from "@/components/v2/auth/SignupSteps";
import { JOIN_PATH } from "@/lib/auth/after-sign-in";
import { requireUser } from "@/lib/auth/session";
import { listPacks } from "@/lib/api/pack";
import { parseSignupPack, pickSignupPack, signupCards, SIGNUP_PACK_COOKIE } from "@/lib/packs/signup";
import { readTemplates } from "@/lib/lead-desk/source";
import { OTHER_TYPE, typeGroups } from "@/lib/packs/other";
import { typeWords } from "@/components/v2/auth/type-words";
import { cookies } from "next/headers";


import { completeSetup } from "../app/setup/actions";
import { acceptConsentAction, startPhoneAction, verifyPhoneAction } from "./signup-actions";
import { SetupForm } from "./setup-form";
import { BRAND_NAME } from "@/design/brand";
import { formatRupeesShort } from "@/lib/money";

/** The cookie the browser kept while it was away at Google or Facebook; nothing outside a request. */
async function packCookie(): Promise<string | undefined> {
  try {
    return (await cookies()).get(SIGNUP_PACK_COOKIE)?.value;
  } catch {
    return undefined;
  }
}

export async function generateMetadata(): Promise<Metadata> {
  const lang = await authLang();
  return { title: `${lang === "en" ? "Set up your business" : signupT(lang)("setup.title")} · ${BRAND_NAME}` }; // (the tab says what the page's own heading says, in the person's language)
}
// A person's own screen: never statically rendered or cached.
export const dynamic = "force-dynamic";

/**
 * /setup: the first-login set-up, in the look of the sign-in screens: the kind of business (one searchable list, with "Other"), its name and the language, then Today. Nothing else is required. `/app` sends a confirmed account with no business here
 * (`fetchAccountSetup` says `needed`). The form calls the server action `completeSetup` (../app/setup/actions, Job AD), which makes the account's one business and saves the name typed here.
 * Anyone it has nothing to do for (the business exists, or an invited person) is sent on to `/app`; if the state cannot be read the form is still shown (the action decides, again). A person
 * with no session is sent to sign in (requireUser).
 */
export default async function SetupPage() {
  const user = await requireUser();
  let state: AccountSetup["state"] | null = null;
  try {
    state = (await fetchAccountSetup(user.accessToken)).state;
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    // the state could not be read: show the form; completing it is checked again by the database
  }
  if (state !== null && state !== "needed") redirect("/app");
  const lang = await getLang();
  const t = signupT(lang);
  // an invited employee has no business to set up: the way to the code, whatever this screen shows (25 Dec 2026: they were pushed into making a shop of their own)
  const invited = (
    <p className="mt-4" data-part="invite-link">
      <Link href={JOIN_PATH} prefetch={false} className={authLink}>
        {t("setup.invite")}
      </Link>
    </p>
  );
  // opening sign-up (C1's docs/contracts/signup.md): while the API has it on, the next missing check (terms, privacy and acceptable use, then the phone code) comes before the business is made. Closed (the API says so) = the set-up as
  // it was. Unreadable = we do not know whether the checks are needed: no form, only "try again" (review C3, 1 Dec 2026; `completeSetup` checks the consent again)
  const signup = await readSignupState(user.accessToken);
  if (signup.kind === "unreadable")
    return (
      <main id="main" className={authMain} lang={lang}>
        <h1 className={authH1}>{t("su.title")}</h1>
        <p role="alert" className={authAlert} data-part="signup-unreadable">
          {t("su.err.unavailable")}
        </p>
        <p>
          <Link href="/setup" prefetch={false} className={`${authSubmit} inline-flex items-center justify-center`}>
            {t("su.retry")}
          </Link>
        </p>
        {invited}
      </main>
    );
  const status = signup.kind === "status" ? signup.status : null;
  // phone_required false (the launch: e-mail-only free start, no SMS sender) = NEVER the phone screen; only the three ticks come before the business
  const pending = status && status.open ? (!status.consentDone ? "consent" : !status.phoneVerified && status.phoneRequired ? "phone" : null) : null;
  if (status && pending) {
    const words: Record<string, string> = {};
    for (const k of ["su.terms", "su.privacy", "su.aup", "su.read.terms", "su.read.privacy", "su.read.aup", "su.agree", "su.phone.l", "su.phone.h", "su.phone.send", "su.code.sent", "su.code.l", "su.code.verify", "su.code.resend", "su.err.signup_closed", "su.err.email_unconfirmed", "su.err.email_not_allowed", "su.err.rate_limited", "su.err.phone_taken", "su.err.phone_code_unavailable", "su.err.validation_error", "su.err.code_wrong", "su.err.code_expired", "su.err.code_missing", "su.err.code_locked", "su.err.version_outdated", "su.err.unavailable"] as const) words[k] = t(k);
    return (
      <main id="main" className={authMain} lang={lang}>
        <h1 className={authH1}>{t("su.title")}</h1>
        <p className={authLead}>{t(status && !status.phoneRequired ? "su.sub.nophone" : "su.sub")}</p>
        <SignupSteps words={words} step={pending} versions={{ terms: status.termsVersion, privacy: status.privacyVersion, aup: status.aupVersion }} links={{ terms: "/terms", privacy: "/privacy", aup: "/acceptable-use/policy" }} actions={{ consent: acceptConsentAction, start: startPhoneAction, verify: verifyPhoneAction }} />
        {invited}
      </main>
    );
  }
  const free = status && status.open && !status.trialClaimed && status.freeStartPaise !== null && status.freeStartPaise > 0 ? status.freeStartPaise : null;
  // the kind of business chosen on the first sign-up step (job CL): in the account's metadata (e-mail way) or the cookie of the browser that went to Google or Facebook; checked against what `GET /v1/packs` offers (and again by the database)
  const packs = await listPacks().catch(() => []);
  const templates = await readTemplates();
  const remembered = user.signupPack ?? (await packCookie());
  const chosen = packs.length > 0 ? pickSignupPack(packs, remembered) : parseSignupPack(remembered);
  const groups = typeGroups(signupCards(packs, lang), new Set(templates.map((x) => x.packId)), { deep: t("signup.type.group.deep"), leads: t("signup.type.group.leads"), all: t("signup.type.group.all"), other: t("signup.type.other"), otherTagline: t("signup.type.other.tagline") });
  return (
    <main id="main" className={authMain} lang={lang}>
      <h1 className={authH1}>{t("setup.title")}</h1>
      {/* "Two questions" is true only when the kind of business is asked here; when sign-up knows it, one question is left */}
      <p className={authLead}>{t(chosen !== null && groups.some((g) => g.options.some((o) => o.id === chosen)) ? "setup.sub.one" : "setup.sub")}</p>
      {/* the free start THIS person would get (C1's status.free_start_paise: ₹30 e-mail-only at launch), never the pricing catalogue's phone-checked amount; none while it is unknown or already claimed */}
      {free !== null ? (
        <p className={authLead} data-part="setup-free-start">
          {t("setup.free", { amount: formatRupeesShort(free) })}
        </p>
      ) : null}
      <SetupForm
        action={completeSetup}
        lang={lang}
        groups={groups}
        remembered={chosen}
        otherId={packs.some((p) => p.packId === OTHER_TYPE) ? OTHER_TYPE : null}
        words={{ made: t("setup.made"), type: typeWords(t), known: t("setup.type.known"), change: t("setup.type.change"), name: t("setup.name.label"), nameHelp: t("setup.name.help"), language: t("setup.language"), submit: t("setup.submit"), error: t("setup.err.unknown"), quick: { what: t("setup.q.what"), hint: t("setup.q.hint"), picked: t("setup.q.picked"), picks: t("setup.q.picks"), more: t("setup.q.more"), fewer: t("setup.q.fewer") } }}
      />
      {invited}
    </main>
  );
}
