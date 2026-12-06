"use client";

import * as React from "react";

import { BRAND_NAME } from "@/design/brand";
import { formReady, type Live, type LiveFail } from "@/lib/api/developer-live";

import { cardBox } from "../Card";
import { Tick } from "../ds/Tick";
import { btnMain, btnQuiet, fieldInput, fieldLabel } from "../ui";
import { makeT, type Words } from "../words";

type Ok = { ok: true; live: Live } | LiveFail;
export type LiveActions = {
  enable: (input: { contractVersion: string; declaredOn: string; operator: string; hoursEnd: string; promiseIds: string[] }) => Promise<Ok>;
  disable: () => Promise<Ok>;
};
const HOURS = ["10:00", "11:00", "12:00", "13:00", "14:00", "15:00", "16:00", "17:00", "18:00", "19:00", "20:00", "21:00"];

/**
 * "Live access" on the Keys tab (C1's developer-api.md section 6; shown only where the API has it on: staging first). A live key sends REAL leads into the real list; it can never start a call, the app's own rules still decide. The OWNER switches it on with the second factor,
 * after ticking seven plain promises and saying the day they told their phone company, the company's name and the latest calling hour; an Admin or the Owner can switch it off at any time (every live key stops at once). Nothing is stored here: the answer of the API is what is drawn.
 */
export function LiveAccess({ words, live: first, owner, actions }: { words: Words; live: Live; owner: boolean; actions: LiveActions }) {
  const t = makeT(words);
  const [live, setLive] = React.useState<Live>(first);
  // what the server says is replaced when it changes (a refresh after a save)
  // eslint-disable-next-line react-hooks/set-state-in-effect
  React.useEffect(() => setLive(first), [first]);
  const [busy, setBusy] = React.useState(false);
  const [problem, setProblem] = React.useState<string | null>(null);
  const [confirmOff, setConfirmOff] = React.useState(false);
  const [date, setDate] = React.useState("");
  const [operator, setOperator] = React.useState("");
  const [hours, setHours] = React.useState("");
  const [ticks, setTicks] = React.useState<Record<string, boolean>>({});
  const say = (f: LiveFail) => t(`dvl.fail.${f.error === "promise" ? "promise" : f.error}` as "dvl.fail.other");
  const ids = live.promiseIds; // the order the API gave
  const allTicked = ids.length > 0 && ids.every((p) => ticks[p] === true);
  const ready = formReady(live) && live.kycVerified && live.hasOwnNumber;
  const valid = ready && allTicked && /^\d{4}-\d{2}-\d{2}$/.test(date) && operator.trim().length >= 2 && HOURS.includes(hours);
  const go = async (what: () => Promise<Ok>) => {
    setBusy(true);
    setProblem(null);
    const r = await what();
    setBusy(false);
    if (r.ok) {
      setLive(r.live);
      setConfirmOff(false);
    } else setProblem(say(r));
  };
  return (
    <section className={`${cardBox} flex flex-col gap-3`} data-part="live-access" data-status={live.status} aria-label={t("dvl.title")}>
      <h2 className="m-0 text-[17px] font-semibold text-ink">{t("dvl.title")}</h2>
      <p role="status" className="m-0 text-[15px] font-semibold text-ink">
        {t(`dvl.st.${live.status}` as "dvl.st.off")}
      </p>
      <p className="m-0 text-[15px] text-muted">{t("dvl.intro")}</p>
      {live.status === "enabled" ? (
        <>
          {live.a2pOperator && live.a2pDeclaredOn && live.hoursEnd ? <p className="m-0 text-[15px] text-muted">{t("dvl.detail", { operator: live.a2pOperator, date: live.a2pDeclaredOn, hour: live.hoursEnd })}</p> : null}
          <p className="m-0 text-[15px] text-muted">{t("dvl.off.t")}</p>
        </>
      ) : null}
      {problem ? (
        <p role="alert" className="m-0 text-[15px] font-semibold text-ink">
          {problem}
        </p>
      ) : null}
      {live.status === "off" && !owner ? <p className="m-0 text-[15px] text-muted">{t("dvl.owner")}</p> : null}
      {live.status === "off" && owner ? (
        !formReady(live) ? (
          <p className="m-0 text-[15px] text-muted">{t("dvl.notready")}</p>
        ) : (
          <form
            className="flex flex-col gap-3 border-t border-line pt-3"
            onSubmit={(e) => {
              e.preventDefault();
              if (valid && live.currentContractVersion) void go(() => actions.enable({ contractVersion: live.currentContractVersion as string, declaredOn: date, operator: operator.trim(), hoursEnd: hours, promiseIds: [...ids] }));
            }}
          >
            {!live.kycVerified ? <p className="m-0 text-[15px] text-muted">{t("dvl.fail.verify")}</p> : null}
            {live.kycVerified && !live.hasOwnNumber ? <p className="m-0 text-[15px] text-muted">{t("dvl.fail.number")}</p> : null}
            <div className="grid gap-3 sm:grid-cols-3">
              <div className="flex flex-col">
                <label htmlFor="live-date" className={fieldLabel}>
                  {t("dvl.f.date")}
                </label>
                <input id="live-date" type="date" value={date} max={new Date().toISOString().slice(0, 10)} onChange={(e) => setDate(e.target.value)} className={fieldInput} />
              </div>
              <div className="flex flex-col">
                <label htmlFor="live-operator" className={fieldLabel}>
                  {t("dvl.f.operator")}
                </label>
                <input id="live-operator" lang="en" autoComplete="off" maxLength={120} value={operator} onChange={(e) => setOperator(e.target.value)} className={fieldInput} />
              </div>
              <div className="flex flex-col">
                <label htmlFor="live-hours" className={fieldLabel}>
                  {t("dvl.f.hours")}
                </label>
                <select id="live-hours" value={hours} onChange={(e) => setHours(e.target.value)} className={fieldInput}>
                  <option value="">—</option>
                  {HOURS.map((h) => (
                    <option key={h} value={h}>
                      {h}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <fieldset className="m-0 flex flex-col border-0 p-0">
              <legend className={fieldLabel}>{t("dvl.p.title")}</legend>
              {ids.map((p) => (
                <Tick key={p} label={t(`dvl.p.${p}` as "dvl.p.authorised", { brand: BRAND_NAME })} checked={ticks[p] === true} onChange={(e) => setTicks((c) => ({ ...c, [p]: e.target.checked }))} />
              ))}
            </fieldset>
            <button type="submit" disabled={busy || !valid} className={`${btnMain} self-start`}>
              {t("dvl.on")}
            </button>
          </form>
        )
      ) : null}
      {live.status !== "off" ? (
        confirmOff ? (
          <p className="m-0 flex flex-wrap items-center gap-3 text-[15px] text-muted">
            {t("dvl.off.t")}
            <button type="button" disabled={busy} className={btnMain} onClick={() => void go(() => actions.disable())}>
              {t("dvl.off.yes")}
            </button>
            <button type="button" className={btnQuiet} onClick={() => setConfirmOff(false)}>
              {t("dvl.cancel")}
            </button>
          </p>
        ) : (
          <button type="button" disabled={busy} className={`${btnQuiet} self-start`} onClick={() => setConfirmOff(true)}>
            {t("dvl.off")}
          </button>
        )
      ) : null}
    </section>
  );
}
