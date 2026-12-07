import { connectV2Screens, googleCalendarScreens } from "@/lib/screens/flag";
import { Calculator, CalendarDays, FileSpreadsheet, Mail, MessageCircle, Upload, Wallet, type LucideIcon } from "lucide-react";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";

import { InstagramCard } from "@/components/v2/app/integrations/InstagramCard";
import { ADMINS } from "@/components/v2/app/nav";
import { indiaClock, indiaDay } from "@/components/v2/app/today/time";
import { dayShort } from "@/components/v2/app/visits/dates";
import { ApiDownV2, NotShownV2, PageTop } from "@/components/v2/app/parts";
import { btnMain, pageMain } from "@/components/v2/app/ui";
import { appT } from "@/i18n/app";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { escalate } from "@/lib/api/failure";
import { isCanonicalUuid } from "@/lib/api/crm";
import { requireUser } from "@/lib/auth/session";
import { partsWords, wordsFor } from "@/i18n/app-words";
import { getInstagram, INSTAGRAM_OFF, instagramReturn, type InstagramState } from "@/lib/api/instagram";
import { metaConnectHere } from "@/lib/api/meta-connect";
import { BRAND_NAME } from "@/design/brand";

import { connectInstagramAction, disconnectInstagramAction, instagramAccountsAction, selectInstagramAction } from "./instagram-actions";

export const metadata = { title: `Integrations · ${BRAND_NAME}` };
// Per-user data from the API: never statically rendered or cached.
export const dynamic = "force-dynamic";

/** The cards that are not built yet; every other card links to the screen that does it. */
const OTHERS: { key: string; icon: LucideIcon }[] = [{ key: "email", icon: Mail }, { key: "upi", icon: Wallet }];
/** The cards that open a screen: where it is, the word on the button and the icon (job CC: WhatsApp has its Connect page; the calendar and the accounting export are in Settings > Data). */
const AVAILABLE: { key: string; icon: LucideIcon; href: (base: string) => string; cta: string }[] = [
  { key: "whatsapp", icon: MessageCircle, href: (base) => `${base}/integrations/whatsapp`, cta: "integrations.whatsapp.cta" },
  { key: "calendar", icon: CalendarDays, href: (base) => `${base}/settings?section=data`, cta: "integrations.data.cta" },
  { key: "accounting", icon: Calculator, href: (base) => `${base}/settings?section=data`, cta: "integrations.data.cta" },
];

/** The card of a "connect something" grid (a THING you connect = a card): one border, light radius, bare category icon left of the title, text left, one button. */
const card = "flex h-full min-w-0 flex-col items-start gap-2 rounded-xl border border-line bg-surface p-[18px] text-left";

/**
 * /app/tenants/[tenantId]/integrations (owner and admin): what can be connected. The price list import goes to the price-list page, WhatsApp to its Connect page and the calendar and the accounting export to Settings > Data (job CC);
 * every other card says "Not available yet" and what it would do. Nothing here connects, sends or charges anything by itself.
 */
