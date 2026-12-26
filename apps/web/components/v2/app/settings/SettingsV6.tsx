import Link from "next/link";
import { clockWord } from "@/lib/jobs/clock-words";
import { shownWithSaved } from "@/lib/launch-langs";
import { CookieSettingsLink } from "@/components/v2/legal/CookieSettingsLink";
import { sitePath } from "@/lib/site/paths";
import { settingsOpen } from "@/lib/screens/flag";
import type { ReactNode } from "react";

import { LangSelect } from "@/components/v2/controls/LangSelect";
import { ThemeChoice, type ThemePick } from "@/components/v2/controls/ThemeChoice";
import type { Lang } from "@/i18n/lang";
import { CALL_LANG_NAMES, type CallLang } from "@/lib/assistant/types";
import type { ConnectionState } from "@/lib/api/whatsapp";

import { PageHeader } from "../ds/PageHeader";
import { StatusPill, type Status } from "../ds/StatusPill";
import { btnQuiet, pageMain } from "../ui";
import { card, sectionTitle } from "../v6/ui";
import { makeT, type Say, type Words } from "../words";

import { BusinessCardV6 } from "./BusinessCardV6";
import { BusinessSimple, LanguageSimple, NotificationsSimple } from "./simple/Lazy";
import { MoreStatic } from "./simple/More";
import { TeamSummary } from "./simple/TeamSummary";
import { ConnectionsSimple, PHONE_WORD } from "./ConnectionsSimple";
import { DeveloperKeysCard } from "./LazyDeveloperKeys";
import { AssistantNameCard } from "./LazyAssistantNameCard";
import type { RenameFn } from "./AssistantNameCard";
import type { DeveloperActions } from "./DeveloperKeysCard";
import { WEEKDAYS, type StoreSettings } from "@/lib/api/visits";
import { BUSINESS_LANGUAGES } from "@/lib/api/profile";
import type { BizNumberState, SettingsV6Data } from "@/app/app/tenants/[tenantId]/settings/settings-v6-data";
import type { Examples } from "@/lib/examples/types";

type Result = { ok: true } | { ok: false; error: string } | undefined;
export type SettingsV6Props = {
  words: Words;
  /** the greyed examples of the Business card (shop_name, town, address) for this business type, resolved by the page */
  businessExamples?: Examples;
  lang: Lang;
  base: string;
  title: string;
  /** helpTipFor(lang, base, "settings", true) */
  help: ReactNode;
  /** The Owner and Admin run the business: they edit it and see the connections. */
  admin: boolean;
  /** The Owner alone changes the shop's street address. */
  owner?: boolean;
  data: SettingsV6Data;
  /** The business name the workspace list already knows (shown when the profile could not be read). */
  tenantName: string;
  theme: ThemePick;
  langLabel: string;
  /** Settings > Notifications is a screen of app v4; null where it is not on. */
  notificationsHref: string | null;
  save: (prev: Result, formData: FormData) => Promise<Result>;
  /** The actions of the Developer API keys card (data.developer is non-null only while DEVELOPER_KEYS_SCREENS is on and the person is an Owner or Admin). */
  developerActions?: DeveloperActions;
  /** The assistant's name field (Owner and Admin, ASSISTANT_SCREENS on): the saved name (null = none) and the action that changes it; null = the card is not drawn. */
  assistant?: { name: string | null; rename: RenameFn; /** the name could not be read: no box, no Save (19 Dec 2026) */ unread?: boolean } | null;
  /** JOBS: where the Do-Not-Call list is (a card under Connections, for everyone who may open Settings); null = JOBS is off, no card. */
  dncHref?: string | null;
  /** JOBS (the simplicity pass): Business, Team, Notifications and Language and theme as plain sentences with the choice inside; false = the cards as they were. */
  simple?: boolean;
  /** JOBS on (the simplicity pass): Your assistant, Connections and Developer keys as plain sentences with one button each. With it off nothing changes. */
  jobs?: boolean;
  /** Sign out in Settings (owner, 26 Nov 2026): the server action the frame uses; absent = no such card. */
  signOut?: () => Promise<void>;
  email?: string | null;
  /** Settings > Business type (the Owner only): the card's inside, built by the page (it needs the list of types). */
  businessType?: ReactNode;
};

const WA_STATUS: Record<ConnectionState, Status> = { connected: "completed", connecting: "spam", needs_attention: "rejected", not_connected: "no_answer" };
const PHONE_STATUS: Record<BizNumberState, Status> = { none: "no_answer", getting_ready: "spam", kyc_pending: "spam", checking: "spam", on: "completed", off: "no_answer" };

