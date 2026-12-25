import { notFound, redirect } from "next/navigation";

import { readOwnCallHours } from "@/lib/limits/source";
import { ADMINS } from "@/components/v2/app/nav";
import { ApiDownV2, NotShownV2, PageTop } from "@/components/v2/app/parts";
import { pageMain } from "@/components/v2/app/ui";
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
import { moreLines, readExtraLines } from "@/lib/extra-lines/source";
import { WhoCard } from "@/components/v2/app/employees/copy/LazyCopy";
import { getCopyStart, readAnsweredLines } from "@/lib/api/employee-copy";
import { getEmployees } from "@/lib/api/employees";
import { pausedBy, rowAnswer, teamOf } from "@/lib/employees/copy";
import { answeredByAction, loadLinesAction } from "../employees/actions";
import { PLAN_FACTS, rupees } from "@/lib/site/plans";
import { readPhoneLines } from "@/lib/phone-lines/source";
import { tiles } from "@/lib/phone-lines/types";
import { callsPanel, employeeCopyScreens, extraLines, kycPerClient, phonePicker, numberRelease } from "@/lib/screens/flag";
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
import { Forwarding } from "@/components/v2/app/phone/Forwarding";
import { cardBox } from "@/components/v2/app/Card";
import { readAssistantStatus } from "@/lib/assistant-status/source";
import { menuTitle } from "../menu-title";
import { ReleaseNumber } from "@/components/v2/app/phone/ReleaseNumber";
import { MyNumbers } from "@/components/v2/app/phone/MyNumbers";
import { NumberRows } from "@/components/v2/app/phone/NumberRows";
import Link from "next/link";
import { readHistories } from "@/lib/phone-picker/history";
import { readPlan } from "@/lib/phone-picker/renewal";
import { addLineAction, cancelLineAction, keepLineAction } from "./lines-actions";
import { claimNumberAction, ownNumberAction, searchNumbersAction, releaseNumberAction, renewalAction, stockAlertAction } from "./picker-actions";
import { buyNumberAction, kycAadhaarAction, kycDetailsAction, kycGstAction, kycPanAction, kycCancelAction, kycPinAction, kycStartAction, kycStatusAction, kycSubmitAction, searchAvailableAction } from "./kyc-actions";

export const metadata = { title: `Phone numbers · ${BRAND_NAME}` };
// Per-user data from the API: never statically rendered or cached.
export const dynamic = "force-dynamic";
const LOCALE: Record<string, string> = { en: "en-IN", te: "te-IN", hi: "hi-IN", kn: "kn-IN" };

/** The line under the title: "Your assistant answers it." only while calls are on for a number; numbers with calls off or not ready, a paused business and a number another AI employee answers must not disagree with their own row. */
const subOf = (numbers: readonly OwnNumber[], answer: (n: OwnNumber) => unknown) => (numbers.length === 0 || (numbers.some((n) => n.state === "calls_on") && !numbers.some((n) => n.state === "calls_on" && answer(n))) ? ("phn.sub" as const) : ("phn.sub.off" as const));

/**
 * /app/tenants/[tenantId]/phone-number (sidebar v2, AI team > Phone number; Owner and Admin): the number the assistant calls customers from. There is no telephony yet (real calls stay off until the lawyer review and a registered
 * number), so the page says so honestly: "Not set up yet · coming soon". It shows no number, takes no input and connects nothing. The WhatsApp number is a different thing (Integrations > WhatsApp): its state is one row here, under the numbers for calls.
 */