export default async function IntegrationsPage({ params, searchParams }: PageProps<"/app/tenants/[tenantId]/integrations">) {
  const user = await requireUser();
  const { tenantId } = await params;
  if (!isCanonicalUuid(tenantId)) notFound();
  let tenant;
  try {
    tenant = await fetchTenant(user.accessToken, tenantId);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError && error.status === 404) notFound();
    escalate(error);
    return <ApiDownV2 words={await partsWords()} />;
  }
  const lang = await getLang();
  const t = appT(lang);
  if (!(ADMINS as readonly string[]).includes(tenant.role)) return <NotShownV2 tenantId={tenantId} tenantName={tenant.name} title={t("nav.item.integrations")} message={t("int.admins_only")} />;
  // Instagram messages (META_CONNECT_SCREENS, off by default: no card). `mock` is a sample nothing can be changed in; a read that fails leaves the card saying so and the rest of the page as it is
  // and only where the API says this workspace may (every other one has no card, as with the switch off)
  const connect = (await metaConnectHere(user.accessToken, tenantId).catch(() => redirect("/login"))).instagram;
  // with "Connect your tools" on, everything this page links to lives elsewhere: old links and bookmarks go there. Kept only where Instagram messages are open (paused at launch: it has no row there yet), so its sign-in can still return here.
  if (connectV2Screens() && connect !== "on" && connect !== "mock") redirect(`/app/tenants/${tenantId}/lead-sources`);
  let instagram: InstagramState | "down" | null = null;
  if (connect === "mock") instagram = { ...INSTAGRAM_OFF, state: "not_connected" };
  else if (connect === "on") {
    try {
      instagram = await getInstagram(user.accessToken, tenantId);
    } catch (error) {
      if (error instanceof ApiAuthError) redirect("/login");
      escalate(error);
      instagram = "down";
    }
  }
  const returned = connect === "on" ? instagramReturn((await searchParams).instagram) : null;
  const words = instagram === null ? {} : wordsFor(lang, ["ig."]);
  return (
    <main className={pageMain} lang={lang}>
      <PageTop title={t("nav.item.integrations")} sub={t("integrations.sub")} />
      <ul className="mt-5 grid grid-cols-1 gap-3.5 md:grid-cols-2 xl:grid-cols-3" data-part="source-grid">
        <li className={card} data-first="1">
          <div className="flex w-full min-w-0 items-center gap-3">
            <FileSpreadsheet data-k="find" className="size-6 shrink-0" strokeWidth={1.8} aria-hidden="true" />
            <h2 className="min-w-0 text-[17px] font-semibold leading-snug text-ink">{t("integrations.pricelist.title")}</h2>
          </div>
          <p className="m-0 text-[15px] leading-snug text-muted">{t("integrations.pricelist.body")}</p>
          <p className="m-0 flex items-center gap-2 text-sm text-muted"><span aria-hidden="true" className="size-2 shrink-0 rounded-full bg-green-text" />{t("integrations.available")}</p>
          <Link href={`/app/tenants/${tenantId}/price-list`} className={`${btnMain} mt-1 gap-2 self-start`}>
            <Upload className="size-5" aria-hidden="true" />
            {t("integrations.pricelist.cta")}
          </Link>
        </li>
        {AVAILABLE.map(({ key, icon: Icon, href, cta }) => (
          <li key={key} className={card}>
            <div className="flex w-full min-w-0 items-center gap-3">
              <Icon data-k={key === "whatsapp" ? "chat" : "find"} className="size-6 shrink-0" strokeWidth={1.8} aria-hidden="true" />
              <h2 className="min-w-0 text-[17px] font-semibold leading-snug text-ink">{t(`integrations.${key}.title` as "integrations.email.title")}</h2>
            </div>
            <p className="m-0 text-[15px] leading-snug text-muted">{t(`integrations.${key}.body` as "integrations.email.body")}</p>
            <p className="m-0 flex items-center gap-2 text-sm text-muted"><span aria-hidden="true" className="size-2 shrink-0 rounded-full bg-green-text" />{t("integrations.available")}</p>
            <Link href={key === "calendar" && googleCalendarScreens() !== "off" ? `/app/tenants/${tenantId}/integrations/google-calendar` : href(`/app/tenants/${tenantId}`)} className={`${btnMain} mt-1 gap-2 self-start`}>
              {t(cta as "integrations.whatsapp.cta")}
            </Link>
          </li>
        ))}
        {instagram === null ? null : (
          <li key="instagram" className={card}>
            <div className="flex w-full min-w-0 items-center gap-3">
              <MessageCircle data-k="chat" className="size-6 shrink-0" strokeWidth={1.8} aria-hidden="true" />
              <h2 className="min-w-0 text-[17px] font-semibold leading-snug text-ink">{words["ig.t"]}</h2>
            </div>
            {connect === "mock" ? <p className="m-0 text-sm font-semibold text-info-text">{words["ig.simulated"]}</p> : null}
            {instagram === "down" ? (
              <p role="alert" className="m-0 text-sm text-muted">{words["ig.err"]}</p>
            ) : (
              <InstagramCard
                words={words}
                initial={instagram}
                back={returned}
                when={instagram.lastMessageAt ? `${dayShort(indiaDay(instagram.lastMessageAt), lang)}, ${indiaClock(instagram.lastMessageAt)}` : null}
                actions={connect === "on" ? { connect: connectInstagramAction.bind(null, tenantId), accounts: instagramAccountsAction.bind(null, tenantId), select: selectInstagramAction.bind(null, tenantId), disconnect: disconnectInstagramAction.bind(null, tenantId) } : undefined}
              />
            )}
          </li>
        )}
        {OTHERS.map(({ key, icon: Icon }) => (
          <li key={key} className={card}>
            <div className="flex w-full min-w-0 items-center gap-3">
              <Icon data-k="find" className="size-6 shrink-0" strokeWidth={1.8} aria-hidden="true" />
              <h2 className="min-w-0 text-[17px] font-semibold leading-snug text-ink">{t(`integrations.${key}.title` as "integrations.email.title")}</h2>
            </div>
            <p className="m-0 text-[15px] leading-snug text-muted">{t(`integrations.${key}.body` as "integrations.email.body")}</p>
            <p className="m-0 text-sm text-muted">{t("frame.notyet")}</p>
          </li>
        ))}
      </ul>
    </main>
  );
}