/** One line of a card: what it is, its value (or "Not set yet"), and where its Edit goes (a screen that already does it). */
function Row({ t, label, value, note, href, status, actionLabel }: { t: Say; label: string; value: ReactNode | null; note?: string; href?: string | null; status?: ReactNode; /** The button's word when it is not "Edit" (a row that only opens a page). */ actionLabel?: string }) {
  return (
    <div className="grid grid-cols-[minmax(0,1fr)_auto] items-start gap-x-3 py-2.5" data-part="settings-row">
      <dt className="col-start-1 text-sm text-muted">{label}</dt>
      <dd className="col-start-1 min-w-0">
        <span className={`block break-words text-base ${value === null ? "text-muted" : "font-semibold"}`}>
          {value === null ? (status ? null : t("sv6.na")) : value}
          {status ? <span className={value === null ? "" : "ml-2 align-middle"}>{status}</span> : null}
        </span>
        {note ? <p className="mt-0.5 text-sm text-muted">{note}</p> : null}
      </dd>
      {href ? (
        <dd className="col-start-2 row-span-2 row-start-1 self-start">
          <Link href={href} aria-label={actionLabel ? `${actionLabel} ${label}` : t("sv6.edit.for", { what: label })} className={btnQuiet}>
            {actionLabel ?? t("today.act.edit")}
          </Link>
        </dd>
      ) : null}
    </div>
  );
}

/** The week's opening hours (the visits settings): Monday to Sunday, a closed day greyed. They decide when customers can book a visit, so the row says that and Edit opens the Visits hours screen. null = the hours could not be read. */
function HoursRow({ t, hours, href }: { t: Say; hours: StoreSettings | null; href: string }) {
  return (
    <div className="grid grid-cols-[minmax(0,1fr)_auto] items-start gap-x-3 py-2.5" data-part="settings-row" data-row="hours">
      <dt className="col-start-1 text-sm text-muted">{t("sv6.biz.timings")}</dt>
      <dd className="col-start-1 min-w-0 text-base">
          {hours === null ? (
            <span className="text-muted">{t("sv6.na")}</span>
          ) : (
            <ul className="m-0 grid list-none grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 p-0 text-sm" data-part="week">
              {WEEKDAYS.map((d) => {
                const h = hours.weekly_hours[d];
                return (
                  <li key={d} className={`col-span-2 grid grid-cols-subgrid ${h ? "" : "text-muted"}`} data-day={d} data-closed={h ? undefined : "true"}>
                    <span className="w-10 font-semibold">{t(`sv6.hours.${d}`)}</span>
                    <span className="tabular-nums">{h ? `${clockWord(h.open)}–${clockWord(h.close)}` : t("sv6.hours.closed")}</span>
                  </li>
                );
              })}
            </ul>
          )}
        {hours ? <p className="mt-1 text-sm text-muted">{t("sv6.hours.note")}</p> : null}
        {hours?.is_default ? <p className="text-sm text-muted">{t("sv6.hours.default")}</p> : null}
        {hours && hours.closed_dates.length > 0 ? <p className="text-sm text-muted">{t("sv6.hours.holidays", { n: hours.closed_dates.length })}</p> : null}
      </dd>
      <dd className="col-start-2 row-span-2 row-start-1 self-start">
        <Link href={href} aria-label={t("sv6.edit.for", { what: t("sv6.biz.timings") })} className={btnQuiet}>
          {t("today.act.edit")}
        </Link>
      </dd>
    </div>
  );
}

function Card({ id, title, edit, children }: { id: string; title: string; edit?: ReactNode; children: ReactNode }) {
  return (
    <section aria-labelledby={`sv6-${id}`} data-part={`settings-${id}`} className={card}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h2 id={`sv6-${id}`} className={sectionTitle}>
          {title}
        </h2>
        {edit}
      </div>
      {children}
    </section>
  );
}

/**
 * Settings of design system v6 (owner 13 Nov 2026): plain cards in the owner's order (Business, Team, Connections, Notifications, Language and theme, Privacy and data, Developer API keys), each showing what is set with an Edit that opens the screen that already does it. Nothing is
 * invented: a value that cannot be read says "Not set yet". ONE place edits here: the Business card (name and city, with one "Publish"); everything else is changed on its own screen. The old tabbed Settings stays at `?section=...`. Privacy and data lines are human-only drafts and
 * start no deletion or export from this page. Developer API keys are test mode only: no key is ever shown.
 */
