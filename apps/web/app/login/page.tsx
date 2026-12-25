import type { Metadata } from "next";
import Link from "next/link";

import { GoogleG } from "@/components/v2/auth/ProviderIcons";
import { authH1, authHint, authLink, authLead, authMain, authNotice, authSecondary } from "@/components/v2/auth/ui";
import { BRAND_NAME } from "@/design/brand";
import { authLang, formWords, type FormWords } from "@/i18n/auth";
import { getAuthProviders } from "@/lib/api/pack";
import { afterQuery, JOIN_PATH } from "@/lib/auth/after-sign-in";
import { safeRedirectPath } from "@/lib/auth/redirect";
import { signupOpen } from "@/lib/launch/launch";
import { authCaptcha } from "@/lib/security/auth-captcha";
import { turnstileSiteKey } from "@/lib/security/turnstile";

import { signInWithGoogle } from "./google-action";
import { LoginForm } from "./login-form";

export async function generateMetadata(): Promise<Metadata> {
  const lang = await authLang();
  return { title: `${lang === "en" ? "Sign in" : formWords(lang)["form.signin.title"]} · ${BRAND_NAME}` }; // (the tab says what the page's own heading says, in the person's language)
}

const NOTICE_KEYS: Record<string, keyof FormWords> = { link: "form.notice.link", reset: "form.notice.reset", provider: "form.notice.provider", everywhere: "form.notice.everywhere", nosignup: "form.notice.nosignup" };

export default async function LoginPage({ searchParams }: PageProps<"/login">) {
  const params = await searchParams;
  const raw = Array.isArray(params.next) ? params.next[0] : params.next;
  // Validated here for display and again inside the server action; the form field is untrusted.
  const next = safeRedirectPath(raw);
  const joining = next === JOIN_PATH; // an invited person: every way in keeps the purpose
  const notice = Array.isArray(params.notice) ? params.notice[0] : params.notice;
  // Google is drawn only when the server says it is on (`GET /v1/auth/providers`); it signs existing people in, so it does not depend on the sign-up being open
  const [providers, open] = await Promise.all([getAuthProviders(), signupOpen()]);
  const w = formWords(await authLang());

  return (
    <main id="main" className={authMain}>
      <h1 className={authH1}>{w["form.signin.title"]}</h1>
      <p className={authLead} data-part="signin-lead">{w["form.signin.lead"]}</p>
      {joining ? <p role="status" className={authNotice} data-part="invite-next">{w["form.signin.invite.next"]}</p> : null}
      <LoginForm next={next} notice={NOTICE_KEYS[notice ?? ""] ? w[NOTICE_KEYS[notice ?? ""]] : undefined} turnstile={turnstileSiteKey()} always={authCaptcha() !== null} words={{ email: w["form.email"], password: w["form.password"], submit: w["form.signin.submit"], forgot: w["form.forgot"], showPassword: w["form.password.show"], hidePassword: w["form.password.hide"] }} />
      {providers.google ? (
        <form action={signInWithGoogle} className="flex flex-col" data-part="google-sign-in">
          <input type="hidden" name="next" value={next} />
          <button type="submit" className={`${authSecondary} gap-2.5`}>
            <GoogleG />
            {w["form.google"]}
          </button>
        </form>
      ) : null}
      {/* new people: the way to sign up, only while the LAUNCH switch says open (read at request time: it appears the moment the owner presses LAUNCH; planner's stranger walk, 17 Dec 2026) */}
      {open ? (
        <p className={`${authHint} text-center`} data-part="signup-link">
          {w["form.signin.new"]}{" "}
          <Link href={joining ? `/signup?${afterQuery(next)}` : "/signup"} className={authLink}>
            {w["form.signin.create"]}
          </Link>
        </p>
      ) : null}
      {joining ? null : (
        <p className={`${authHint} text-center`} data-part="invite-link">
          <Link href={`/login?${afterQuery(JOIN_PATH)}`} className={authLink}>
            {w["form.signin.invite"]}
          </Link>
        </p>
      )}
      {/* the same line as the sign-up page (job DQ part 2): both links open in a new tab, so nobody loses the form */}
      <p className={`${authHint} text-center`} data-part="terms-line">
        By continuing, you agree to the{" "}
        <Link href="/terms" target="_blank" rel="noopener" className="font-semibold text-brand-text underline underline-offset-2">
          Terms
          <span className="sr-only"> (opens in a new tab)</span>
        </Link>{" "}
        and have read the{" "}
        <Link href="/privacy" target="_blank" rel="noopener" className="font-semibold text-brand-text underline underline-offset-2">
          Privacy notice
          <span className="sr-only"> (opens in a new tab)</span>
        </Link>
        .
      </p>
    </main>
  );
}
