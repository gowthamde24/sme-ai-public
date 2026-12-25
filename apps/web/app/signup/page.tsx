import type { Metadata } from "next";
import { authLang } from "@/i18n/auth";
import Link from "next/link";

import { EmailDisclosure } from "@/components/v2/auth/EmailDisclosure";
import { SignupClosed } from "@/components/v2/auth/SignupClosed";
import { OrbMark } from "@/components/v2/app/mark/OrbMark";
import { FacebookF, GoogleG } from "@/components/v2/auth/ProviderIcons";
import { authAlert, authH1, authHint, authLead, authLink, authMain, authSecondary } from "@/components/v2/auth/ui";
import { BRAND_NAME } from "@/design/brand";
import { getLang } from "@/i18n/get-lang";
import { signupT } from "@/i18n/signup";
import { getCurrentPolicies, type CurrentPolicies } from "@/lib/api/policy";
import { WEB_SIGNUP_ERRORS } from "@/lib/api/signup";
import { afterQuery, afterSignIn } from "@/lib/auth/after-sign-in";
import { MIN_PASSWORD } from "@/lib/auth/password-policy";
import { dpdpScreens } from "@/lib/screens/flag";
import { signupOpen } from "@/lib/launch/launch";
import { earlyAccess } from "@/lib/screens/flag";
import { getAuthProviders, listPacks } from "@/lib/api/pack";
import { readTemplates } from "@/lib/lead-desk/source";
import { toPackSummary } from "@/lib/lead-desk/templates";
import { OTHER_TYPE, typeGroups } from "@/lib/packs/other";
import { typeWords } from "@/components/v2/auth/type-words";
import { leadsScreens } from "@/lib/screens/flag";
import { pickSignupPack, signupCards } from "@/lib/packs/signup";
import { readUtm, utmQuery } from "@/lib/site/utm";
import { authCaptcha } from "@/lib/security/auth-captcha";

import { signUp } from "./actions";
import { continueWithProvider } from "./oauth-actions";
import { adMeasurementOffer } from "../ad-measurement-actions";
import { SignupAdTick } from "./ad-tick";
import { SignUpForm } from "./sign-up-form";
import { SignupTypePicker } from "./type-picker";

export async function generateMetadata(): Promise<Metadata> {
  const lang = await authLang();
  return { title: `${lang === "en" ? "Create your account" : signupT(lang)("signup.title")} · ${BRAND_NAME}` }; // (the tab says what the page's own heading says, in the person's language)
}

/** A link inside a sentence (the terms line): inline text, underlined. */
const inlineLink = "font-semibold text-brand-text underline underline-offset-2";

function TermsLine({ text, termsLink, privacyLink }: { text: string; termsLink: string; privacyLink: string }) {
  return (
    <p className={`${authHint} text-center`} lang="en">
      {text.split(/(\{terms\}|\{privacy\})/).map((part, i) =>
        part === "{terms}" ? (
          <Link key={i} href="/terms" target="_blank" rel="noopener" className={inlineLink}>
            {termsLink}
            <span className="sr-only"> (opens in a new tab)</span>
          </Link>
        ) : part === "{privacy}" ? (
          <Link key={i} href="/privacy" target="_blank" rel="noopener" className={inlineLink}>
            {privacyLink}
            <span className="sr-only"> (opens in a new tab)</span>
          </Link>
        ) : (
          part
        ),
      )}
    </p>
  );
}

/**
 * /signup, in two steps and nothing else (job CL, blueprint 3.1):
 *   1. "What kind of business do you run?": ONE searchable list of the kinds of business the API offers (`GET /v1/packs`), grouped (built especially for / Lead Desk / Other); choosing one goes to `/signup?type=<id>`.
 *   2. "Continue with Google / Facebook / e-mail", and the line "By continuing you agree to the Terms and the Privacy Policy". Google and Facebook are drawn only when the server says they are on (`GET /v1/auth/providers`).
 *      The e-mail way asks an address and a password only.
 * The kind of business is read from the address and checked against the cards (an unknown value shows step 1). Then the account goes straight to Today, laid out for the business type.
 * The e-mail way ends on "check your email" for every well-formed request (no account enumeration); its refusals are SIGNUP_ERRORS of lib/api/signup.
 */
