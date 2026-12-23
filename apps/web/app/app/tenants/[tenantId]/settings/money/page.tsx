import { notFound } from "next/navigation";
import type { Metadata } from "next";

import { PageTop } from "@/components/v2/app/parts";
import { GroupPage, ValueRows, type ValueRow } from "@/components/v2/app/settings-groups/SettingsRows";
import { pageMain } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { requireUser } from "@/lib/auth/session";
import { readBillingBalance } from "@/lib/billing-v6/source";
import { earlyAccess } from "@/lib/screens/flag";

import { groupContext, rowOf } from "../group";

export const metadata: Metadata = { title: `Money · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/**
 * Settings > Money (Owner and Admin): where the balance stands (in rupees and in minutes of calls), the plan, the statement and the billing details; invoices, Check my payments and the whole Credits and billing page behind More.
 * Each button opens the Billing page at the tab that holds it (nothing here changes money). While the free early access is on there is nothing to pay, so the page is not there.
 */
export default async function MoneyGroup({ params }: PageProps<"/app/tenants/[tenantId]/settings/money">) {
  const { tenantId } = await params;
  const { words, admin, base } = await groupContext(tenantId);
  if (!admin || earlyAccess()) notFound();
  const user = await requireUser();
  const balance = await readBillingBalance(user.accessToken, tenantId).catch(() => null);
  const t = (k: string, vars?: Record<string, string>) => (words[k] ?? k).replace(/\{(\w+)\}/g, (_m, n: string) => vars?.[n] ?? "");
  const bill = `${base}/billing`;
  const rows: ValueRow[] = [
    {
      id: "balance",
      label: t("sg.v.balance"),
      value: balance ? (balance.minutesEstimate !== null ? t("sg.v.balance.value", { amount: balance.text, minutes: String(balance.minutesEstimate) }) : balance.text) : null,
      mark: balance?.low ? { kind: "low", text: t("sg.v.low") } : null,
      // a free shop (the API's `exempt: true`) is never asked to add credits (review of #1713)
      action: balance?.exempt === true ? undefined : { label: t("sg.v.addcredits"), href: bill },
    },
    { id: "plan", label: t("sg.v.plan"), value: balance ? (balance.planName ?? t("sg.v.plan.none")) : null, action: { label: t("sg.v.change"), href: bill } },
    { id: "statement", label: t("sg.v.statement"), action: { label: t("sg.v.open"), href: `${bill}?tab=statement` } },
    { id: "details", label: t("sg.v.details"), action: { label: t("sg.v.change"), href: `${bill}?tab=details` } },
  ];
  const more = [rowOf(words, "invoices", `${bill}?tab=statement`), rowOf(words, "checkpay", `${bill}?tab=statement`), rowOf(words, "billing", bill)];
  return (
    <main className={pageMain}>
      <PageTop title={words["sg.g.money"] ?? "Money"} />
      <GroupPage words={words} promise={words["sg.p.money"] ?? ""} lead={<ValueRows rows={rows} label={t("sg.v.values")} unread={t("sg.v.unread")} />} rows={[]} more={more} />
    </main>
  );
}
