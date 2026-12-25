"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import * as React from "react";

import type { AccountType, KycStatus } from "@/lib/api/business-kyc";
import { NUMBER_TYPES, type NumberType, type PickNumber, type SearchResult } from "@/lib/phone-picker/types";

import { formatRupeesShort } from "@/lib/money";
import { EXTRA_NUMBER_PAISE } from "@/lib/plan/plans-v2";

import { Tick } from "../ds/Tick";
import { btnMain, btnQuiet, fieldHelp, fieldInput } from "../ui";
import { makeT, type Words } from "../words";
import { CreditsNeeded, KycInline, ReserveNote, type VerifyActions } from "./KycFlow";
import { RequiredField, describedBy } from "./kyc-field";
import { emailProblem, nameProblem } from "@/lib/phone-kyc/rules";
import { NumberChoice, type StockAlert } from "./NumberChoice";
import { Notice, Seg, Step } from "./steps";
import { prefillKey, refusalSentence } from "./kyc-shared";
import { cardBox } from "../Card";

export { prefillKey, refusalSentence };

/**
 * "Get a phone number" (KYC_PER_CLIENT with PHONE_PICKER; owner 29 Nov 2026; mock "Get a phone number"): four short steps in ONE page, open layout, one step in hand at a time. 1 Choose a number (Mobile | Landline, the first digits, the numbers: never a price);
 * 2 Your calling account (Individual | Business, full name, the e-mail you signed in with: asked once, "You cannot change these later"); 3 Verification (you verify yourself AFTER you buy; PAN and Aadhaar make you, not us, the registered owner; until it is done the
 * number cannot make calls); 4 How you will use this number (a required tick; the last button stays off until it is ticked). Nothing is bought before step 4's button. Every refusal is one plain sentence; the server decides, the screen only explains.
 */
export type BuyInput = { number: string; type: NumberType; accountType: AccountType; agree: true };
export type BuyAnswer = { ok: true; number: { number: string; display: string } } | { ok: false; error: string; reason?: string; /** `credits_needed`: what is missing, as the API says it ("₹499") */ needed?: string };
export type BuyActions = { search: (type: NumberType, prefix: string, page: number) => Promise<SearchResult>; buy: (input: BuyInput) => Promise<BuyAnswer>; /** where "Add credits" goes */ creditsHref?: string };



/** `kyc` (KYC_PER_CLIENT): the business's verification status and its actions, so step 3 can offer "Verify now" on this page. Without it step 3 only says that you verify after buying. */
export type InlineKyc = { status: KycStatus; actions: VerifyActions };

