"use client";

import * as React from "react";

import { COMPLAINT_KINDS, complaintLevel, type ComplaintAnswer, type ComplaintKind } from "@/lib/calls/complaints";

import { alertBox, btnMain, btnQuiet, fieldHelp, okBox, warnBox } from "../../ui";
import { makeT, type Words } from "../../words";

export type ReportComplaint = (kind: ComplaintKind) => Promise<{ ok: true; answer: ComplaintAnswer } | { ok: false; error: string }>;

/**
 * "Report a complaint" on a finished call (call compliance, 25 Nov 2026 opinion; Owner and Admin). Who told the business: the person, the phone company or the regulator. It only RECORDS it: five complaints in ten days pause the real
 * outbound calls by themselves, three give a warning, and the screen says so before and after. The button waits while it records (a second press would count twice); a failure that may have saved it says so and asks for a reload,
 * never "Nothing was changed". After one is recorded for this call the form is gone and the result stays.
 */
export function ComplaintBox({ words, report }: { words: Words; report: ReportComplaint }) {
  const t = makeT(words);
  const [open, setOpen] = React.useState(false);
  const [kind, setKind] = React.useState<ComplaintKind | null>(null);
  const [busy, startBusy] = React.useTransition();
  const [answer, setAnswer] = React.useState<ComplaintAnswer | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const send = () => {
    if (!kind || busy) return;
    setError(null);
    startBusy(async () => {
      const out = await report(kind).catch(() => ({ ok: false as const, error: "unconfirmed" }));
      if (out.ok) {
        setAnswer(out.answer);
        setOpen(false);
      } else setError(out.error);
    });
  };
  const level = answer ? complaintLevel(answer) : null;
  return (
    <div className="flex flex-col gap-2 px-[18px] pb-4" data-part="complaint">
      {answer ? (
        <div data-level={level} role={level === "recorded" ? "status" : "alert"} className={level === "paused" ? alertBox + " !mt-0" : level === "warn" ? warnBox + " !mt-0" : okBox + " !mt-0"}>
          <p className="m-0">{answer.complaints10d === 1 ? t("cpl.done.one") : t("cpl.done", { n: answer.complaints10d })}</p>
          {level === "warn" ? <p className="m-0 mt-1 font-normal">{t("cpl.warn")}</p> : null}
          {level === "paused" ? <p className="m-0 mt-1 font-normal">{t("cpl.paused", { n: answer.complaints10d })}</p> : null}
        </div>
      ) : open ? (
        <div role="group" aria-labelledby="cpl-h" className="flex flex-col gap-2 rounded-xl border border-line bg-surface-2 p-3" data-part="complaint-form">
          <p id="cpl-h" className="m-0 text-[15px] font-semibold text-ink">{t("cpl.who")}</p>
          <div role="radiogroup" aria-labelledby="cpl-h" className="flex flex-col gap-1.5">
            {COMPLAINT_KINDS.map((k) => (
              <button key={k} type="button" role="radio" aria-checked={kind === k} disabled={busy} onClick={() => setKind(k)} className={`min-h-[44px] rounded-md border px-3 py-1 text-left text-[14px] font-semibold ${kind === k ? "border-ink bg-ink text-bg" : "border-edge bg-surface text-ink hover:bg-surface-2"} disabled:opacity-60`}>
                {kind === k ? <span aria-hidden="true">✓ </span> : null}
                {t(`cpl.kind.${k}`)}
              </button>
            ))}
          </div>
          <p className={`${fieldHelp} m-0`} data-part="complaint-rule">{t("cpl.rule")}</p>
          {error ? (
            <p role="alert" className={`${alertBox} m-0`} data-part="complaint-error">
              {t(`cpl.err.${error}`) === `cpl.err.${error}` ? t("cpl.err.refused") : t(`cpl.err.${error}`)}
            </p>
          ) : null}
          <div className="flex flex-wrap gap-2">
            <button type="button" data-part="complaint-send" disabled={!kind || busy} onClick={send} className={btnMain}>
              {busy ? t("cpl.recording") : t("cpl.record")}
            </button>
            <button type="button" disabled={busy} onClick={() => (setOpen(false), setError(null))} className={btnQuiet}>{t("cpl.cancel")}</button>
            {error === "unconfirmed" ? (
              <button type="button" onClick={() => window.location.reload()} className={btnQuiet}>{t("li.reload")}</button>
            ) : null}
          </div>
        </div>
      ) : (
        <div>
          <button type="button" data-part="complaint-open" aria-expanded={false} onClick={() => setOpen(true)} className={btnQuiet}>{t("cpl.open")}</button>
        </div>
      )}
    </div>
  );
}
