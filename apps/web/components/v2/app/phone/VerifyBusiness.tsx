"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import * as React from "react";

import type { AccountType, KycStatus } from "@/lib/api/business-kyc";
import type { KycResult } from "@/lib/phone-kyc/source";
import { callsPaused, type OwnNumber } from "@/lib/phone-picker/types";

import { formatRupeesShort } from "@/lib/money";
import { EXTRA_NUMBER_PAISE } from "@/lib/plan/plans-v2";

import { btnMain, fieldHelp } from "../ui";
import { makeT, type Words } from "../words";
import { CreditsNeeded, Flow, HoldShort, LivePhotoStep, Refusal, withPhoto, ReserveNote, holdShort, type Fail, type VerifyActions } from "./KycFlow";
import { prefillKey } from "./kyc-shared";
import { Notice, Seg, Step } from "./steps";
import { cardBox } from "../Card";

/**
 * "Verify your business" (KYC_PER_CLIENT; owner 29 Nov 2026; mock "Verify your business"): where the business's own phone account stands, as four steps (Number chosen, Calling account, Verify with PAN and Aadhaar, Ready to call), a neutral line that says what is
 * missing, and "Start verification", which opens the real steps one at a time: the details, PAN, Aadhaar (the link opens on the person's OWN phone: it is them, not us, who confirm it), the GST number and certificate for a business, then "Send for checking". A refusal is
 * one plain sentence. Documents go through our server to the phone service and are not kept; the numbers (PAN, GSTIN) are not kept either. The status is read again every few seconds while the check runs.
 */
export type { VerifyActions } from "./KycFlow";

/**
 * The warning over the steps while a number is not verified (review of #1713): "Calls to it are answered already" only when nothing speaks against it (the API sends no `takes_real_calls`, the words as they were);
 * `takes_real_calls: false` = calls to it are not answered yet (paused while the business is checked, or off); `true` = it is ready to take calls (never "answered": that needs a working call).
 */
const blockedKey = (own: OwnNumber): string => (callsPaused(own) ? "pick.paused" : own.takesRealCalls === false ? "pick.kyc.blocked.off" : own.takesRealCalls === true ? "pick.kyc.blocked.ready" : "pick.kyc.blocked");

type Kept = { accountType?: AccountType; fullName?: string };
const readKept = (): string | null => {
  try {
    return window.sessionStorage.getItem(prefillKey());
  } catch {
    return null;
  }
};
// the tab's own writes do not fire "storage"; the kept choice is also held in state (`chosen`), so only other tabs need to be heard
const onStorage = (changed: () => void): (() => void) => {
  window.addEventListener("storage", changed);
  return () => window.removeEventListener("storage", changed);
};
const parseKept = (raw: string | null): Kept | null => {
  if (!raw) return null;
  try {
    const v = JSON.parse(raw) as { accountType?: unknown; fullName?: unknown } | null;
    if (!v || typeof v !== "object") return null;
    return { ...(v.accountType === "business" || v.accountType === "individual" ? { accountType: v.accountType } : {}), ...(typeof v.fullName === "string" ? { fullName: v.fullName.slice(0, 120) } : {}) };
  } catch {
    return null;
  }
};

