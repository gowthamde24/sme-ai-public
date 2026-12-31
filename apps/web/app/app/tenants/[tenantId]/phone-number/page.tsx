import { notFound, redirect } from "next/navigation";

import { readOwnCallHours } from "@/lib/limits/source";
import { ADMINS } from "@/components/v2/app/nav";
import { ApiDownV2, NotShownV2, PageTop } from "@/components/v2/app/parts";
import { numbersColumns, numbersFoot, pageMain } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { appT } from "@/i18n/app";
import { partsWords, wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { getOptions } from "@/lib/api/credits";
import { isCanonicalUuid } from "@/lib/api/crm";
import { escalate } from "@/lib/api/failure";
import { CallingRules } from "@/components/v2/app/calls/panel/CallingRules";
import { CallsAtOnce } from "@/components/v2/app/calls/panel/CallsAtOnce";
import { readExtraLines } from "@/lib/extra-lines/source";
import { PausedNote } from "@/components/v2/app/employees/copy/PausedNote";
import { getCopyStart, readAnsweredLines } from "@/lib/api/employee-copy";
import { getEmployees } from "@/lib/api/employees";
import { byVoice, mainAnswers, pausedBy, teamOf } from "@/lib/employees/copy";
import { answeredByAction, loadLinesAction } from "../employees/actions";
import { PLAN_FACTS, rupees } from "@/lib/site/plans";
import { readPhoneLines } from "@/lib/phone-lines/source";
import { tiles } from "@/lib/phone-lines/types";
import { callsPanel, employeeCopyScreens, extraLines, kycPerClient, phonePicker, numberRelease, numberReleasePart, numberRenewNow } from "@/lib/screens/flag";
import { requireUser } from "@/lib/auth/session";
import { PhoneNumberSimple } from "@/components/v2/app/phone/PhoneNumberSimple";
import { WhatsappNumberRow } from "@/components/v2/app/phone/WhatsappNumberRow";
import { RefreshNow } from "@/components/v2/app/phone/RefreshNow";
import { getWhatsappAccount } from "@/lib/api/whatsapp";
import { PhonePicker } from "@/components/v2/app/phone/LazyPhonePicker";
import { PhoneBuy } from "@/components/v2/app/phone/LazyPhoneBuy";
import { VerifyBusiness } from "@/components/v2/app/phone/LazyVerifyBusiness";
import { readStatusOrUnread } from "@/lib/phone-kyc/source";
import { readNumber, readOwnAllAndRent } from "@/lib/phone-picker/source";
import type { RentDue as RentDueData } from "@/lib/billing/rent-due";
import { setupDone, type OwnNumber } from "@/lib/phone-picker/types";
import { RentDue } from "@/components/v2/app/credits/RentDue";
import { ForwardRow } from "@/components/v2/app/phone/ForwardRow";
import { cardBox } from "@/components/v2/app/Card";
import { readAssistantStatus } from "@/lib/assistant-status/source";
import { menuTitle } from "../menu-title";
import { cardNumbers } from "@/components/v2/app/phone/card-model";
import { NumberCards, type CardsProps } from "@/components/v2/app/phone/NumberCards";
import { NumberStart } from "@/components/v2/app/phone/NumberStart";
import Link from "next/link";
import type { ReactNode } from "react";
import { readHistories } from "@/lib/phone-picker/history";
import { readPlan } from "@/lib/phone-picker/renewal";
import { addLineAction, cancelLineAction, keepLineAction } from "./lines-actions";
import { claimNumberAction, ownNumberAction, searchNumbersAction, releaseNumberAction, renewalAction, renewNowAction, stockAlertAction } from "./picker-actions";
import { buyNumberAction, kycAadhaarAction, kycDetailsAction, kycGstAction, kycPanAction, kycCancelAction, kycPinAction, kycStartAction, kycStatusAction, kycSubmitAction, searchAvailableAction } from "./kyc-actions";
import { quietButton } from "@/components/v2/quiet-button";

export const metadata = { title: `Phone numbers · ${BRAND_NAME}` };
// Per-user data from the API: never statically rendered or cached.
export const dynamic = "force-dynamic";
/** The page in its full width: the numbers on the left, calls at the same time and WhatsApp on the right, what matters only for outgoing calls under the numbers. On a phone one column, in that order. */
const Columns = ({ children, side, foot }: { children: ReactNode; side: ReactNode; foot: ReactNode }) => (
  <div data-part="phone-columns" className={numbersColumns}>
    <div className="flex min-w-0 flex-col gap-4">{children}</div>
    <div className="flex min-w-0 flex-col gap-4 lg:col-start-2 lg:row-span-2 lg:row-start-1">{side}</div>
    <div className={numbersFoot}>{foot}</div>
  </div>
);
const LOCALE: Record<string, string> = { en: "en-IN", te: "te-IN", hi: "hi-IN", kn: "kn-IN" };

/** The line under the title: "Your assistant answers it." only while calls are on for a number; numbers with calls off or not ready, a paused business and a number another AI employee answers must not disagree with their own card. */
const subOf = (numbers: readonly OwnNumber[], answers: (n: OwnNumber) => boolean) => (numbers.length === 0 || (numbers.some((n) => n.state === "calls_on") && numbers.every((n) => n.state !== "calls_on" || answers(n))) ? ("phn.sub" as const) : ("phn.sub.off" as const));

/**
 * /app/tenants/[tenantId]/phone-number (Owner and Admin): the numbers the business takes and makes calls with, ONE card per number with everything about it (owner, 27 Dec 2026), how many calls come in at the same time, and
 * the WhatsApp number, which is a different thing (Integrations > WhatsApp): its state is one card here.
 */
export default async function PhoneNumberPage({ params, searchParams }: PageProps<"/app/tenants/[tenantId]/phone-number">) {
  const user = await requireUser();
  const { tenantId } = await params;
  if (!isCanonicalUuid(tenantId)) notFound();
  // job fast-taps (30 Dec 2026): every read below that needs nothing of the workspace's answer is asked for NOW, beside it, and awaited where it is drawn (this page asked for them one after another: four to five round trips before anything could be drawn).
  // A rejection that arrives while the page waits for something else is not lost: the same promise is awaited where it is used, and raises there.
  const early = <T,>(p: Promise<T>): Promise<T> => (p.catch(() => undefined), p);
  const waAsked = early(getWhatsappAccount(user.accessToken, tenantId).catch((error) => (error instanceof ApiAuthError ? redirect("/login") : null)));
  const readAsked = early(callsPanel() || extraLines() !== "off" ? readPhoneLines(user.accessToken, tenantId).catch((error) => (error instanceof ApiAuthError ? redirect("/login") : ({ mode: "unread" } as const))) : Promise.resolve({ mode: "off" } as const));
  const assistantAsked = early(readAssistantStatus(user.accessToken, tenantId).catch(() => null));
  const gone = (error: unknown): null => (error instanceof ApiAuthError ? redirect("/login") : null);
  const copyAsked = early(employeeCopyScreens() ? Promise.all([readAnsweredLines(user.accessToken, tenantId).catch(gone), getEmployees(user.accessToken, tenantId).catch(gone), getCopyStart(user.accessToken, tenantId).catch(gone)]) : Promise.resolve<[Awaited<ReturnType<typeof readAnsweredLines>> | null, Awaited<ReturnType<typeof getEmployees>> | null, Awaited<ReturnType<typeof getCopyStart>> | null]>([null, null, null]));
  const pickerAsked = phonePicker() !== "off" ? early(readOwnAllAndRent(user.accessToken, tenantId)) : null;
  const planAsked = phonePicker() !== "off" ? early(readPlan(user.accessToken, tenantId)) : null;
  const kycAsked = phonePicker() !== "off" && kycPerClient() !== "off" ? early(readStatusOrUnread(user.accessToken, tenantId)) : null;
  const numberAsked = phonePicker() === "off" ? early(readNumber(user.accessToken, tenantId)) : null;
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
  if (!(ADMINS as readonly string[]).includes(tenant.role)) return <NotShownV2 tenantId={tenantId} tenantName={tenant.name} title={t("phone.title")} message={t("int.admins_only")} />;
  // the WhatsApp number too (owner, 17 Dec 2026: the page said "No phone number yet" next to a connected WhatsApp number); started now, drawn under the numbers for calls; one that cannot be read is no row
  // CALLS_PANEL + PHONE_LINES_SCREENS: how many calls at the same time, its own block (C1's GET /phone-lines); with the flag off the block says only how many
  const read = await readAsked;
  // (the extra lines only when the Owner has them and the line count could be read: asked now, beside the rest, and used only then)
  const linesAsked = extraLines() !== "off" && tenant.role === "owner" ? early(readExtraLines(user.accessToken, tenantId).catch((error) => (error instanceof ApiAuthError ? redirect("/login") : ({ mode: "unread" } as const)))) : null;
  // EXTRA_LINES (26 Nov 2026): the Owner adds a line (the price shown first, paid from the credits) and cancels it; the total is the workspace's own (from the API; the test screen counts the lines it made up)
  const lines = linesAsked && read.mode !== "off" ? await linesAsked : ({ mode: "off" } as const);
  const extra =
    lines.mode === "ok"
      ? {
          overview: lines.data,
          actions: { add: addLineAction.bind(null, tenantId), cancel: cancelLineAction.bind(null, tenantId), keep: keepLineAction.bind(null, tenantId) },
          creditsHref: `/app/tenants/${tenantId}/billing`,
          locale: LOCALE[lang] ?? "en-IN",
          test: lines.mock,
        }
      : null;
  const shown = read.mode === "ok" ? (read.mock && lines.mode === "ok" && lines.mock ? tiles(lines.data.total, Math.min(1, lines.data.total)) : read.lines) : null;
  // BEFORE YOU START CALLING (owner, 27 Nov 2026): our six rules, one component and one set of words for every screen that starts calling
  const ownHoursAsked = early(readOwnCallHours({ token: user.accessToken, tenantId }, wordsFor(lang, ["calling.rules."])));
  const rules = <CallingRules words={wordsFor(lang, ["calling.rules."])} open={false} own={await ownHoursAsked} />;
  const assistant = await assistantAsked;
  // EMPLOYEE_COPY: who answers which number, on each number's card; a list that could not be read leaves the card with "Your assistant answers". The main assistant's voice (for the Hindi word form) comes with the form of a new employee
  const [answered, people, copyStart] = await copyAsked;
  const team = people ? teamOf(people.employees, copyStart?.main.gender ?? null) : [];
  // the line under the title: never "Your assistant answers it." while the business is paused, nor when another AI employee does
  const answers = (n: OwnNumber) => mainAnswers(n, pausedBy(assistant), people ? answered : null, team);
  const mainOf = team.find((p) => p.isDefault);
  const mainName = mainOf?.name ?? t("emp.default");
  const who = answered && people ? { team, mainName, actions: { answeredBy: answeredByAction.bind(null, tenantId), look: loadLinesAction.bind(null, tenantId) } } : null;
  /** The numbers as cards; what a branch of the page knows more (renewal, release, "Add another number") comes with `more`. */
  const cards = (own: readonly OwnNumber[], more: Partial<CardsProps> = {}, plan: Parameters<typeof cardNumbers>[1] = []) => {
    const list = cardNumbers(own, plan, people ? answered : null);
    if (list.length === 0) return null;
    return (
      <>
        {/* a paused business: nobody answers on ANY number, said once above the cards, with the way to turn it on */}
        <PausedNote by={pausedBy(assistant)} words={wordsFor(lang, ["emp.copy.paused"])} base={`/app/tenants/${tenantId}`} />
        <NumberCards
          words={wordsFor(lang, ["nrow.", "phn.calls.", "pick.type.short.", "emp.copy.who.", "emp.err.", "ren.", "hist.", "rel."], ["pick.paused", "pick.s2.finished", "pick.err.stepup", "pick.err.forbidden", "phn.kyc.go", "pick.kyc.type.change", "lsrc.copied", "lsrc.copy.fail", "frame.more", "emp.lost", "emp.look", "emp.calls.cancel"])}
          cards={list}
          locale={LOCALE[lang] ?? "en-IN"}
          fallbackPrice={numberPrice}
          proven={proven}
          who={who}
          paused={pausedBy(assistant)}
          {...more}
        />
        {who && team.length > 1 ? <p data-part="who-off-rule" className="m-0 text-sm text-muted">{t(byVoice("emp.copy.who.d", mainOf?.gender) as "emp.copy.who.d", { main: mainName })}</p> : null}
      </>
    );
  };
  // with that part of the API off the count is the shop's own from the list of who answers, or the one call every shop has
  const once = <CallsAtOnce words={wordsFor(lang, ["cpn.once.", "ln."])} lines={shown} known={read.mode === "off" ? answered?.callsAtOnce || 1 : null} owner={tenant.role === "owner"} test={read.mode === "ok" && read.mock} extra={read.mode === "off" ? null : extra} />;
  const wa = <WhatsappNumberRow account={await waAsked} words={wordsFor(lang, ["phn.wa.", "wa.state."])} href={`/app/tenants/${tenantId}/integrations/whatsapp`} />;
  // the monthly rent of a number beside EVERY number offered, the first one too (owner, 17 Dec 2026: "it says included in your plan, but it is not included until they buy"): ONE price, PLAN_FACTS.extraNumber (lib/site/plans.ts, the public pricing page reads the same), taken from the credits
  const numberPrice = rupees(PLAN_FACTS.extraNumber);
  // "Refresh" (owner, 17 Dec 2026): the numbers, the business check and the lines read again without a full reload; only while something is in progress or could not be read (owner, 27 Dec 2026)
  const refresh = <RefreshNow label={t("phn.refresh")} working={t("phn.refresh.working")} done={t("phn.refresh.done")} />;
  const inProgress = (numbers: readonly OwnNumber[]) => numbers.some((n) => n.state === "getting_ready" || n.state === "kyc_pending");
  // ONE phone rule (planner, 19 Dec 2026): "On. Your assistant answers." only once C1's phone_number_state is "ready" (a working call proved it); an older API (no state) keeps the old words
  const phoneState = assistant?.phoneNumberState;
  const proven = phoneState === undefined ? undefined : phoneState === "ready";
  // C1's #1709 (app audit item 12): the next rent will not fit the balance; the API's rent, day and shortfall, written down (null = no line)
  // the amount to add is never below the smallest top-up the Add credits box accepts (review of #1713): read only when there is a line; not read = rounding only
  const topupMin = async (rent: RentDueData | null | undefined): Promise<number | null> => (rent ? getOptions(user.accessToken, tenantId).then((o) => o.customMin, () => null) : null);
  const rentLine = (rent: RentDueData | null | undefined, minRupees: number | null) =>
    rent ? (
      <div className="mt-4">
        <RentDue rent={rent} lang={lang} words={wordsFor(lang, ["cr.rent."])} minRupees={minRupees} action={<Link href={`/app/tenants/${tenantId}/billing`} prefetch={false} data-part="rent-add" className={quietButton}>{t("pick.kyc.credits.add")}</Link>} />
      </div>
    ) : null;
  // "Forward calls from your own business number", one closed row. C1's #1709 (app audit item 15): offered as soon as the API says a number takes real calls (`takes_real_calls: true`), even while the business is still being verified
  const forwardRow = (n: OwnNumber | null | undefined) => (n ? <ForwardRow words={wordsFor(lang, ["pick.s3.", "pick.co.", "lsrc.cop"], ["nrow.forward"])} number={n.number} /> : null);
  /** A business without a number: one friendly start (owner, 27 Dec 2026); the steps are behind its button. */
  // (the one call at a time is on the start card itself; lines somebody already pays for keep their own block)
  const start = async (href: string, steps: boolean) => (
    <main className={pageMain} lang={lang}>
      <PageTop title={await menuTitle("phone", lang, user.accessToken, tenantId)} sub={t("phone.sub.see")} />
      <Columns side={<>{wa}{extra && extra.overview.extra.length > 0 ? once : null}</>} foot={rules}>
        <NumberStart words={wordsFor(lang, ["nrow.start.", "pick.buy."], ["phone.none.body", "nrow.price", "pick.err.forbidden"])} price={numberPrice} href={href} owner={tenant.role === "owner"} steps={steps} />
      </Columns>
    </main>
  );
  // PHONE_PICKER (owner, 28 Nov 2026): the owner picks their own number from a list; the registration steps below stay for workspaces that are not on the picker
  if (phonePicker() !== "off") {
    // ALL the business's numbers (C1's PR 1b: a business may hold many); the steps below follow the first, the rows list every one
    const { numbers: all, rent, unread: numbersUnread } = await pickerAsked!;
    const rentMin = await topupMin(rent);
    const own = all[0] ?? null;
    // NUMBER_RENEWAL (owner, 15 Dec 2026; C1's Release D): each number's renewal, "Get another number" during the overlap, the mobile stock alert; null = the page as it was
    const plan = await planAsked!;
    const stockAlert = plan && (tenant.role === "owner" || tenant.role === "admin") ? { on: plan.stockAlertMobile, set: stockAlertAction.bind(null, tenantId) } : null;
    // NUMBER_HISTORY (C1's #1499): each kept number's history (bought on, rent, calls); none = no History section
    const history = plan ? await readHistories(user.accessToken, tenantId, plan.numbers.filter((n) => n.lifecycle !== "released").map((n) => n.id)) : {};
    // KYC_PER_CLIENT (owner, 29 Nov 2026; C1's Model B): with the picker, the business has its OWN account. No number yet = "Get a phone number" in four steps; a number (or an account started) that is not verified yet = "Verify your business". When the API
    // does not have the part (404) or the number is verified, the picker below is drawn as it was.
    const read = kycAsked ? await kycAsked : null;
    // a read that failed is not "no number" and not "nothing started" (review, 25 Dec 2026: a failed list offered buying a second number; a failed status fell to the old picker): say so, offer nothing to buy
    // the list was read and only the verification status failed: the shop's own numbers, with nothing to buy or add (review of #1781); the unread page only when the list failed or there is no number
    if (numbersUnread || read === "unread") {
      const kycOnly = !numbersUnread && all.length > 0;
      return (
        <main className={pageMain} lang={lang}>
          <PageTop title={await menuTitle("phone", lang, user.accessToken, tenantId)} sub={t("phone.sub.see")} action={refresh} />
          <p role="status" data-part="phone-unread" className="mt-4 mb-0 border-y border-line py-4 text-[15px] text-ink">
            {t(kycOnly ? "pick.unread.kyc" : "pick.unread")}
          </p>
          {kycOnly ? (
            <ul data-part="phone-unread-numbers" className={`${cardBox} m-0 mt-4 flex list-none flex-col`}>
              {all.map((n) => (
                <li key={n.number} className="border-b border-line py-3 text-base font-semibold text-ink last:border-b-0">
                  {n.display} <span className="font-normal text-muted">· {t(`pick.type.short.${n.type}` as "pick.type.short.mobile")}</span>
                </li>
              ))}
            </ul>
          ) : null}
        </main>
      );
    }
    const status = read;
    if (status && !(own && status.state === "verified")) {
      const { verify, buy } = await searchParams;
      const here = `/app/tenants/${tenantId}/phone-number`;
      const mock = kycPerClient() === "mock" || phonePicker() === "mock";
      const showBuy = !own && (buy === "1" || (status.state === "not_started" && verify !== "1"));
      const running = status.state !== "not_started" && status.state !== "verified";
      // no number and nothing started: what it gets, the price and one button; the steps come after it, as they are
      if (showBuy && buy !== "1") return start(`${here}?buy=1`, true);
      if (showBuy) {
        return (
          <main className={pageMain} lang={lang}>
            <PageTop title={t("pick.buy.title")} sub={t("pick.buy.sub")} action={running ? refresh : null} />
            <div className="mt-4">
              <PhoneBuy
                words={wordsFor(lang, ["pick."])}
                canEdit={tenant.role === "owner"}
                email={user.email}
                mock={mock}
                verifyHref={`${here}?verify=1`}
                stockAlert={stockAlert}
                actions={{ search: searchAvailableAction.bind(null, tenantId), buy: buyNumberAction.bind(null, tenantId), creditsHref: `/app/tenants/${tenantId}/billing` }}
                kycFirst
                price={numberPrice}
                kyc={{
                  status,
                  actions: {
                    status: kycStatusAction.bind(null, tenantId),
                    start: kycStartAction.bind(null, tenantId),
                    details: kycDetailsAction.bind(null, tenantId),
                    pan: kycPanAction.bind(null, tenantId),
                    gst: kycGstAction.bind(null, tenantId),
                    aadhaar: kycAadhaarAction.bind(null, tenantId),
                    submit: kycSubmitAction.bind(null, tenantId),
                    pin: kycPinAction.bind(null, tenantId),
                    cancel: kycCancelAction.bind(null, tenantId),
                    creditsHref: `/app/tenants/${tenantId}/billing`,
                    uploadUrl: `${here}/kyc-document`,
                  },
                }}
              />
            </div>
          </main>
        );
      }
      return (
        <main className={pageMain} lang={lang}>
          <PageTop title={t("pick.kyc.title")} sub={own ? undefined : t("pick.kyc.sub.none")} action={running || inProgress(all) ? refresh : null} />
          {rentLine(rent, rentMin)}
          <Columns side={<>{once}{wa}</>} foot={rules}>
            {/* no price here: until the business is verified the first month may only be held (the steps below say what is held and when it is taken) */}
            {cards(all, { kyc: status.state === "submitted" ? "checking" : "needed", fallbackPrice: null, rent, poll: ownNumberAction.bind(null, tenantId) })}
            <VerifyBusiness
              words={wordsFor(lang, ["pick."])}
              status={status}
              own={own}
              canEdit={tenant.role === "owner"}
              mock={mock}
              buyHref={`${here}?buy=1`}
              actions={{
                status: kycStatusAction.bind(null, tenantId),
                start: kycStartAction.bind(null, tenantId),
                details: kycDetailsAction.bind(null, tenantId),
                pan: kycPanAction.bind(null, tenantId),
                gst: kycGstAction.bind(null, tenantId),
                aadhaar: kycAadhaarAction.bind(null, tenantId),
                submit: kycSubmitAction.bind(null, tenantId),
                    pin: kycPinAction.bind(null, tenantId),
                    cancel: kycCancelAction.bind(null, tenantId),
                    creditsHref: `/app/tenants/${tenantId}/billing`,
                uploadUrl: `${here}/kyc-document`,
              }}
            />
            {forwardRow(all.find((n) => n.takesRealCalls === true))}
          </Columns>
        </main>
      );
    }
    const pickerActions = { search: searchNumbersAction.bind(null, tenantId), claim: claimNumberAction.bind(null, tenantId), poll: ownNumberAction.bind(null, tenantId) };
    const here = `/app/tenants/${tenantId}/phone-number`;
    const creditsHref = `/app/tenants/${tenantId}/billing`;
    // "Add another number" (C1's PR 1b): the Owner of a business that has a number and is verified chooses one more and confirms; no account or verification steps. The first month is taken from the credits when the claim starts, so the price is said before the button.
    const canAdd = own !== null && tenant.role === "owner" && (!status || status.state === "verified");
    if (canAdd && (await searchParams).add === "1") {
      return (
        <main className={pageMain} lang={lang}>
          <PageTop title={t("nrow.add.title")} sub={t("nrow.add.sub")} />
          <div className="mt-4">
            <PhonePicker words={wordsFor(lang, ["pick.", "phn.kyc.", "lsrc.cop"])} own={null} canEdit mock={phonePicker() === "mock"} price={numberPrice} charge={t("nrow.add.charge", { price: numberPrice })} creditsHref={creditsHref} actions={pickerActions} />
          </div>
          <p className="m-0 mt-4">
            <Link href={here} prefetch={false} data-part="back-to-numbers" className={quietButton}>
              {t("nrow.back")}
            </Link>
          </p>
        </main>
      );
    }
    // no number and no verification to go through: the friendly start, then the number is picked from the list
    if (!own) {
      if ((await searchParams).buy !== "1") return start(`${here}?buy=1`, false);
      return (
        <main className={pageMain} lang={lang}>
          <PageTop title={t("pick.buy.title")} sub={t("pick.sub")} />
          <div className="mt-4">
            <PhonePicker words={wordsFor(lang, ["pick.", "phn.kyc.", "lsrc.cop"])} verifyHref={`${here}?verify=1`} own={null} canEdit={tenant.role === "owner"} mock={phonePicker() === "mock"} price={numberPrice} creditsHref={creditsHref} actions={pickerActions} />
          </div>
        </main>
      );
    }
    const isOwner = tenant.role === "owner";
    const planned = plan?.numbers ?? [];
    // a further number is offered to the Owner whenever the API says one more may be added (owner, 18 Dec 2026: there is no limit of one number; 31 Dec: not only while a number is ending)
    const mayAdd = planned.length > 0 ? isOwner && plan?.canAdd === true : canAdd;
    return (
      <main className={pageMain} lang={lang}>
        <PageTop title={await menuTitle("phone", lang, user.accessToken, tenantId)} sub={t(subOf(all, answers))} action={inProgress(all) ? refresh : null} />
        {rentLine(rent, rentMin)}
        <Columns side={<>{once}{wa}</>} foot={rules}>
          {cards(
            all,
            {
              addHref: mayAdd ? `${here}?${canAdd ? "add" : "buy"}=1` : null,
              verifyHref: `${here}?verify=1`,
              rent,
              history,
              renew: isOwner ? renewalAction.bind(null, tenantId) : null,
              renewNow: isOwner && numberRenewNow() !== "off" ? renewNowAction.bind(null, tenantId) : null,
              releasePart: numberReleasePart(),
              // NUMBER_RELEASE (owner, 15 Dec 2026; C1's Release D): the Owner can give the number back; the move is for the business's first number, so it is on that card
              release: isOwner && numberRelease() !== "off" ? { number: own.number, act: releaseNumberAction.bind(null, tenantId) } : null,
              poll: pickerActions.poll,
            },
            planned,
          )}
          {forwardRow(setupDone(own) ? own : all.find((n) => setupDone(n)))}
        </Columns>
      </main>
    );
  }
  // VoiceLink only (owner, 29 Nov 2026): no registration, no city to pick, no number to give back. The number the workspace has, or one line that we set it up.
  const numberRead = await numberAsked!;
  const simpleRent = numberRead.mode === "ok" ? numberRead.rent : null;
  const simpleMin = await topupMin(simpleRent);
  const simple = numberRead.mode === "ok" ? numberRead.own : null;
  const mine = simple ? [simple] : [];
  // (no price here: this page never offers a number for one)
  const simpleCards = numberRead.mode === "unread" ? null : cards(mine, { rent: simpleRent, fallbackPrice: null });
  return (
    <main className={pageMain} lang={lang}>
      <PageTop title={await menuTitle("phone", lang, user.accessToken, tenantId)} sub={t(subOf(mine, answers))} action={numberRead.mode === "unread" || inProgress(mine) ? refresh : null} />
      {rentLine(simpleRent, simpleMin)}
      <Columns side={<>{once}{wa}</>} foot={rules}>
        {simpleCards ?? <PhoneNumberSimple words={wordsFor(lang, ["phn."])} unread={numberRead.mode === "unread"} />}
        {forwardRow(simple?.takesRealCalls === true ? simple : null)}
      </Columns>
    </main>
  );
}
