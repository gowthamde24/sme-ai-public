import type { Metadata } from "next";

import { LegalDoc } from "@/components/v2/legal/LegalDoc";
import { SubprocessorList } from "@/components/v2/legal/SubprocessorList";
import { getSiteLang } from "@/i18n/get-lang";
import { subprocessorsCached } from "@/lib/api/dpdp";
import { legalDocument } from "@/lib/legal/documents";
import { legalMetadata } from "@/lib/legal/page-metadata";
import { requestIndexable } from "@/lib/seo/index-rule";

export async function generateMetadata(): Promise<Metadata> {
  return legalMetadata("/privacy", legalDocument("privacy", await getSiteLang()).doc.title, "What personal data is kept, why, who handles it and how to use your rights.", await requestIndexable());
}

/** /privacy (jobs BH, DB): the Privacy Policy, from the data inventory of docs/data-inventory.md, in all four languages (the English text counts, and a translated page says so). A stable address: Meta and Google review it. */
export default async function PrivacyPage() {
  const lang = await getSiteLang();
  // the companies that process data come from the API (job DQ part 2): never typed into the text; a read that fails says so
  const processors = await subprocessorsCached().catch(() => null);
  return <LegalDoc id="privacy" lang={lang} extras={{ share: <SubprocessorList data={processors} lang={lang === "ta" ? "en" : lang} /> }} summaryKeys={["legal.sum.privacy.1", "legal.sum.privacy.2", "legal.sum.privacy.3", "legal.sum.privacy.4"]} />;
}
