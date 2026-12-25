import { appDict, appT, type AppKey } from "@/i18n/app";
import type { Lang } from "@/i18n/lang";

import { withModuleT } from "@/lib/packs/module-words";
import type { WorkspacePack } from "@/lib/packs/types";

import { HelpTip } from "./HelpTip";
import { TIP_LINES, TIP_SCREENS, type TipScreen } from "./guides";

/**
 * The "?" tip of one screen, with its words resolved on the server in the person's language (job BT). `base` is the workspace path (/app/tenants/<id>). Draw it right under the screen's heading.
 * The three lines of a screen about what was sent or blocked (the Outbox) are English in every language, like their guide.
 */
/** The screens of design system v6 that offer the support chat on WhatsApp from their "?". */
const WITH_SUPPORT: readonly TipScreen[] = ["myassistant", "calls", "chats", "leads", "campaigns", "reports", "billing", "phone", "today", "catalogue", "settings"];
export function helpTipFor(lang: Lang, base: string, screen: TipScreen, support = false, /** the words of this business type, where a tip has them (`help.tip.catalogue.1@photo_items`) */ pack: Pick<WorkspacePack, "modules"> | null = null) {
  const t = withModuleT(appT(lang), pack, appDict(lang));
  const guide = TIP_SCREENS[screen];
  const lines = Array.from({ length: TIP_LINES }, (_, i) => t(`help.tip.${screen}.${i + 1}` as AppKey));
  return (
    <HelpTip
      screen={screen}
      label={t("help.tip.label")}
      lines={lines}
      closeLabel={t("help.tip.close")}
      {...(guide ? { moreHref: `${base}/help/${guide}`, moreLabel: t("help.tip.more") } : {})}
      {...(support && WITH_SUPPORT.includes(screen) ? { supportHref: `/app/support/whatsapp?page=${screen}`, supportLabel: t("help.tip.whatsapp") } : {})}
    />
  );
}
