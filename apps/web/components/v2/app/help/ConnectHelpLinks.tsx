import Link from "next/link";

import { appT } from "@/i18n/app";
import type { Lang } from "@/i18n/lang";

/**
 * "How to connect: Connect your WhatsApp number · Leads from Facebook and Instagram ads" under the Connectors heading (16 Dec 2026): plain server markup (no script) pointing at the two Help guides. SERVER ONLY (the dictionary).
 */
export function ConnectHelpLinks({ lang, base }: { lang: Lang; base: string }) {
  const t = appT(lang);
  const link = "font-semibold text-brand-text hover:underline";
  return (
    <p className="mt-2 text-base text-muted" data-part="connect-help">
      {t("help.howto")}{" "}
      <Link href={`${base}/help/whatsapp`} className={link} prefetch={false}>
        {t("help.guide.whatsapp.t")}
      </Link>
      {" · "}
      <Link href={`${base}/help/meta-ads`} className={link} prefetch={false}>
        {t("help.guide.meta-ads.t")}
      </Link>
    </p>
  );
}
