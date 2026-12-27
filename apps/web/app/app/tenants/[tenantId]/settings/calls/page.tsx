import { notFound } from "next/navigation";
import type { Metadata } from "next";

import { PageTop } from "@/components/v2/app/parts";
import { GroupPage, ValueRows, type ValueRow } from "@/components/v2/app/settings-groups/SettingsRows";
import { pageMain } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { getHandOver } from "@/lib/api/hand-over";
import { requireUser } from "@/lib/auth/session";
import { nightWords } from "@/lib/limits/night";
import { readLimitsRaw } from "@/lib/limits/source";
import { appV4, jobsScreens } from "@/lib/screens/flag";

import { groupContext, rowOf } from "../group";
import { readBusinessNumber } from "../settings-v6-data";

export const metadata: Metadata = { title: `Calls and messages · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/** How many messages one customer gets in a day when nobody changed it (C1: `outbox_settings.per_customer_daily_limit`, default 10 since 27 Dec 2026). */
const USUAL_PER_DAY = 10;

/**
 * Settings > Calls and messages (Owner and Admin). First level: the phone number, ONE line about the night ("No messages between 9 pm and 9 am. No calls outside 10 am to 7 pm.", from the API's own `effective` hours: the narrowest that
 * applies, never a guess), the most messages one customer gets in a day (with the Recommended mark at the usual 10, or "Changed from the usual"), and alerts to me. Each button opens the editor that holds the setting today (the messages
 * window and the daily number are edited in Automation, the Owner's; nothing changes meaning). Limits, call hours and the do-not-call list are behind More.
 */
export default async function CallsGroup({ params }: PageProps<"/app/tenants/[tenantId]/settings/calls">) {
  const { tenantId } = await params;
  const { words, admin, role, base } = await groupContext(tenantId);
  if (!admin) notFound();
  const user = await requireUser();
  const [limits, phone, handOver] = await Promise.all([readLimitsRaw({ token: user.accessToken, tenantId }).catch(() => null), readBusinessNumber(user.accessToken, tenantId).catch(() => null), getHandOver(user.accessToken, tenantId).catch(() => null)]);
  const t = (k: string, vars?: Record<string, string>) => (words[k] ?? k).replace(/\{(\w+)\}/g, (_m, n: string) => vars?.[n] ?? "");
  // opened from this card page: the old settings page shows only the asked form, with the way back here (owner, 25 Dec 2026)
  const all = `${base}/settings/all?from=calls`;
  const editNight = role === "owner" ? `${all}&section=agent` : `${all}&section=limits`;
  const perDay = limits?.caps.find((c) => c.key === "messages_per_customer_per_day")?.value ?? null;
  const rows: ValueRow[] = [
    // the number itself, or "No number yet"; a failed read says so (app audit 22 Dec, item 37)
    { id: "phone", label: t("sg.v.phone"), value: phone === null ? null : (phone.number ?? t("sg.v.phone.none")), action: { label: t("sg.v.change"), href: `${base}/phone-number` } },
    { id: "night", label: t("sg.v.night"), value: nightWords(limits, t), action: { label: t("sg.v.change"), href: editNight } },
    {
      id: "perday",
      label: t("sg.v.perday"),
      value: perDay === null ? null : t("sg.v.perday.value", { n: String(perDay) }),
      mark: perDay === null ? null : perDay === USUAL_PER_DAY ? { kind: "recommended", text: t("sg.v.recommended") } : { kind: "changed", text: t("sg.v.changed") },
      action: { label: t("sg.v.change"), href: editNight },
    },
    ...(appV4() ? [{ id: "alerts", label: t("sg.v.alerts"), value: t("sg.v.alerts.value"), action: { label: t("sg.v.change"), href: `${all}&section=notifications` } }] : []),
  ];
  const more = [
    ...(appV4() ? [rowOf(words, "limits", `${all}&section=limits`)] : []),
    rowOf(words, "calls_hours", `${base}/ai-team/training?section=rules`),
    ...(handOver?.available ? [rowOf(words, "handover", `${base}/settings/calls/hand-over`)] : []),
    rowOf(words, "keep", `${base}/settings/calls/text-retention`),
    ...(jobsScreens() !== "off" ? [rowOf(words, "dnc", `${base}/do-not-call`)] : []),
  ];
  return (
    <main className={pageMain}>
      <PageTop title={words["sg.g.calls"] ?? "Calls and messages"} />
      <GroupPage words={words} promise={words["sg.p.calls"] ?? ""} lead={<ValueRows rows={rows} label={t("sg.v.values")} unread={t("sg.v.unread")} />} rows={[]} more={more} />
    </main>
  );
}
