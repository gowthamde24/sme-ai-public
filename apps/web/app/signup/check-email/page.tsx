import type { Metadata } from "next";
import { authLang } from "@/i18n/auth";
import { cookies } from "next/headers";
import Link from "next/link";

import { authH1, authLead, authLink, authMain, authParagraph } from "@/components/v2/auth/ui";
import { getLang } from "@/i18n/get-lang";
import { signupT } from "@/i18n/signup";
import { BRAND_NAME } from "@/design/brand";
import { readEmailDelivery } from "@/lib/api/signup-delivery";
import { maskedAddress, openSignupMail, SIGNUP_MAIL_COOKIE } from "@/lib/auth/signup-mail";
import { signupBouncesScreens } from "@/lib/screens/flag";

import { authCaptcha } from "@/lib/security/auth-captcha";

import { resendConfirmationAction } from "./actions";
import { ResendButton } from "./resend";

export async function generateMetadata(): Promise<Metadata> {
  const lang = await authLang();
  return { title: `${lang === "en" ? "Check your email" : signupT(lang)("checkemail.title")} · ${BRAND_NAME}` }; // (the tab says what the page's own heading says, in the person's language)
}

/**
 * Shown after a sign-up: the link was sent to the address given. Without SIGNUP_BOUNCES_SCREENS it names no address (it is not in the URL) and promises nothing but what the link does. With it (C1's signup-bounces.md) and this browser's own
 * short-lived cookie: the address as its first letter and domain, "Send it again", whether the mail bounced or is late (read from C1's public route; unknown says nothing), and "Use a different e-mail" (sign up again: the unconfirmed one expires).
 */
export default async function CheckEmailPage() {
  const lang = await getLang();
  const t = signupT(lang);
  const email = signupBouncesScreens() === "on" ? openSignupMail((await cookies()).get(SIGNUP_MAIL_COOKIE)?.value) : null;
  const delivery = email ? await readEmailDelivery(email) : "unknown";
  const failed = delivery === "bounced" || delivery === "blocked";
  return (
    <main id="main" className={authMain} lang={lang}>
      <h1 className={authH1}>{t("checkemail.title")}</h1>
      <p className={authLead}>{t(failed ? "checkemail.body.bounced" : "checkemail.body")}</p>
      {email ? (
        <p data-part="sent-to" className={authParagraph}>
          {t("checkemail.sentto", { address: maskedAddress(email) })}
        </p>
      ) : null}
      {failed ? (
        <p role="alert" data-part="bounced" className={authParagraph}>
          {t("checkemail.bounced")}
        </p>
      ) : delivery === "delayed" ? (
        <p data-part="delayed" className={authParagraph}>
          {t("checkemail.delayed")}
        </p>
      ) : (
        <p className={authParagraph}>{t("checkemail.nothing")}</p>
      )}
      {email ? (
        <div className="mt-4 flex flex-col gap-3">
          {failed ? null : <ResendButton words={{ again: t("checkemail.again"), sent: t("checkemail.again.sent"), wait: t("checkemail.again.wait"), fail: t("checkemail.again.fail"), check: t("checkemail.again.check") }} resend={resendConfirmationAction} captcha={authCaptcha()} />}
          <Link href="/signup" data-part="different" className={authLink}>
            {t("checkemail.different")}
          </Link>
        </div>
      ) : null}
      <p className={authParagraph}>
        <Link href="/login" className={authLink}>
          {t("checkemail.back")}
        </Link>
      </p>
    </main>
  );
}