export function SettingsV6({ words, lang, base, title, help, admin, data, tenantName, theme, langLabel, notificationsHref, save, developerActions, assistant = null, owner = false, dncHref = null, simple = false, jobs = false, signOut, email = null, businessType = null, businessExamples = {} }: SettingsV6Props) {
  const t = makeT(words);
  const settings = `${base}/settings`;
  const biz = data.business;
  const members = data.team;
  const named = (m: { name: string | null }) => m.name ?? t("sv6.team.unnamed");
  return (
    <main className={pageMain} lang={lang} data-part="settings-v6">
      <PageHeader title={title} sub={t("sv6.sub")} right={help} />
      <div className="mt-5 grid grid-cols-1 items-start gap-4 lg:grid-cols-2">
        {simple ? (
          <Card id="business" title={t("sv6.biz.title")}>
            <div className="mt-3">
              <BusinessSimple plain={settingsOpen()} variant="card" words={words} action={save} name={biz?.name ?? tenantName} town={biz?.city ?? ""} languages={biz?.languages ?? []} choices={shownWithSaved(BUSINESS_LANGUAGES, biz?.languages ?? [])} canEdit={admin && biz !== null} canEditAddress={owner && biz !== null} address={biz ? { line: biz.addressLine, area: biz.area, pincode: biz.pincode, ...(biz.mapsUrl !== undefined ? { mapsUrl: biz.mapsUrl } : {}) } : null} examples={businessExamples}>
                <dl className="divide-y divide-line">
            {admin ? <HoursRow t={t} hours={data.hours} href={`${base}/visits?view=hours`} /> : null}
            <Row t={t} label={t("sv6.biz.gst")} value={data.gstin ?? null} href={admin ? `${settings}?section=business` : null} />
            <Row t={t} label={t("sv6.biz.logo")} value={biz?.logoUrl ? t("sv6.biz.logo.set") : null} href={admin ? `${settings}?section=business` : null} />
          </dl>
              </BusinessSimple>
            </div>
          </Card>
        ) : (
          <BusinessCardV6 words={words} name={biz?.name ?? tenantName} city={biz?.city ?? null} languages={biz?.languages ?? []} canEdit={admin && biz !== null} canEditAddress={owner && biz !== null} address={biz ? { line: biz.addressLine, area: biz.area, pincode: biz.pincode } : null} save={save} examples={businessExamples}>
            <dl className="divide-y divide-line">
              {admin ? <HoursRow t={t} hours={data.hours} href={`${base}/visits?view=hours`} /> : null}
              <Row t={t} label={t("sv6.biz.gst")} value={data.gstin ?? null} href={admin ? `${settings}?section=business` : null} />
              <Row t={t} label={t("sv6.biz.logo")} value={biz?.logoUrl ? t("sv6.biz.logo.set") : null} href={admin ? `${settings}?section=business` : null} />
            </dl>
          </BusinessCardV6>
        )}

        {simple ? (
          <Card id="team" title={t("sv6.team.title")} edit={<Link href={`${base}/team`} aria-label={t("jobs.set.team.open")} className={btnQuiet}>{t("jobs.set.team.open")}</Link>}>
            {members === null ? (
              <p className="mt-2 text-base text-muted">{t("sv6.na")}</p>
            ) : (
              <>
                <p className="mt-2 text-sm text-muted">{members.length === 1 ? t("sv6.team.one") : t("sv6.team.many", { n: members.length })}</p>
                <TeamSummary t={t} people={members.map((m) => ({ name: m.name, role: m.role, you: m.you }))} />
              </>
            )}
            <MoreStatic title={t("jobs.set.more")} sub={t("jobs.set.team.more_sub")}>
              <dl>
                <Row t={t} label={t("sv6.team.approve")} value={t("sv6.team.approve.who")} note={t("sv6.team.approve.text")} href={admin ? `${base}/settings?section=quotes` : null} />
              </dl>
            </MoreStatic>
          </Card>
        ) : (
          <Card id="team" title={t("sv6.team.title")} edit={<Link href={`${base}/team`} aria-label={t("sv6.edit.for", { what: t("sv6.team.title") })} className={btnQuiet}>{t("today.act.edit")}</Link>}>
            {members === null ? (
              <p className="mt-2 text-base text-muted">{t("sv6.na")}</p>
            ) : (
              <>
                <p className="mt-2 text-sm text-muted">{members.length === 1 ? t("sv6.team.one") : t("sv6.team.many", { n: members.length })}</p>
                <ul className="mt-1 divide-y divide-line">
                  {members.slice(0, 6).map((m, i) => (
                    <li key={i} className="flex min-w-0 items-center justify-between gap-3 py-2">
                      <span className="min-w-0 truncate text-base font-semibold" data-name="">
                        {named(m)}
                      </span>
                      <span className="shrink-0 text-sm text-muted">{t(`team.role.${m.role}`)}</span>
                    </li>
                  ))}
                </ul>
              </>
            )}
            <dl className="mt-2 border-t border-line">
              <Row t={t} label={t("sv6.team.approve")} value={t("sv6.team.approve.who")} note={t("sv6.team.approve.text")} href={admin ? `${base}/settings?section=quotes` : null} />
            </dl>
          </Card>
        )}

        {admin && assistant ? (
          <Card id="assistant" title={t("sv6.asst.title")}>
            <AssistantNameCard words={words} name={assistant.name} unread={assistant.unread === true} rename={assistant.rename} setupHref={`${settings}?section=assistant`} simple={jobs && !settingsOpen()} />
          </Card>
        ) : null}

        {admin ? (
          <Card id="quotes" title={t("sv6.quotes.title")} edit={<Link href={`${settings}?section=quotes`} aria-label={t("sv6.edit.for", { what: t("sv6.quotes.title") })} className={btnQuiet}>{t("sv6.quotes.open")}</Link>}>
            <p className="text-base text-muted">{t("sv6.quotes.text")}</p>
          </Card>
        ) : null}

        {jobs ? (
          <ConnectionsSimple t={t} base={base} settings={settings} admin={admin} data={data} bizPhone={biz?.phone ?? null} />
        ) : (
        <Card id="connections" title={t("sv6.con.title")}>
          {admin ? (
            <dl className="divide-y divide-line">
              <Row
                t={t}
                label={t("sv6.con.wa")}
                value={data.whatsapp?.phone ?? null}
                status={data.whatsapp ? <StatusPill status={WA_STATUS[data.whatsapp.state]}>{t(`wa.state.${data.whatsapp.state}`)}</StatusPill> : null}
                href={`${base}/integrations/whatsapp`}
              />
              <Row t={t} label={t("sv6.con.templates")} value={data.templates ? t("sv6.con.templates.n", { approved: data.templates.approved, review: data.templates.review }) : null} href={`${base}/chats/templates`} actionLabel={t("sv6.con.templates.open")} />
              <Row t={t} label={t("sv6.con.sources")} value={data.sources ? (data.sources.active > 0 ? t("sv6.con.sources.n", { n: data.sources.active }) : data.sources.total > 0 ? t("jobs.set.b.con.sources.paused", { n: data.sources.total }) : null) : null} href={`${base}/lead-sources`} />
              <Row
                t={t}
                label={t("sv6.con.number")}
                value={data.phone?.number ?? null}
                status={data.phone ? <StatusPill status={PHONE_STATUS[data.phone.state]}>{t(PHONE_WORD[data.phone.state])}</StatusPill> : null}
                href={`${base}/phone-number`}
              />
              <Row t={t} label={t("settings.biz.phone")} value={biz?.phone ?? null} href={`${settings}?section=business`} />
              <Row t={t} label={t("sv6.con.rules")} value={null} note={t("sv6.con.rules.text")} href={`${base}/ai-team/training?section=rules`} />
            </dl>
          ) : (
            <p className="mt-2 text-base text-muted">{t("sv6.con.admins")}</p>
          )}
        </Card>
        )}

        {dncHref ? (
          <Card id="dnc" title={t("jobs.dnc.title")} edit={<Link href={dncHref} aria-label={`${t("jobs.dnc.settings.open")}: ${t("jobs.dnc.title")}`} className={btnQuiet}>{t("jobs.dnc.settings.open")}</Link>}>
            <p className="mt-2 text-base text-muted">{t("jobs.dnc.settings.text")}</p>
          </Card>
        ) : null}

        {simple && notificationsHref ? (
          <Card id="notifications" title={t("sv6.not.title")}>
            <div className="mt-3">
              <NotificationsSimple plain={settingsOpen()} words={words} bare />
            </div>
          </Card>
        ) : (
          <Card id="notifications" title={t("sv6.not.title")} edit={notificationsHref ? <Link href={notificationsHref} aria-label={t("sv6.edit.for", { what: t("sv6.not.title") })} className={btnQuiet}>{t("today.act.edit")}</Link> : null}>
            <p className="mt-2 text-base text-muted">{t("sv6.not.text")}</p>
          </Card>
        )}

        {simple ? (
          <Card id="language" title={t("sv6.lang.title")}>
            <div className="mt-3">
              <LanguageSimple plain={settingsOpen()} bare words={words} lang={lang} theme={theme} assistant={biz ? { name: biz.name, town: biz.city ?? "", languages: biz.languages, choices: shownWithSaved(BUSINESS_LANGUAGES, biz.languages), save: admin ? save : null } : null} />
            </div>
          </Card>
        ) : (
          <Card id="language" title={t("sv6.lang.title")}>
            <div className="mt-3 flex flex-col gap-4">
              <div>
                <p className="mb-1.5 text-sm text-muted">{t("settings.language.language")}</p>
                <LangSelect lang={lang} label={langLabel} />
              </div>
              <div>
                <p className="mb-1.5 text-sm text-muted">{t("settings.language.appearance")}</p>
                <ThemeChoice initial={theme} label={t("settings.language.appearance")} words={{ system: t("settings.theme.system"), light: t("settings.theme.light"), dark: t("settings.theme.dark") }} />
              </div>
              {biz && biz.languages.length > 0 ? (
                <p className="text-sm text-muted">
                  {t("sv6.lang.speaks")}: <span className="font-semibold text-ink">{biz.languages.map((l) => CALL_LANG_NAMES[l as CallLang] ?? l).join(", ")}</span>
                </p>
              ) : null}
            </div>
          </Card>
        )}

        <Card id="privacy" title={t("sv6.priv.title")} edit={<Link href={`${settings}?section=privacy`} className={btnQuiet}>{t("sv6.priv.open")}</Link>}>
          <ul className="mt-1 divide-y divide-line">
            {(["export", "delete", "consent"] as const).map((k) => (
              <li key={k} className="py-2.5" data-part={`privacy-${k}`}>
                <p className="text-base font-semibold">{t(`sv6.priv.${k}`)}</p>
                <p className="text-sm text-muted">{t(`sv6.priv.${k}.text`)}</p>
              </li>
            ))}
          </ul>
        </Card>

        {businessType ? <Card id="business-type" title={t("bt.title")}>{businessType}</Card> : null}

        <Card id="legal" title={t("sv6.legal.title")}>
          <ul className="mt-1 flex flex-col" data-part="settings-legal-links">
            {([["privacy", "/privacy", "sv6.legal.privacy"], ["terms", "/terms", "sv6.legal.terms"], ["delete", "/data-deletion", "sv6.legal.delete"], ["contact", sitePath(lang, { kind: "page", page: "contact" }), "sv6.legal.contact"], ["help", `${base}/help`, "sv6.legal.help"]] as const).map(([k, href, key]) => (
              <li key={k}>
                <Link href={href} prefetch={false} data-legal={k} className="inline-flex min-h-11 items-center text-base font-semibold text-ink underline underline-offset-4">
                  {t(key)}
                </Link>
              </li>
            ))}
            <li>
              <CookieSettingsLink label={t("sv6.legal.cookies")} className="inline-flex min-h-11 items-center text-base font-semibold text-ink underline underline-offset-4" />
            </li>
          </ul>
        </Card>

        {signOut ? (
          <Card id="account" title={t("sv6.account.title")}>
            {email ? <p className="mt-2 text-sm text-muted">{t("sv6.account.signed", { email })}</p> : null}
            <form action={signOut} className="mt-3">
              <button type="submit" data-part="settings-signout" className={btnQuiet}>
                {t("sv6.account.signout")}
              </button>
            </form>
          </Card>
        ) : null}

        {admin ? (
          data.developer && developerActions ? (
            <DeveloperKeysCard words={words} lang={lang} keys={data.developer.keys} usage={data.developer.usage} mock={data.developer.mock} liveKeys={data.developer.live} actions={developerActions} simple={jobs && !settingsOpen()} />
          ) : (
            <Card id="developer" title={t("sv6.dev.title")} edit={<span className="rounded-md border border-line bg-surface-2 px-3 py-1 text-sm font-semibold text-muted">{t("sv6.dev.test")}</span>}>
              <p className="mt-2 text-base text-muted">{t("sv6.dev.text")}</p>
              <p className="mt-2 text-base font-semibold text-muted" data-part="dev-none">
                {t("sv6.dev.none")}
              </p>
              <button type="button" disabled aria-disabled="true" className={`${btnQuiet} mt-3`}>
                {t("sv6.dev.create")}
              </button>
            </Card>
          )
        ) : null}
      </div>
    </main>
  );
}
