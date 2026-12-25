import type { Metadata } from "next";

import { PageTop } from "@/components/v2/app/parts";
import { GroupPage, ValueRows, type ValueRow } from "@/components/v2/app/settings-groups/SettingsRows";
import { pageMain } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { CALL_LANG_NAMES, type CallLang } from "@/lib/assistant/types";
import { requireUser } from "@/lib/auth/session";
import { connectV2Screens } from "@/lib/screens/flag";

import { groupContext, rowOf } from "../group";

export const metadata: Metadata = { title: `Account and safety · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/**
 * Settings > Account and safety (every member). Rows that say where things stand: two-step sign-in (on or off, with the way to manage or turn it on), what we keep, your data, and the app's language; developers and connected apps behind More
 * (Owner and Admin). Each button opens the page that holds the setting today; the two-step code is still asked wherever a sensitive change needs it.
 */
export default async function AccountGroup({ params }: PageProps<"/app/tenants/[tenantId]/settings/account">) {
  const { tenantId } = await params;
  const { words, admin, base, lang } = await groupContext(tenantId);
  const user = await requireUser();
  const t = (k: string, vars?: Record<string, string>) => (words[k] ?? k).replace(/\{(\w+)\}/g, (_m, n: string) => vars?.[n] ?? "");
  // opened from this card page: the old settings page shows only the asked form, with the way back here (owner, 25 Dec 2026)
  const all = `${base}/settings/all?from=account`;
  const rows: ValueRow[] = [
    { id: "security", label: t("sg.row.security"), value: t(user.hasSecondFactor ? "sg.v.mfa.on" : "sg.v.mfa.off"), action: { label: t(user.hasSecondFactor ? "sg.v.manage" : "sg.v.turnon"), href: "/app/security" } },
    { id: "privacy", label: t("sg.row.privacy"), action: { label: t("sg.v.open"), href: `${all}&section=privacy` } },
    { id: "data", label: t("sg.row.data"), action: { label: t("sg.v.open"), href: `${all}&section=data` } },
    { id: "language", label: t("sg.row.language"), value: CALL_LANG_NAMES[lang as CallLang] ?? lang, action: { label: t("sg.v.change"), href: `${all}&section=language` } },
  ];
  // no "Integrations" row while "Connect your tools" is on (it replaces that page)
  const more = admin ? [rowOf(words, "developers", `${base}/developers`), ...(connectV2Screens() ? [] : [rowOf(words, "integrations", `${base}/integrations`)])] : [];
  return (
    <main className={pageMain} lang={lang}>
      <PageTop title={words["sg.g.account"] ?? "Account and safety"} />
      <GroupPage words={words} promise={words["sg.p.account"] ?? ""} lead={<ValueRows rows={rows} label={t("sg.v.values")} unread={t("sg.v.unread")} />} rows={[]} more={more} />
    </main>
  );
}
