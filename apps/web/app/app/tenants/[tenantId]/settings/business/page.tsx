import type { Metadata } from "next";

import { PageTop } from "@/components/v2/app/parts";
import { GroupPage, ValueRows, type ValueRow } from "@/components/v2/app/settings-groups/SettingsRows";
import { pageMain } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { fetchMembers } from "@/lib/api/orders";
import { getWorkspaceProfile } from "@/lib/api/workspace";
import { requireUser } from "@/lib/auth/session";
import { readPackCached } from "@/lib/packs/read";

import { groupContext, rowOf } from "../group";

export const metadata: Metadata = { title: `Your business · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/** A read that fails is null (the row says "Could not be read just now", never a guess). */
const soft = async <T,>(run: () => Promise<T>): Promise<T | null> => {
  try {
    return await run();
  } catch {
    return null;
  }
};

/**
 * Settings > Your business (every member). Rows that say where things stand, each with one Change that opens the editor that holds the setting today: the business name and town and the kind of business (Owner and Admin), the team (how many
 * people), and the person's own profile (their e-mail). The fields for customers and products are behind More (admins). Nothing changes meaning.
 */
export default async function BusinessGroup({ params }: PageProps<"/app/tenants/[tenantId]/settings/business">) {
  const { tenantId } = await params;
  const { words, admin, base, lang } = await groupContext(tenantId);
  const user = await requireUser();
  const t = (k: string, vars?: Record<string, string>) => (words[k] ?? k).replace(/\{(\w+)\}/g, (_m, n: string) => vars?.[n] ?? "");
  // opened from this card page: the old settings page shows only the asked form, with the way back here (owner, 25 Dec 2026)
  const all = `${base}/settings/all?from=business`;
  const [profile, pack, members] = await Promise.all([
    admin ? soft(() => getWorkspaceProfile(user.accessToken, tenantId)) : Promise.resolve(null),
    admin ? soft(() => readPackCached(user.accessToken, tenantId)) : Promise.resolve(null),
    soft(() => fetchMembers(user.accessToken, tenantId)),
  ]);
  const rows: ValueRow[] = [
    ...(admin
      ? [
          { id: "name", label: t("sg.v.bizname"), value: profile ? (profile.city ? `${profile.name}, ${profile.city}` : profile.name) : null, action: { label: t("sg.v.change"), href: `${all}&section=business` } },
          { id: "type", label: t("sg.v.biztype"), value: pack ? ((pack.names as Record<string, string>)[lang] ?? pack.names.en) : null, action: { label: t("sg.v.change"), href: all } },
        ]
      : []),
    { id: "team", label: t("sg.v.team"), value: members ? t(members.length === 1 ? "sg.v.team.one" : "sg.v.team.many", { n: String(members.length) }) : null, action: { label: t("sg.v.open"), href: `${all}&section=members` } },
    { id: "me", label: t("sg.v.me"), value: user.email ?? null, action: { label: t("sg.v.change"), href: `${all}&section=profile` } },
  ];
  // the opening hours are the Visits hours (they decide when visits can be booked); the address, GST number and logo are on the full Settings page with no section (`?section=business` has none of them: app audit 22 Dec, item 1)
  const more = admin ? [...(pack?.modules.includes("visits") ? [rowOf(words, "hours", `${base}/visits?view=hours`)] : []), rowOf(words, "shop", all), rowOf(words, "fields", `${all}&section=fields`)] : [];
  return (
    <main className={pageMain} lang={lang}>
      <PageTop title={words["sg.g.business"] ?? "Your business"} />
      <GroupPage words={words} promise={words["sg.p.business"] ?? ""} lead={<ValueRows rows={rows} label={t("sg.v.values")} unread={t("sg.v.unread")} />} rows={[]} more={more} />
    </main>
  );
}