/** `kycFirst` (owner, 26 Nov 2026): verification comes BEFORE the purchase and is the only way for a new number; Buy opens only when the status is verified. false = the earlier two choices (Verify now | Verify after buying). */
export function PhoneBuy({ words, actions, canEdit, email, mock = false, verifyHref, kyc = null, kycFirst = true, types = NUMBER_TYPES, price = null, stockAlert = null }: { words: Words; actions: BuyActions; canEdit: boolean; email: string | null; mock?: boolean; verifyHref: string; kyc?: InlineKyc | null; kycFirst?: boolean; types?: readonly NumberType[]; price?: string | null; /** "Tell me when mobile numbers are available" (NUMBER_RENEWAL) */ stockAlert?: StockAlert | null }) {
  const t = makeT(words);
  const router = useRouter();
  const [now, setNow] = React.useState(1);
  const [reload, setReload] = React.useState(0);
  const [picked, setPicked] = React.useState<PickNumber | null>(null);
  // the type chosen before (review, 25 Dec 2026: it started on Individual after Business had been chosen): the server's type first, then what this tab kept from step 2 (as VerifyBusiness reads it; step 2 is not drawn before Next, so the first draw is the same)
  const [kept] = React.useState<{ accountType?: AccountType; fullName?: string }>(() => {
    try {
      const raw = typeof window === "undefined" ? null : (JSON.parse(window.sessionStorage.getItem(prefillKey()) ?? "null") as { accountType?: unknown; fullName?: unknown } | null);
      return { ...(raw?.accountType === "business" || raw?.accountType === "individual" ? { accountType: raw.accountType } : {}), ...(typeof raw?.fullName === "string" ? { fullName: raw.fullName.slice(0, 120) } : {}) };
    } catch {
      return {};
    }
  });
  const [account, setAccount] = React.useState<AccountType>(kyc?.status.accountType ?? kept.accountType ?? "individual");
  const [name, setName] = React.useState(kept.fullName ?? "");
  const [agree, setAgree] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [fail, setFail] = React.useState<{ error: string; reason?: string; needed?: string } | null>(null);
  const [searchFail, setSearchFail] = React.useState<{ error: string; reason?: string } | null>(null);
  const [nameError, setNameError] = React.useState(false);
  const first = kyc !== null && kycFirst;
  const [verifyWhen, setVerifyWhen] = React.useState<"now" | "later">(kyc && canEdit ? "now" : "later");
  const [kycState, setKycState] = React.useState<KycStatus["state"]>(kyc?.status.state ?? "not_started");
  const verified = kycState === "verified";
  // the status as the verification step last read it (the page's own may be older: a Start holds the first month)
  const [kycLive, setKycLive] = React.useState<KycStatus | null>(null);
  const kycNow = kycLive ?? kyc?.status ?? null;
  // no first month held for this shop (and the shop pays for numbers): the price leaves the credits when the number is confirmed, so it is said before the button (planner, 25 Dec 2026)
  const takenNow = kycNow ? kycNow.reserve?.state !== "held" && kycNow.holdPaise !== 0 : true;
  const nameShown = nameError && nameProblem(name) !== null;
  const accountOk = nameProblem(name) === null && emailProblem(email) === null;

  async function confirm() {
    if (!picked || !agree) return;
    setBusy(true);
    setFail(null);
    const r = await actions.buy({ number: picked.number, type: picked.type, accountType: account, agree: true });
    if (!r.ok) {
      setBusy(false);
      if (r.error === "taken") {
        setNow(1);
        setReload((n) => n + 1);
      }
      setFail({ error: r.error, reason: r.reason, needed: r.needed });
      return;
    }
    try {
      window.sessionStorage.setItem(prefillKey(), JSON.stringify({ accountType: account, fullName: name.trim() }));
    } catch {
      // a browser that keeps nothing: the verification page simply starts empty
    }
    // the button stays busy until the page has changed (review, 25 Dec 2026: it woke up after a purchase that had gone through, inviting a second press)
    router.refresh();
  }

  const state = (n: number) => (now === n ? "now" : now > n ? "done" : "off");
  const shownFail = fail ?? searchFail;
  // too few credits for the first month's hold: the same sentence and "Add credits" as the Verify page (18 Dec 2026: this page said the generic "try again")
  const error = fail?.error === "credits_needed" ? (
    <div data-part="buy-error" data-error="credits_needed" className="mt-3">
      <CreditsNeeded t={t} needed={fail.needed} href={actions.creditsHref} />
    </div>
  ) : shownFail ? (
    <p role="alert" data-part="buy-error" data-error={shownFail.error} className="m-0 mt-3 text-[15px] text-ink">
      {refusalSentence(t, shownFail.error, shownFail.reason)}
      {shownFail.reason === "kyc_required" ? (
        <>
          {" "}
          <Link href={verifyHref} prefetch={false} data-part="verify-link" className="font-semibold text-ink underline underline-offset-4">
            {t("pick.kyc.title")}
          </Link>
        </>
      ) : null}
    </p>
  ) : null;

  return (
    <div className="flex max-w-3xl flex-col gap-3" data-part="phone-buy">
      {mock ? (
        <p className="m-0 text-sm text-muted" data-part="picker-test">
          {t("pick.test")}
        </p>
      ) : null}
      {/* after "Stop and get my credits back" the server draws this page: the money that went back is said at once, not only at step 3 (review of #1781); step 3 says it itself */}
      {kyc && kycState === "not_started" && now !== 3 ? <ReserveNote t={t} status={kycNow ?? kyc.status} canEdit={canEdit} busy={busy} /> : null}
      <ol className={`${cardBox} m-0 flex list-none flex-col`}>
        <Step n={1} title={t("pick.buy.s1.t")} state={state(1)} summary={picked && now > 1 ? <span className="tabular-nums">{picked.display}</span> : undefined}>
          {now === 1 ? (
            <div className="mt-3 flex flex-col gap-4">
              <NumberChoice
                t={t}
                stockAlert={stockAlert}
                search={actions.search}
                types={types}
                price={price}
                picked={picked}
                onPick={setPicked}
                nextLabel={t("pick.next")}
                onNext={() => (setFail(null), setNow(2))}
                busy={busy}
                reload={reload}
                onFail={setSearchFail}
                error={error}
                idPrefix="buy"
              />
            </div>
          ) : null}
        </Step>
        <Step n={2} title={t("pick.buy.s2.t")} state={state(2)} summary={now > 2 ? `${t(`pick.buy.type.${account}`)} · ${name.trim()}` : undefined}>
          {now === 2 ? (
            <div className="mt-2 flex flex-col gap-4">
              <p className="m-0 text-[15px] text-muted">{t("pick.buy.s2.body")}</p>
              <Seg label={t("pick.buy.type")} value={account} options={[{ value: "individual", label: t("pick.buy.type.individual") }, { value: "business", label: t("pick.buy.type.business") }]} onChange={setAccount} />
              <div className="grid grid-cols-1 gap-4 min-[560px]:grid-cols-2">
                <RequiredField t={t} id="buy-name" label={t("pick.buy.name")} error={nameShown ? t(`pick.kyc.e.${nameProblem(name) ?? "name"}` as "pick.kyc.e.name") : null}>
                  <input id="buy-name" type="text" required aria-required="true" autoComplete="name" maxLength={120} value={name} aria-invalid={nameShown || undefined} aria-describedby={describedBy("buy-name", nameShown ? "x" : null)} onBlur={() => setNameError(true)} onChange={(e) => setName(e.target.value)} className={fieldInput} />
                </RequiredField>
                <RequiredField t={t} id="buy-email" label={t("pick.buy.email")} error={emailProblem(email) ? t(`pick.kyc.e.${emailProblem(email) ?? "email"}` as "pick.kyc.e.email") : null}>
                  <input id="buy-email" type="text" inputMode="email" required aria-required="true" readOnly value={email ?? ""} className={`${fieldInput} text-muted`} />
                </RequiredField>
              </div>
              <p className={`${fieldHelp} m-0`}>{t("pick.buy.s2.note")}</p>
              <div className="flex flex-wrap gap-3">
                <button
                  type="button"
                  data-part="next-2"
                  disabled={!accountOk}
                  onClick={() => setNow(3)}
                  className={btnMain}
                >
                  {t("pick.buy.next")}
                </button>
                <button type="button" onClick={() => setNow(1)} className={btnQuiet}>
                  {t("pick.buy.back")}
                </button>
              </div>
            </div>
          ) : null}
        </Step>
        <Step n={3} title={t("pick.buy.s3.t")} state={state(3)}>
          {now === 3 ? (
            <div className="mt-3 flex flex-col gap-4">
              {first ? (
                <div className="flex flex-col gap-2" data-part="verify-first">
                  <p className="m-0 text-[15px] text-ink">{t("pick.buy.s3.first.d")}</p>
                  <p className={`${fieldHelp} m-0`} data-part="free-things">{t("pick.buy.s3.first.free")}</p>
                </div>
              ) : kyc ? (
                <fieldset className="m-0 flex flex-col gap-3 border-0 p-0" data-part="verify-choice">
                  <legend className="sr-only">{t("pick.buy.s3.t")}</legend>
                  {(["now", "later"] as const).map((w) => (
                    <label key={w} data-choice={w} className={`flex cursor-pointer items-start gap-3 rounded-xl border p-4 ${verifyWhen === w ? "border-ink bg-surface" : "border-line bg-surface"}`}>
                      <input type="radio" name="verify-when" value={w} checked={verifyWhen === w} disabled={w === "now" && !canEdit} onChange={() => setVerifyWhen(w)} className="mt-1 size-5 shrink-0 accent-ink" />
                      <span className="min-w-0">
                        <b className="text-ink">
                          {t(`pick.buy.s3.${w}.t` as "pick.buy.s3.now.t")}
                          {w === "now" ? <span className="ml-2 text-sm font-semibold text-muted">{t("pick.buy.s3.now.tag")}</span> : null}
                        </b>
                        <span className="m-0 mt-1.5 block text-[15px] text-muted">{t(`pick.buy.s3.${w}.d` as "pick.buy.s3.now.d")}</span>
                      </span>
                    </label>
                  ))}
                </fieldset>
              ) : (
                <div className="rounded-xl border border-line bg-surface p-4" data-part="verify-box">
                  <b className="text-ink">{t("pick.buy.s3.head")}</b>
                  <p className="m-0 mt-1.5 text-[15px] text-muted">{t("pick.buy.s3.body")}</p>
                </div>
              )}
              {kyc && (first || verifyWhen === "now") ? <KycInline t={t} status={kyc.status} actions={kyc.actions} canEdit={canEdit} account={account} fullName={name.trim()} onState={setKycState} onStatus={setKycLive} /> : null}
              <div className="flex flex-wrap gap-3">
                <button type="button" data-part="next-3" disabled={(first || verifyWhen === "now") && kyc !== null && !verified} onClick={() => setNow(4)} className={btnMain}>
                  {t("pick.buy.next")}
                </button>
                <button type="button" onClick={() => setNow(2)} className={btnQuiet}>
                  {t("pick.buy.back")}
                </button>
              </div>
              {kyc && (first || verifyWhen === "now") && !verified ? <p className={`${fieldHelp} m-0`}>{t("pick.buy.s3.now.wait")}</p> : null}
            </div>
          ) : null}
        </Step>
        <Step n={4} title={t("pick.buy.s4.t")} state={state(4)}>
          {now === 4 ? (
            <div className="mt-2 flex flex-col gap-3">
              <div className="border-t border-ink">
                <Tick id="buy-agree" name="agree" checked={agree} onChange={(e) => setAgree(e.target.checked)} required aria-required="true" label={t("pick.buy.s4.ack")} />
              </div>
              {error}
              {canEdit && takenNow ? (
                <p data-part="taken-now" className="m-0 text-[15px] font-semibold text-ink">
                  {t("pick.buy.s4.taken", { price: price ?? formatRupeesShort(EXTRA_NUMBER_PAISE) })}
                </p>
              ) : null}
              {canEdit ? (
                <div className="flex flex-wrap gap-3">
                  <button type="button" data-part="confirm" disabled={busy || !agree || (first && !verified)} onClick={() => void confirm()} className={btnMain}>
                    {busy ? t("pick.buy.getting") : t("pick.buy.confirm")}
                  </button>
                  <button type="button" disabled={busy} onClick={() => setNow(3)} className={btnQuiet}>
                    {t("pick.buy.back")}
                  </button>
                </div>
              ) : (
                <Notice>{t("pick.err.forbidden")}</Notice>
              )}
            </div>
          ) : null}
        </Step>
      </ol>
    </div>
  );
}
