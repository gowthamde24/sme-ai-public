import { notFound, redirect } from "next/navigation";
import Link from "next/link";
import type { Metadata } from "next";

import { PageTop } from "@/components/v2/app/parts";
import { SettingsRows, type SettingsRow } from "@/components/v2/app/settings-groups/SettingsRows";
import { pageMain, link } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { isCanonicalUuid } from "@/lib/api/crm";
import { earlyAccess } from "@/lib/screens/flag";

import { groupContext } from "./group";

export const metadata: Metadata = { title: `Settings · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/**
 * /app/tenants/[tenantId]/settings (owner, 2 Dec 2026: "I want the settings section very simple"): FIVE rows, one for each group: Your business, Your assistant, Calls and messages, Money, Account and safety. Each opens its own page
 * (Money is Billing). Nothing is lost: an old address (`?section=...`) goes on to /settings/all, which still holds every old section until each group page has taken its parts over. A plain page: no client code.
 */
export default async function SettingsHome({ params, searchParams }: PageProps<"/app/tenants/[tenantId]/settings">) {
  const { tenantId } = await params;
  if (!isCanonicalUuid(tenantId)) notFound();
  const query = await searchParams;
  const old = new URLSearchParams();
  for (const [k, v] of Object.entries(query)) for (const x of Array.isArray(v) ? v : v === undefined ? [] : [v]) old.append(k, x);
  if (old.has("section")) redirect(`/app/tenants/${tenantId}/settings/all?${old.toString()}`);
  const { words, admin, base } = await groupContext(tenantId);
  const row = (id: string, href: string): SettingsRow => ({ id, title: words[`sg.g.${id}`] ?? id, line: words[`sg.g.${id}.d`] ?? "", href });
  const rows = [
    row("business", `${base}/settings/business`),
    ...(admin ? [row("assistant", `${base}/settings/assistant`), row("calls", `${base}/settings/calls`), ...(earlyAccess() ? [] : [row("money", `${base}/settings/money`)])] : []),
    row("account", `${base}/settings/account`),
  ];
  return (
    <main className={pageMain}>
      <PageTop title={words["sg.rows"] ?? "Settings"} sub={words["sg.home.sub"]} />
      <div className="mt-4 flex max-w-3xl flex-col gap-4" data-part="settings-home">
        <SettingsRows rows={rows} label={words["sg.rows"] ?? "Settings"} />
        <p className="m-0">
          <Link href={`${base}/settings/all`} className={link} data-part="settings-all">
            {words["sg.all"]}
          </Link>
          <span className="block text-sm text-muted">{words["sg.all.d"]}</span>
        </p>
      </div>
    </main>
  );
}