export function VerifyBusiness({ words, status: first, own, canEdit, actions, buyHref, mock = false }: { words: Words; status: KycStatus; own: OwnNumber | null; canEdit: boolean; actions: VerifyActions; buyHref: string; mock?: boolean }) {
  const t = makeT(words);
  const router = useRouter();
  const [status, setStatus] = React.useState(first);
  const [open, setOpen] = React.useState(first.state === "created" || first.state === "in_progress");
  const [busy, setBusy] = React.useState(false);
  const [fail, setFail] = React.useState<Fail | null>(null);
  // What this tab kept (the type and the name from step 2) is drawn only once the page is in the browser: the server never sees the tab's storage, so the first draw is the same on both sides (review of #1778)
  const keptRaw = React.useSyncExternalStore(onStorage, readKept, () => null);
  const kept = React.useMemo(() => parseKept(keptRaw), [keptRaw]);
  // The type chosen in step 2 is kept once Start went through (owner's real shop, 24 Dec 2026: "Business" was chosen, the API has no type until the details are saved, and the details form took "Individual").
  // It is kept in this tab too, so a reload between Start and the details still knows it; with nothing known the details step asks again (never "Individual" by default).
  const [chosen, setChosen] = React.useState<AccountType | null>(null);
  const prefill = React.useMemo(() => (chosen ? { ...(kept ?? {}), accountType: chosen } : kept), [chosen, kept]);
  const [picked, setType] = React.useState<AccountType | null>(null);
  const type: AccountType = picked ?? first.accountType ?? kept?.accountType ?? "individual";
  const remember = (choice: AccountType) => {
    setChosen(choice);
    try {
      window.sessionStorage.setItem(prefillKey(), JSON.stringify({ ...(kept ?? {}), accountType: choice }));
    } catch {
      // a tab without storage: the choice still holds until the page is left
    }
  };
  const known: AccountType | null = status.accountType ?? prefill?.accountType ?? null;

  const [photoAsks, setPhotoAsks] = React.useState(0);
  // every step sent counts twice (start and end): a status read asked for before the last step ended is dropped (review, 25 Dec 2026)
  const runs = React.useRef(0);
  const run = async (go: () => Promise<KycResult>) => {
    runs.current += 1;
    setBusy(true);
    setFail(null);
    // a lost connection: busy clears (Stop too), what was typed stays, the sentence says try again; a step that throws at once never leaves the buttons blocked (try/finally)
    let r: KycResult;
    try {
      r = await go();
    } catch {
      r = { ok: false, error: "down" };
    } finally {
      runs.current += 1;
      setBusy(false);
    }
    if (!r.ok) {
      // the phone service asks for the live photo although the status names none (an API without live_photo): the photo step is offered from now on
      if (r.reason === "live_photo_needed") setPhotoAsks((n) => n + 1);
      setFail({ error: r.error, reason: r.reason, missing: r.missing, fieldReasons: r.fieldReasons });
      return null;
    }
    setStatus(r.data);
    return r.data;
  };
  const shown = withPhoto(status, photoAsks > 0);

  // The page follows the server, never an old form (owner, 18 Dec 2026: our team fixed the business's account and the page kept the empty "Calling account" step until Refresh). Until it is verified it asks
  // again: every 10 s while the check runs, 15 s while we set up the line at the phone service (C1's `waiting_for_line`), 30 s otherwise; and at once when the person comes back to the tab. A new answer is
  // drawn only when the server's state or step moved (a repeat of the same answer changes nothing on the screen), and never while a step is being sent.
  const busyRef = React.useRef(busy);
  React.useEffect(() => {
    busyRef.current = busy;
  }, [busy]);
  React.useEffect(() => {
    if (status.state === "verified") return;
    let live = true;
    const ask = () => {
      if (busyRef.current || runs.current % 2 === 1) return;
      const at = runs.current;
      void actions.status().then((s) => {
        if (!live || !s || busyRef.current || runs.current !== at) return;
        // the whole answer is compared (a photo rejected, a PAN mismatch, a reason, the reserve or the missing papers is drawn at once, not after a reload; review, 25 Dec 2026)
        setStatus((was) => (JSON.stringify(was) === JSON.stringify(s) ? was : s));
        if (s.state === "verified") router.refresh();
      });
    };
    const id = setInterval(ask, status.state === "submitted" ? 10_000 : status.state === "waiting_for_line" ? 15_000 : 30_000);
    const back = () => (document.visibilityState === "visible" ? ask() : undefined);
    document.addEventListener("visibilitychange", back);
    window.addEventListener("focus", back);
    return () => {
      live = false;
      clearInterval(id);
      document.removeEventListener("visibilitychange", back);
      window.removeEventListener("focus", back);
    };
  }, [status.state, actions, router]);

  const started = status.state !== "not_started";
  const verified = status.state === "verified";
  const submitted = status.state === "submitted";
  const stuck = status.state === "stuck";
  const waitingLine = status.state === "waiting_for_line";
  const working = started && !verified && !submitted && !stuck && !waitingLine;
  const chip = verified ? "done" : submitted || waitingLine ? "checking" : stuck ? "stuck" : "waiting";

  return (
    <div className="flex max-w-3xl flex-col gap-4" data-part="verify" data-state={status.state}>
      {mock ? (
        <p className="m-0 text-sm text-muted" data-part="kyc-test">
          {t("pick.kyc.test")}
        </p>
      ) : null}
      {/* the same person's verification from their other business is used again (C1's `pan_reused`): nothing to do again */}
      {status.reason === "pan_reused" ? <Notice part="verify-reused">{t("pick.kyc.reused")}</Notice> : null}
      {verified ? <Notice part="verify-note">{t("pick.kyc.verified")}</Notice> : own ? <Notice warn part="verify-note">{t(blockedKey(own))}</Notice> : <Notice part="verify-note">{t("pick.kyc.nonumber")}</Notice>}
      <ol className={`${cardBox} m-0 flex list-none flex-col`}>
        <Step n={1} title={own ? t("pick.kyc.s1.t") : t("pick.kyc.s1.todo")} state={own ? "done" : "now"} summary={own ? t("pick.kyc.s1.body", { number: own.display }) : undefined}>
          {own ? null : (
            <p className="m-0 mt-2">
              <Link href={buyHref} prefetch={false} className="inline-flex min-h-11 items-center font-semibold text-ink underline underline-offset-4">
                {t("pick.kyc.s1.link")}
              </Link>
            </p>
          )}
        </Step>
        <Step n={2} title={t("pick.kyc.s2.t")} state={started ? "done" : "now"} summary={started && known ? t(`pick.buy.type.${known}`) : undefined}>
          {started ? null : (
            <div className="mt-3 flex flex-col gap-4">
              <p className="m-0 text-[15px] text-muted">{t("pick.buy.s2.body")}</p>
              <Seg label={t("pick.buy.type")} value={type} options={[{ value: "individual", label: t("pick.buy.type.individual") }, { value: "business", label: t("pick.buy.type.business") }]} onChange={setType} disabled={busy} />
              {/* too few credits for the hold: the sentence and Add credits, and Start stays (a top-up made elsewhere is not seen here until the next read; the server's 402 still refuses a Start that cannot be paid; review of #1713) */}
              {canEdit && holdShort(status) !== null ? <HoldShort t={t} holdPaise={holdShort(status) as number} href={actions.creditsHref} /> : null}
              {canEdit ? (
                <div>
                  <button type="button" data-part="start-account" disabled={busy} onClick={() => void run(() => actions.start(type)).then((s) => s && (remember(type), setOpen(true)))} className={btnMain}>
                    {t("pick.kyc.start")}
                  </button>
                </div>
              ) : null}
              {/* every refusal of Start is said (review, 25 Dec 2026: e-mail in use, the service down, a second code showed nothing) */}
              {fail?.error === "credits_needed" ? <CreditsNeeded t={t} needed={fail.needed} href={actions.creditsHref} /> : fail ? <Refusal t={t} fail={fail} /> : null}
              {/* after "Stop and get my credits back": the money that went back is said here too */}
              <ReserveNote t={t} status={status} canEdit={canEdit} busy={busy} />
              {/* nothing is held (the API's hold_paise is 0, e.g. a free shop): no line about a hold */}
              {status.holdPaise === 0 ? null : <p className={`${fieldHelp} m-0`}>{t("pick.kyc.reserve.note", { price: formatRupeesShort(EXTRA_NUMBER_PAISE) })}</p>}
            </div>
          )}
        </Step>
        <Step n={3} title={t("pick.kyc.s3.t")} state={verified || submitted ? "done" : working || stuck || waitingLine ? "now" : "off"}>
          {working || stuck ? <p className="m-0 mt-1 text-[15px] text-muted">{t(known === "business" ? "pick.kyc.s3.body.business" : "pick.kyc.s3.body")}</p> : null}
          {working && canEdit ? (
            open ? (
              <Flow t={t} status={shown} photoAsks={photoAsks} actions={actions} prefill={prefill} busy={busy} run={run} fail={fail} setFail={setFail} refresh={setStatus} />
            ) : (
              <div className="mt-3">
                <button type="button" data-part="start-verification" onClick={() => setOpen(true)} className={btnMain}>
                  {t("pick.kyc.start")}
                </button>
              </div>
            )
          ) : null}
          {working && !canEdit ? <p className="m-0 mt-2 text-[15px] text-muted">{t("pick.err.forbidden")}</p> : null}
          {started ? <div className="mt-2"><ReserveNote t={t} status={status} canEdit={canEdit} busy={busy} onCancel={actions.cancel ? () => void run(actions.cancel as () => Promise<KycResult>) : undefined} /></div> : null}
          {/* a refusal outside the open steps (Stop refused, or the steps not open): said here, never lost */}
          {started && fail && !(working && canEdit && open) ? <div className="mt-2"><Refusal t={t} fail={fail} /></div> : null}
          {waitingLine ? (
            <p role="status" data-part="waiting-line" className="m-0 mt-2 text-[15px] text-muted">
              {t("pick.kyc.waiting")}
            </p>
          ) : null}
          {stuck ? (
            <p role="status" data-part="stuck" className="m-0 mt-2 text-[15px] text-ink">
              {t("pick.kyc.err.stuck")}
            </p>
          ) : null}
        </Step>
        <Step n={4} title={t("pick.kyc.s4.t")} state={verified ? "done" : submitted ? "now" : "off"}>
          <p className="m-0 mt-1 text-[15px] text-muted">{verified ? t("pick.kyc.s4.done") : submitted ? t("pick.kyc.s4.checking") : t("pick.kyc.s4.body")}</p>
          {/* the live photo (selfie), VoiceLink's last step, also after the papers were sent: the shop is not held up while it is checked */}
          {(submitted || waitingLine || verified) && shown.livePhoto && canEdit ? (
            <div className="mt-3 flex flex-col gap-2">
              <LivePhotoStep t={t} photo={shown.livePhoto} asks={photoAsks} uploadUrl={actions.uploadUrl} busy={busy} run={run} />
            </div>
          ) : null}
        </Step>
      </ol>
      <p data-part="verify-chip" data-chip={chip} className="m-0 inline-flex items-center gap-2 text-sm font-semibold text-ink">
        <span aria-hidden="true" className={`size-2 rounded-full ${chip === "done" ? "bg-green-text" : chip === "waiting" ? "bg-brand-text" : "bg-muted"}`} />
        {t(`pick.kyc.chip.${chip}`)}
      </p>
    </div>
  );
}

