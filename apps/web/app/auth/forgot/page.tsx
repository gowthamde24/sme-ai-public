import type { Metadata } from "next";
import Link from "next/link";

import { authH1, authLead, authLink, authMain, authParagraph } from "@/components/v2/auth/ui";

import { authCaptcha } from "@/lib/security/auth-captcha";

import { ForgotForm } from "./forgot-form";
import { BRAND_NAME } from "@/design/brand";
import { authLang, formWords } from "@/i18n/auth";

export async function generateMetadata(): Promise<Metadata> {
  const lang = await authLang();
  return { title: `${lang === "en" ? "Reset your password" : formWords(lang)["form.forgot.title"]} · ${BRAND_NAME}` }; // (the tab says what the page's own heading says, in the person's language)
}

export default async function ForgotPage() {
  const w = formWords(await authLang());
  return (
    <main id="main" className={authMain}>
      <h1 className={authH1}>{w["form.forgot.title"]}</h1>
      <p className={authLead}>{w["form.forgot.lead"]}</p>
      <ForgotForm words={{ email: w["form.email"], send: w["form.forgot.send"], sending: w["form.forgot.sending"] }} captcha={authCaptcha()} />
      <p className={authParagraph}>
        <Link href="/login" className={authLink}>{w["form.forgot.back"]}</Link>
      </p>
    </main>
  );
}
