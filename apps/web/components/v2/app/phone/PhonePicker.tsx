"use client";

import { Check } from "lucide-react";
import * as React from "react";

import { NUMBER_TYPES, callsPaused, setupDone, type ClaimResult, type NumberType, type OwnNumber, type PickNumber, type Refusal, type SearchResult } from "@/lib/phone-picker/types";

import { makeT, type Words } from "../words";
import { Forwarding } from "./Forwarding";
import { KycPendingNotice } from "./KycPendingNotice";
import { NumberChoice } from "./NumberChoice";
import { cardBox } from "../Card";

/**
 * The number picker (owner, 28 Nov 2026; mock "Phone numbers"): three plain steps on the page, no card, hairlines between them. 1 Pick your number (NumberChoice: Mobile | Landline tabs, a digits box, the numbers as radio rows with "Mobile · ₹499/mo" or "Included in your plan", ONE
 * "Use this number"); 2 "We switch it on for you" (no document for a normal business number; while the phone network switches it on, which can take hours, it says so: never "ready" before a working call proved it); 3 "Keep your shop number too" (the forwarding code for the phone company). A number is always `+91 XXXXX XXXXX`; its price is ours (`price`: null = it comes with the plan). A refusal is one plain sentence under the list. The server decides; the screen only explains.
 * A number whose setup is finished (and that the page lists under "Your numbers", so `own` came with the page) folds steps 1 and 2 into one line; "Keep your shop number too" stays open (owner, 23 Dec 2026).
 */
export type PickerActions = { search: (type: NumberType, prefix: string, page: number) => Promise<SearchResult>; claim: (number: string, type: NumberType) => Promise<ClaimResult>; /** the number with these digits (a business may hold several) */ poll: (number?: string) => Promise<OwnNumber | null> };

const ERR: Record<Refusal["error"], string> = { invalid: "pick.err.prefix", forbidden: "pick.err.forbidden", step_up: "pick.err.stepup", taken: "pick.err.taken", unavailable: "pick.err.now", down: "pick.err.down", credits: "pick.err.credits" };

function Step({ n, title, state, children }: { n: number; title: string; state: "now" | "done" | "off"; children?: React.ReactNode }) {
  return (
    <li data-step={n} data-state-of={state} className="flex gap-4 border-b border-line py-5 first:pt-0 last:border-b-0 last:pb-0">
      <span aria-hidden="true" className={`grid size-7 shrink-0 place-items-center rounded-full border text-sm font-bold ${state === "now" ? "border-ink bg-ink text-surface" : state === "done" ? "border-ink text-ink" : "border-muted text-muted"}`}>
        {state === "done" ? <Check className="size-4" strokeWidth={2.4} /> : n}
      </span>
      <div className="min-w-0 flex-1">
        <h2 className={`m-0 text-[18px] leading-snug ${state === "off" ? "font-semibold text-muted" : "font-bold text-ink"}`}>{title}</h2>
        {children}
      </div>
    </li>
  );
}

