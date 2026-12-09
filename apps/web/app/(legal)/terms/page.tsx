import type { Metadata } from "next";

import { LegalDoc } from "@/components/v2/legal/LegalDoc";
import { getSiteLang } from "@/i18n/get-lang";
import { legalDocument } from "@/lib/legal/documents";
import { legalMetadata } from "@/lib/legal/page-metadata";
import { requestIndexable } from "@/lib/seo/index-rule";

export async function generateMetadata(): Promise<Metadata> {
  return legalMetadata("/terms", legalDocument("terms", await getSiteLang()).doc.title, "The terms for using the service: payment, cancelling, acceptable use and the law that applies.", await requestIndexable());
}

/** /terms (jobs BH, DB): the Terms of Use, with a summary, in the visitor's language (the English text counts). A stable address: Meta and Google review it. */
export default async function TermsPage() {
  return <LegalDoc id="terms" lang={await getSiteLang()} summaryKeys={["legal.sum.terms.1", "legal.sum.terms.4"]} />;
}