export default async function PhoneNumberPage({ params, searchParams }: PageProps<"/app/tenants/[tenantId]/phone-number">) {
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
  if (!(ADMINS as readonly string[]).includes(tenant.role)) return <NotShownV2 tenantId={tenantId} tenantName={tenant.name} title={t("phone.title")} message={t("int.admins_only")} />;
  // the WhatsApp number too (owner, 17 Dec 2026: the page said "No phone number yet" next to a connected WhatsApp number); started now, drawn under the numbers for calls; one that cannot be read is no row
  const waAsked = getWhatsappAccount(user.accessToken, tenantId).catch((error) => (error instanceof ApiAuthError ? redirect("/login") : null));
  waAsked.catch(() => undefined); // (a sign-in redirect that lands while the page is still reading the rest is not lost: the same promise is awaited below)
  // CALLS_PANEL + PHONE_LINES_SCREENS: "Calls at once" right under "Your numbers", its own block (planner, 24 Dec 2026: the owner could not find it below forwarding and WhatsApp) (C1's GET /phone-lines); the card is not there when the flag is off
  const read = callsPanel() || extraLines() !== "off" ? await readPhoneLines(user.accessToken, tenantId).catch((error) => (error instanceof ApiAuthError ? redirect("/login") : ({ mode: "unread" } as const))) : ({ mode: "off" } as const);
  // EXTRA_LINES (26 Nov 2026): the Owner adds a line (the price shown first, paid from the credits) and cancels it; the total is the workspace's own (from the API; the test screen counts the lines it made up)
  const lines = extraLines() !== "off" && read.mode !== "off" && tenant.role === "owner" ? await readExtraLines(user.accessToken, tenantId).catch((error) => (error instanceof ApiAuthError ? redirect("/login") : ({ mode: "unread" } as const))) : ({ mode: "off" } as const);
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
  const rules = <CallingRules words={wordsFor(lang, ["calling.rules."])} open={false} own={await readOwnCallHours({ token: user.accessToken, tenantId }, wordsFor(lang, ["calling.rules."]))} />;
  const assistant = await readAssistantStatus(user.accessToken, tenantId).catch(() => null);
  // EMPLOYEE_COPY: who answers which number, right under "Your numbers"; a list that could not be read, or no number yet, is no block. The main assistant's voice (for the Hindi word form) comes with the form of a new employee
  const gone = (error: unknown): null => (error instanceof ApiAuthError ? redirect("/login") : null);
  const [answered, people, copyStart] = employeeCopyScreens()
    ? await Promise.all([readAnsweredLines(user.accessToken, tenantId).catch(gone), getEmployees(user.accessToken, tenantId).catch(gone), getCopyStart(user.accessToken, tenantId).catch(gone)])
    : [null, null, null];
  const team = people ? teamOf(people.employees, copyStart?.main.gender ?? null) : [];
  // the numbers' own rows: never "your assistant answers" while the business is paused, nor when another AI employee does
  const answer = (n: OwnNumber) => rowAnswer(n, pausedBy(assistant), people ? answered : null, team, t("emp.copy.who.other"));
  const who =
    answered && people && answered.lines.length > 0 ? (
      <div data-part="numbers-who" className="mt-4 max-w-3xl">
        <WhoCard
          words={wordsFor(lang, ["emp.copy.who.", "emp.copy.paused", "emp.err."], ["emp.lost", "emp.look", "emp.calls.cancel", "emp.default", "emp.copy.num.none"])}
          base={`/app/tenants/${tenantId}`}
          canEdit
          who={{
            lines: answered,
            team,
            actions: { answeredBy: answeredByAction.bind(null, tenantId), look: loadLinesAction.bind(null, tenantId) },
            paused: pausedBy(assistant),
            more: moreLines(lines, tenantId),
          }}
        />
      </div>
    ) : null;
  // that block already says "one call at a time": not twice
  const once =
    read.mode === "off" && who && answered?.callsAtOnce === 1 ? null : read.mode === "off" ? (
      <p data-part="one-call" className="m-0 mt-3 max-w-3xl text-[15px] font-semibold text-ink">
        {t("phn.one_call")}
      </p>
    ) : (
      <CallsAtOnce words={wordsFor(lang, ["cpn.once.", "ln."])} lines={shown} owner={tenant.role === "owner"} test={read.mode === "ok" && read.mock} extra={extra} />
    );
  const wa = <WhatsappNumberRow account={await waAsked} words={wordsFor(lang, ["phn.wa.", "wa.state."])} href={`/app/tenants/${tenantId}/integrations/whatsapp`} />;
  // the monthly rent of a number beside EVERY number offered, the first one too (owner, 17 Dec 2026: "it says included in your plan, but it is not included until they buy"): ONE price, PLAN_FACTS.extraNumber (lib/site/plans.ts, the public pricing page reads the same), taken from the credits
  const numberPrice = rupees(PLAN_FACTS.extraNumber);
  // "Refresh" (owner, 17 Dec 2026): the numbers, the business check and the lines read again without a full reload, then "Updated just now"
  const refresh = <RefreshNow label={t("phn.refresh")} working={t("phn.refresh.working")} done={t("phn.refresh.done")} />;
  // ONE phone rule (planner, 19 Dec 2026): "On. Your assistant answers." only once C1's phone_number_state is "ready" (a working call proved it); an older API (no state) keeps the old words
  const phoneState = assistant?.phoneNumberState;
  const proven = phoneState === undefined ? undefined : phoneState === "ready";
  // C1's #1709 (app audit item 12): the next rent will not fit the balance; the API's rent, day and shortfall, written down (null = no line)
  // the amount to add is never below the smallest top-up the Add credits box accepts (review of #1713): read only when there is a line; not read = rounding only
  const topupMin = async (rent: RentDueData | null | undefined): Promise<number | null> => (rent ? getOptions(user.accessToken, tenantId).then((o) => o.customMin, () => null) : null);
  const rentLine = (rent: RentDueData | null | undefined, minRupees: number | null) =>
    rent ? (
      <div className="mt-4 max-w-3xl">
        <RentDue rent={rent} lang={lang} words={wordsFor(lang, ["cr.rent."])} minRupees={minRupees} action={<Link href={`/app/tenants/${tenantId}/billing`} prefetch={false} data-part="rent-add" className="inline-flex min-h-11 items-center font-semibold text-ink underline underline-offset-4">{t("pick.kyc.credits.add")}</Link>} />
      </div>
    ) : null;
  // C1's #1709 (app audit item 15): "Keep your shop number too" as soon as the API says a number takes real calls (`takes_real_calls: true`), even while the business is still being verified; missing = as it was
  const forwardCard = (n: OwnNumber | null | undefined) =>
    n && n.takesRealCalls === true ? (
      <section data-part="forward-card" className={`${cardBox} mt-4 max-w-3xl`}>
        <h2 className="m-0 text-[18px] font-bold leading-snug text-ink">{t("pick.s3.title")}</h2>
        <p className="m-0 mt-1 text-[15px] text-muted">{t("pick.s3.body")}</p>
        <Forwarding words={wordsFor(lang, ["pick.s3.", "pick.co.", "lsrc.cop"])} number={n.number} idPrefix="fwd" />
      </section>
    ) : null;
  // PHONE_PICKER (owner, 28 Nov 2026): the owner picks their own number from a list; the registration steps below stay for workspaces that are not on the picker
  if (phonePicker() !== "off") {
    // ALL the business's numbers (C1's PR 1b: a business may hold many); the steps below follow the first, the rows list every one
    const { numbers: all, rent, unread: numbersUnread } = await readOwnAllAndRent(user.accessToken, tenantId);
    const rentMin = await topupMin(rent);
    const own = all[0] ?? null;
    // NUMBER_RENEWAL (owner, 15 Dec 2026; C1's Release D): each number's renewal, "Get another number" during the overlap, the mobile stock alert; null = the page as it was
    const plan = await readPlan(user.accessToken, tenantId);
    const stockAlert = plan && (tenant.role === "owner" || tenant.role === "admin") ? { on: plan.stockAlertMobile, set: stockAlertAction.bind(null, tenantId) } : null;
    // NUMBER_HISTORY (C1's #1499): each kept number's history (bought on, rent, calls); none = no History section
    const history = plan ? await readHistories(user.accessToken, tenantId, plan.numbers.filter((n) => n.lifecycle !== "released").map((n) => n.id)) : {};
    const myNumbers = plan && plan.numbers.length > 0 ? <MyNumbers history={history} words={wordsFor(lang, ["ren.", "hist.", "pick.err.", "pick.type.short."])} numbers={plan.numbers} canAdd={plan.canAdd} buyHref={`/app/tenants/${tenantId}/phone-number?buy=1`} owner={tenant.role === "owner"} locale={LOCALE[lang] ?? "en-IN"} renew={renewalAction.bind(null, tenantId)} /> : null;
    // KYC_PER_CLIENT (owner, 29 Nov 2026; C1's Model B): with the picker, the business has its OWN account. No number yet = "Get a phone number" in four steps; a number (or an account started) that is not verified yet = "Verify your business". When the API
    // does not have the part (404) or the number is verified, the picker below is drawn as it was.
    const read = kycPerClient() !== "off" ? await readStatusOrUnread(user.accessToken, tenantId) : null;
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
            <ul data-part="phone-unread-numbers" className={`${cardBox} m-0 mt-4 flex max-w-3xl list-none flex-col`}>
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
      if (showBuy) {
        return (
          <main className={pageMain} lang={lang}>
            {/* the page's name is the menu's ("Phone numbers"), with one line on what the number is (owner, 15 Dec 2026) */}
            <PageTop title={await menuTitle("phone", lang, user.accessToken, tenantId)} sub={t("phone.sub.see")} action={refresh} />
            {/* no number yet: what it is needed for, and what works without one (C1, 15 Dec 2026: there is no shared line for test calls) */}
            <section data-part="no-number" className="mt-4 border-y border-line py-4">
              <h2 className="m-0 text-base font-semibold text-ink">{t("phone.none.title")}</h2>
              <p className="mt-1 mb-0 text-[15px] text-muted">{t("phone.none.body")}</p>
            </section>
            {once}
            <h2 className="mt-6 mb-0 text-lg font-semibold text-ink">{t("pick.buy.title")}</h2>
            <p className="mt-1 mb-0 text-[15px] text-muted">{t("pick.buy.sub")}</p>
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
            {wa}
            <div className="mt-6 flex min-w-0 flex-col gap-4">{rules}</div>
          </main>
        );
      }
      return (
        <main className={pageMain} lang={lang}>
          <PageTop title={t("pick.kyc.title")} sub={own ? `${own.display} · ${t(`pick.type.short.${own.type}` as "pick.type.short.mobile")}` : t("pick.kyc.sub.none")} action={refresh} />
          {rentLine(rent, rentMin)}
          {once}
          {who}
          <div className="mt-4">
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
          </div>
          {forwardCard(all.find((n) => n.takesRealCalls === true))}
          {wa}
          <div className="mt-6 flex min-w-0 flex-col gap-4">{rules}</div>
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
          <PageTop title={t("nrow.add.title")} sub={t("nrow.add.sub")} action={refresh} />
          <div className="mt-4">
            <PhonePicker words={wordsFor(lang, ["pick.", "phn.kyc.", "lsrc.cop"])} own={null} canEdit mock={phonePicker() === "mock"} price={numberPrice} charge={t("nrow.add.charge", { price: numberPrice })} creditsHref={creditsHref} actions={pickerActions} />
          </div>
          <p className="m-0 mt-4">
            <Link href={here} prefetch={false} data-part="back-to-numbers" className="inline-flex min-h-11 items-center text-[15px] font-semibold text-ink underline underline-offset-4">
              {t("nrow.back")}
            </Link>
          </p>
        </main>
      );
    }
    // setup finished: the number and where it stands come first, then the finished steps in one line and "Keep your shop number too" (owner, 23 Dec 2026: the number showed twice)
    const done = setupDone(own);
    const rows = myNumbers ?? <NumberRows words={wordsFor(lang, ["nrow.", "phn.calls", "pick.type.short."])} numbers={all} addHref={canAdd ? `${here}?add=1` : null} locale={LOCALE[lang] ?? "en-IN"} fallbackPrice={numberPrice} proven={proven} answer={answer} after={once} />;
    return (
      <main className={pageMain} lang={lang}>
        <PageTop title={await menuTitle("phone", lang, user.accessToken, tenantId)} sub={t(done ? subOf(all, answer) : "pick.sub")} action={refresh} />
        {rentLine(rent, rentMin)}
        {done ? rows : null}
        {/* "How many calls at the same time" sits inside "Your numbers", under the number and above "Add another number" (planner, 24 Dec 2026); with no number yet it stands on its own */}
        {done && (myNumbers || all.length === 0) ? once : null}
        {done ? who : null}
        <div className="mt-4">
          <PhonePicker
            words={wordsFor(lang, ["pick.", "phn.kyc.", "lsrc.cop"])}
            verifyHref={`${here}?verify=1`}
            own={own}
            canEdit={tenant.role === "owner"}
            mock={phonePicker() === "mock"}
            price={numberPrice}
            creditsHref={creditsHref}
            actions={pickerActions}
          />
        </div>
        {done ? null : rows}
        {!done && (myNumbers || all.length === 0) ? once : null}
        {done ? null : who}
        {wa}
        <div className="mt-4">{rules}</div>
        {/* NUMBER_RELEASE (owner, 15 Dec 2026; C1's Release D): the Owner can give the number back, at the bottom of the page */}
        {own && tenant.role === "owner" && numberRelease() !== "off" ? <ReleaseNumber words={wordsFor(lang, ["rel.", "pick.err."])} display={own.display} release={releaseNumberAction.bind(null, tenantId)} /> : null}
      </main>
    );
  }
  // VoiceLink only (owner, 29 Nov 2026): no registration, no city to pick, no number to give back. The number the workspace has, or one line that we set it up.
  const numberRead = await readNumber(user.accessToken, tenantId);
  const simpleRent = numberRead.mode === "ok" ? numberRead.rent : null;
  const simpleMin = await topupMin(simpleRent);
  return (
    <main className={pageMain} lang={lang}>
      <PageTop title={await menuTitle("phone", lang, user.accessToken, tenantId)} sub={t(subOf(numberRead.mode === "ok" && numberRead.own ? [numberRead.own] : [], answer))} action={refresh} />
      {rentLine(simpleRent, simpleMin)}
      <PhoneNumberSimple words={wordsFor(lang, ["phn.", "pick.type.short.", "pick.paused"])} own={numberRead.mode === "ok" ? numberRead.own : null} unread={numberRead.mode === "unread"} proven={proven} answer={answer} />
      {once}
      {who}
      {forwardCard(numberRead.mode === "ok" ? numberRead.own : null)}
      {wa}
      <div className="mt-4">{rules}</div>
    </main>
  );
}