export default async function SignupPage({ searchParams }: PageProps<"/signup">) {
  const lang = await getLang();
  const t = signupT(lang);
  if (!(await signupOpen())) return <SignupClosed lang={lang} />; // job DH: closed sign-up shows the note and the early-access address, and asks the API for nothing
  const query = await searchParams;
  // an invited person (from "I have an invitation code"): kept on both steps and on every way in; only the closed list counts
  const after = afterSignIn(Array.isArray(query.next) ? query.next[0] : query.next);
  const signIn = after ? `/login?${afterQuery(after)}` : "/login";
  // the business types and the ways to sign in come from the server (job CK); a server that cannot answer shows one plain sentence instead of an empty page
  const packs = await listPacks().catch(() => null);
  if (packs === null) {
    return (
      <main id="main" className={authMain} lang={lang}>
        <h1 className={authH1}>{t("signup.pack.title")}</h1>
        <p role="alert" className={authAlert}>
          {t("signup.err.unavailable")}
        </p>
        <p className={`${authHint} mt-6`}>
          {t("signup.have")}{" "}
          <Link href={signIn} className={authLink}>
            {t("signup.signin")}
          </Link>
        </p>
      </main>
    );
  }
  // night 4 (Lead Desk): the nine "any business with leads" types are grouped under ONE card; the picker lists them. With the flag off, or no templates, nothing changes.
  const templates = await readTemplates();
  const templateIds = new Set(templates.map((x) => x.packId));
  const known = new Set(packs.map((p) => p.packId));
  // in the test screens the API does not list the made-up nine, so they are added here (the real sign-up refuses them)
  const allPacks = leadsScreens() === "mock" ? [...packs, ...templates.filter((x) => !known.has(x.packId)).map(toPackSummary)] : packs;
  const wantedType = Array.isArray(query.type) ? query.type[0] : query.type;
  // where the person came from (a reel, an ad): the utm_* tags of this address go on to step 2 and with the e-mail sign-up
  const utm = readUtm(new URLSearchParams(Object.entries(query).flatMap(([k, v]) => (typeof v === "string" ? [[k, v]] : Array.isArray(v) && v[0] ? [[k, v[0]]] : []))));
  const carry = [utmQuery(utm), afterQuery(after)].filter(Boolean).join("&");
  const type = pickSignupPack(allPacks, wantedType);
  const cards = signupCards(allPacks, lang);
  if (!type) {
    const groups = typeGroups(cards, templateIds, { deep: t("signup.type.group.deep"), leads: t("signup.type.group.leads"), all: t("signup.type.group.all"), other: t("signup.type.other"), otherTagline: t("signup.type.other.tagline") });
    return (
      <main id="main" className={authMain} lang={lang}>
        <p className="text-sm font-semibold text-muted">{t("signup.step", { n: 1 })}</p>
        <h1 className={authH1}>{t("signup.pack.title")}</h1>
        <p className={authLead}>{t("signup.pack.sub")}</p>
        {earlyAccess() ? <p role="note" data-part="early-access" className="mb-4 rounded-lg border border-line bg-surface-2 px-4 py-3 text-base font-semibold">{t("signup.early")}</p> : null}
        <SignupTypePicker groups={groups} words={typeWords(t)} quick={{ what: t("setup.q.what"), hint: t("setup.q.hint"), picked: t("setup.q.picked"), picks: t("setup.q.picks"), more: t("setup.q.more"), fewer: t("setup.q.fewer") }} next={t("setup.submit")} otherId={allPacks.some((p) => p.packId === OTHER_TYPE) ? OTHER_TYPE : null} carry={carry} />
        <p className={`${authHint} mt-6`}>
          {t("signup.have")}{" "}
          <Link href={signIn} className={authLink}>
            {t("signup.signin")}
          </Link>
        </p>
      </main>
    );
  }

  const chosen = cards.find((c) => c.id === type)!;
  // the versions of the Terms and the Privacy Policy in force, sent with the sign-up so the acceptance is recorded (job CF); if they cannot be read the sign-up still works and the person is asked on the accept page
  // the optional "Tell Meta that I signed up" tick (owner, 14 Dec 2026): offered only when the dataset id is set and the API says it can send the event
  const [policyVersions, providers, adOffer] = await Promise.all([getCurrentPolicies().catch((): CurrentPolicies | null => null), getAuthProviders(), adMeasurementOffer("signup").catch(() => null)]);
  const errors: Record<string, string> = Object.fromEntries(WEB_SIGNUP_ERRORS.map((code) => [code, t(`signup.err.${code}` as "signup.err.invalid", { n: MIN_PASSWORD })]));
  errors.unknown = t("signup.err.unknown");
  const providerFailed = (Array.isArray(query.error) ? query.error[0] : query.error) === "provider";
  return (
    <main id="main" className={authMain} lang={lang}>
      <p className="text-sm font-semibold text-muted">{t("signup.step", { n: 2 })}</p>
      <h1 className={authH1}>{t("signup.title")}</h1>
      {earlyAccess() ? <p role="note" data-part="early-access" className="mb-4 rounded-lg border border-line bg-surface-2 px-4 py-3 text-base font-semibold">{t("signup.early")}</p> : null}
      <div className="mb-4 flex items-center gap-3 rounded-xl border border-line bg-surface-2 p-2">
        <OrbMark px={40} className="size-10" />
        <p className="min-w-0 flex-1 truncate text-base font-semibold" data-chosen-pack={type}>
          {chosen.name}
        </p>
        <Link href={carry ? `/signup?${carry}` : "/signup"} className="inline-flex min-h-11 items-center text-base font-semibold text-brand-text hover:underline">
          {t("signup.pack.change")}
        </Link>
      </div>
      {providerFailed ? (
        <p role="alert" className={authAlert}>
          {t("signup.err.provider")}
        </p>
      ) : null}
      {providers.google || providers.facebook ? (
        <form id="signup-provider-form" action={continueWithProvider} className="flex flex-col">
          <input type="hidden" name="type" value={type} />
          {after ? <input type="hidden" name="next" value={after} /> : null}
          {providers.google ? (
            <button type="submit" name="provider" value="google" className={`${authSecondary} gap-2.5`}>
              <GoogleG />
              {t("signup.google")}
            </button>
          ) : null}
          {providers.facebook ? (
            <button type="submit" name="provider" value="facebook" className={`${authSecondary} gap-2.5`}>
              <FacebookF />
              {t("signup.facebook")}
            </button>
          ) : null}
        </form>
      ) : null}
      <EmailDisclosure label={t("signup.email.cta")}>
        <SignUpForm
          action={signUp}
          businessType={type}
          policyVersions={policyVersions ?? undefined}
          utm={utm}
          next={after ?? undefined}
          captcha={authCaptcha()}
          words={{ email: t("signup.email"), password: t("signup.password"), showPassword: t("signup.password.show"), hidePassword: t("signup.password.hide"), passwordHint: t("signup.password.hint", { n: MIN_PASSWORD }), submit: t("signup.submit"), errors }}
        />
      </EmailDisclosure>
      {dpdpScreens() !== "off" ? (
        <label className="flex items-start gap-3 text-sm" data-part="signup-marketing">
          {/* the separate, UNTICKED box for news and offers (job DQ part 2): nothing depends on it; it belongs to whichever way the person signs in */}
          <input id="signup-marketing" type="checkbox" name="marketing" form="signup-provider-form" className="mt-0.5 size-6 shrink-0 accent-brand-text" />
          <span>{t("signup.marketing")}</span>
        </label>
      ) : null}
      {adOffer ? <SignupAdTick pixelId={adOffer.pixelId} label={t("signup.ads")} /> : null}
      <TermsLine text={t("signup.terms.continue")} termsLink={t("signup.terms.link")} privacyLink={t("signup.privacy.link")} />
      <p className={`${authHint} text-center`}>
        {t("signup.have")}{" "}
        <Link href={signIn} className={authLink}>
          {t("signup.signin")}
        </Link>
      </p>
    </main>
  );
}