export function PhonePicker({
  words,
  actions,
  own,
  canEdit,
  mock = false,
  verifyHref,
  types = NUMBER_TYPES,
  price = null,
  charge = null,
  creditsHref,
}: {
  words: Words;
  actions: PickerActions;
  own: OwnNumber | null;
  canEdit: boolean;
  mock?: boolean;
  verifyHref?: string;
  types?: readonly NumberType[];
  price?: string | null;
  /** "Add another number" (C1's PR 1b): the plain order line before the button (the API takes the first month when the claim starts, with no confirm step of its own) */
  charge?: string | null;
  /** where "Add credits" goes when a further number needs more credits */
  creditsHref?: string;
}) {
  const t = makeT(words);
  const [reload, setReload] = React.useState(0);
  const [picked, setPicked] = React.useState<PickNumber | null>(null);
  const [fail, setFail] = React.useState<Refusal | null>(null);
  const [searchFail, setSearchFail] = React.useState<Refusal | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [mine, setMine] = React.useState<OwnNumber | null>(own);

  // after a claim the number is "getting ready", and not active until the business is verified: ask again every 3 seconds (every 10 while it waits for the verification, which the worker marks within minutes;
  // every 30 while the phone network switches it on or our team looks at it, which can take hours: C1, 18 Dec 2026)
  const forwardable = setupDone(mine);
  const doneTitle = t(mine?.state === "calls_on" ? "pick.s2.on" : "pick.s2.finished");
  const slow = mine?.state === "getting_ready" && (mine.readyHint === "activation_pending" || mine.readyHint === "we_are_on_it");
  React.useEffect(() => {
    if (!mine || (mine.state !== "getting_ready" && mine.state !== "kyc_pending")) return;
    const id = setInterval(() => void actions.poll(mine.number).then((n) => n && setMine(n)), slow ? 30_000 : mine.state === "kyc_pending" ? 10_000 : 3000);
    return () => clearInterval(id);
  }, [mine, actions, slow]);

  const use = async () => {
    if (!picked) return;
    setBusy(true);
    setFail(null);
    const r = await actions.claim(picked.number, picked.type);
    setBusy(false);
    if (!r.ok) {
      if (r.error === "taken") setReload((n) => n + 1); // the list again, then the sentence under it
      setFail(r);
      return;
    }
    setMine(r.number);
  };

  const sentence = (f: Refusal): string => (f.error === "unavailable" && f.reason && f.reason !== "wallet_low" && f.reason !== "daily_limit" ? t(`pick.why.${f.reason}` as "pick.why.paused") : t(ERR[f.error] as "pick.err.down"));
  const shownFail = fail ?? searchFail;

  const start = (
    <>
      <Step n={1} title={mine ? t("pick.mine") : t("pick.s1.title")} state={mine ? "done" : "now"}>
        {mine ? (
          <>
            <p className="m-0 mt-1 text-[22px] font-semibold tabular-nums text-ink" data-part="my-number">
              {mine.display}
            </p>
            <p className="m-0 mt-1 text-[15px] text-muted" data-part="my-type">
              {t(`pick.type.short.${mine.type}` as "pick.type.short.mobile")}
            </p>
          </>
        ) : (
          <>
            <p className="m-0 mt-1 text-[15px] text-muted">{t("pick.s1.body")}</p>
            {charge ? (
              <p className="m-0 mt-2 text-[15px] font-medium text-ink" data-part="add-charge">
                {charge}
              </p>
            ) : null}
            <div className="mt-4">
              <NumberChoice
                t={t}
                search={actions.search}
                types={types}
                price={price}
                picked={picked}
                onPick={setPicked}
                nextLabel={t("pick.use")}
                onNext={() => void use()}
                busy={busy}
                canNext={canEdit}
                reload={reload}
                onFail={(f) => setSearchFail(f as Refusal | null)}
                idPrefix="pick"
                error={
                  shownFail ? (
                    <p role="alert" className="m-0 text-[15px] text-ink" data-part="pick-error" data-error={shownFail.error}>
                      {sentence(shownFail)}
                      {shownFail.error === "credits" && creditsHref ? (
                        <>
                          {" "}
                          <a href={creditsHref} data-part="add-credits" className="font-semibold text-ink underline underline-offset-4">
                            {t("pick.kyc.credits.add")}
                          </a>
                        </>
                      ) : null}
                    </p>
                  ) : null
                }
              />
            </div>
          </>
        )}
      </Step>
      <Step n={2} title={forwardable ? doneTitle : t("pick.s2.title")} state={!mine ? "off" : mine.state === "getting_ready" ? "now" : "done"}>
        <p className="m-0 mt-1 text-[15px] text-muted" data-part="ready-line">
          {!mine
            ? t("pick.s2.body")
            : mine.state === "getting_ready"
              ? t((mine.readyHint === "activation_pending" || mine.readyHint === "we_are_on_it" ? `pick.s2.getting.${mine.readyHint}` : "pick.s2.getting") as "pick.s2.getting", { number: mine.display })
              : callsPaused(mine)
                ? t("pick.paused")
                : mine.state === "kyc_pending"
                ? t("pick.s2.kyc", { number: mine.display })
                : t("pick.s2.ready", { number: mine.display })}
        </p>
      </Step>
    </>
  );
  const listed = own !== null && forwardable;

  return (
    <div className="flex max-w-3xl flex-col gap-3" data-part="phone-picker">
      {mock ? (
        <p className="m-0 text-sm text-muted" data-part="picker-test">
          {t("pick.test")}
        </p>
      ) : null}
      {listed && mine ? (
        <>
          <details data-part="setup-done" className={cardBox}>
            <summary className="min-h-11 cursor-pointer py-2 text-[17px] font-semibold text-ink">
              <Check aria-hidden="true" className="mr-2 inline size-4" strokeWidth={2.4} />
              {doneTitle}
            </summary>
            <ol className="m-0 mt-3 flex list-none flex-col p-0">{start}</ol>
          </details>
          <section data-part="forward-card" className={cardBox}>
            <h2 className="m-0 text-[18px] font-bold leading-snug text-ink">{t("pick.s3.title")}</h2>
            <p className="m-0 mt-1 text-[15px] text-muted">{t("pick.s3.body")}</p>
            <Forwarding words={words} number={mine.number} />
          </section>
        </>
      ) : (
        <ol className={`${cardBox} m-0 flex list-none flex-col`}>
          {start}
          {/* no forwarding codes for a number the API says takes no real calls yet (`takes_real_calls: false`; review of #1713); a missing field = as it was */}
          <Step n={3} title={t("pick.s3.title")} state={forwardable ? "now" : "off"}>
            {mine?.state === "kyc_pending" && verifyHref ? <KycPendingNotice words={words} verifyHref={verifyHref} /> : null}
            <p className="m-0 mt-1 text-[15px] text-muted">{t("pick.s3.body")}</p>
            {forwardable && mine ? <Forwarding words={words} number={mine.number} /> : null}
          </Step>
        </ol>
      )}
    </div>
  );
}
