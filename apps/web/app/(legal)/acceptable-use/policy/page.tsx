import type { Metadata } from "next";

import { LegalDoc } from "@/components/v2/legal/LegalDoc";
import { getSiteLang } from "@/i18n/get-lang";
import { legalMetadata } from "@/lib/legal/page-metadata";
import { requestIndexable } from "@/lib/seo/index-rule";

export async function generateMetadata(): Promise<Metadata> {
  return legalMetadata("/acceptable-use/policy", "Acceptable Use Policy", "What a business may and may not do when it calls or messages people with the service.", await requestIndexable());
}

/** /acceptable-use/policy: the full Acceptable Use Policy (approved by the owner, 30 Nov 2026). English, like the Terms it is part of; the short page in the visitor's language is /acceptable-use. */
export default async function AcceptableUsePolicyPage() {
  return <LegalDoc id="aup" lang={await getSiteLang()} />;
}
