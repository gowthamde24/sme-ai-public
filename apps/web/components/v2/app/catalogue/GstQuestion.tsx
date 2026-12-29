"use client";

import * as React from "react";

import type { GstResult, GstSummary } from "@/lib/api/prices";
import { bpsToRate } from "@/lib/gst-rate";

import { quietButton } from "@/components/v2/quiet-button";
import { btnMain, fieldHelp } from "../ui";
import { makeT, type Words } from "../words";

export type GstAnswer = "included" | "extra" | "none";
export type GstOut = { ok: true; data: GstResult } | { ok: false; error: "mfa" | "forbidden" | "rate" | "needs_rate" | "invalid" | "down" };
export type GstRun = (input: { preview: boolean; answer: GstAnswer; rate: string; replaceAnswered: boolean }) => Promise<GstOut>;

/**
 * The shop's ONE GST question (planner and C1, 28 Dec 2026, #1854): "Do your prices include GST?" with three answers, "Yes, included", "No, GST is added: __ %" (at most one decimal) and "We do not charge GST". Pressing "See what it will change" asks the
 * API for a preview (nothing is written): how many items, entries and lists it would fill. Only prices without an answer are filled; the ones that already have an answer change only when the person ticks the box "Also change the N that already have an
 * answer" (never ticked by itself). Save is offered only for the answer and choice the preview was made for. A minimum quantity is never touched. Owner only. Stands at the top of the price page and is where a held reply "gst_not_said" leads.
 */
export function GstQuestion({ words, run, canSave, securityHref, summary = null }: { words: Words; run: GstRun; canSave: boolean; securityHref: string; /** the shop's SAVED answers (GET /prices/gst), so a reload never shows a blank question over saved prices; null = the API has no such read yet */ summary?: GstSummary | null }) {
  const t = makeT(words);
  const known = summary?.answer ?? null;
  const [answer, setAnswer] = React.useState<GstAnswer | null>(known?.kind ?? null);
  const [rate, setRate] = React.useState(known && known.kind !== "none" && known.gstBps !== null ? bpsToRate(known.gstBps) : "");
  const [replace, setReplace] = React.useState(false);
  const [shown, setShown] = React.useState<GstResult | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [msg, setMsg] = React.useState<{ ok: boolean; text: string; mfa?: boolean } | null>(null);
  // after the shop has answered here, the card folds to one line ("GST: added on top, 5 %") with a Change button
  const foldOf = (a: GstAnswer, r: string): string => (a === "included" ? t("pl.gst.sum.included") : a === "none" ? t("pl.gst.sum.none") : t("pl.gst.sum.extra", { rate: r.trim().replace(",", ".").replace(/%$/, "").trim() }));
  // The card follows what is SAVED: when the page's own read says every price gives the same answer it stands folded with that answer, and it follows the next read after a change here or under "More" (the page reads again after each save).
  // `opened` = the person pressed Change. Without the read (an older API) the card folds only after a change that reached every price.
  const [opened, setOpened] = React.useState(false);
  const [localFold, setLocalFold] = React.useState<string | null>(null);
  const bySummary = summary ? (known && summary.notAnswered === 0 && summary.unclear === 0 ? foldOf(known.kind, known.gstBps !== null ? bpsToRate(known.gstBps) : "") : null) : localFold;
  const folded = opened ? null : bySummary;
  const stale = () => (setShown(null), setMsg(null));
  const what = (r: GstResult): string =>
    [
      r.catalogue > 0 ? t(r.catalogue === 1 ? "pl.gst.p.items.one" : "pl.gst.p.items", { n: r.catalogue }) : null,
      r.entries > 0 ? t(r.entries === 1 ? "pl.gst.p.entries.one" : "pl.gst.p.entries", { n: r.entries }) : null,
      r.lists > 0 ? t(r.lists === 1 ? (r.listPrices === 1 ? "pl.gst.p.lists.one1" : "pl.gst.p.lists.one") : r.listPrices === 1 ? "pl.gst.p.lists.m1" : "pl.gst.p.lists", { n: r.lists, m: r.listPrices }) : null,
    ]
      .filter(Boolean)
      .join(", ");
  async function go(preview: boolean, replaceAnswered: boolean) {
    if (!answer || busy) return;
    setBusy(true);
    setMsg(null);
    if (answer === "included" && replaceAnswered && rate.trim() === "") {
      setBusy(false);
      return setMsg({ ok: false, text: t("pl.gst.err.needs_rate") });
    }
    const r = await run({ preview, answer, rate, replaceAnswered }).catch((): GstOut => ({ ok: false, error: "down" }));
    setBusy(false);
    if (!r.ok) return setMsg({ ok: false, text: t(`pl.gst.err.${r.error}` as "pl.gst.err.down"), mfa: r.error === "mfa" });
    if (preview) return setShown(r.data);
    const c = r.data.changed;
    setShown(null);
    const real = c ? c.catalogue + c.entries + c.lists : 0;
    // folded and "saved" only after a REAL change: when nothing changed, the card stays open and says so
    if (real === 0) return setMsg({ ok: true, text: t("pl.gst.nochange") });
    setOpened(false);
    // no read: fold only when this answer now stands on EVERY price (nothing was left with an answer of its own)
    if (!summary) setLocalFold(r.data.alreadyAnswered === 0 || r.data.replaceAnswered ? foldOf(answer, rate) : null);
    setMsg({ ok: true, text: t("pl.gst.saved", { what: what({ ...r.data, catalogue: c!.catalogue, entries: c!.entries, lists: c!.lists }) || t("pl.gst.nothing") }) });
  }
  const pick = (a: GstAnswer) => (setAnswer(a), setReplace(false), stale());
  if (folded && canSave)
    return (
      <section id="gst" data-part="gst-question" data-folded="yes" aria-labelledby="gst-h" className="mb-6 flex flex-wrap items-center gap-3 rounded-xl border border-line bg-surface px-4 py-3">
        <h2 id="gst-h" className="m-0 text-base font-semibold text-ink">
          {folded}
        </h2>
        <button type="button" onClick={() => (setOpened(true), setLocalFold(null), setMsg(null))} className={quietButton} data-part="gst-change">
          {t("pl.gst.change")}
        </button>
        {msg?.ok ? (
          <p role="status" className="m-0 w-full text-sm font-medium text-green-text">
            {msg.text}
          </p>
        ) : null}
      </section>
    );
  return (
    <section id="gst" data-part="gst-question" aria-labelledby="gst-h" className="mb-6 flex flex-col gap-3 rounded-xl border border-line bg-surface p-4">
      <div>
        <h2 id="gst-h" className="m-0 font-display text-xl font-bold leading-tight text-ink">
          {t("pl.gst.title")}
        </h2>
        <p className={`${fieldHelp} mt-1`}>{canSave ? t("pl.gst.help") : t("pl.gst.owner")}</p>
      </div>
      {canSave ? (
        <>
          <fieldset className="m-0 flex flex-col gap-1.5 border-0 p-0" disabled={busy}>
            <legend className="sr-only">{t("pl.gst.title")}</legend>
            {(["included", "extra", "none"] as const).map((a) => (
              <React.Fragment key={a}>
                <label className="flex min-h-11 items-center gap-2 text-base">
                  <input type="radio" name="gst-answer" checked={answer === a} onChange={() => pick(a)} className="size-5" />
                  {t(`pl.gst.a.${a}`)}
                </label>
                {/* the rate stands directly under its answer: "No, GST is added on top" (needed) and "Yes, included" (needed for quotes, and when the box below is ticked) */}
                {(a === "extra" || a === "included") && answer === a ? (
                  <label className="ml-7 flex items-center gap-2 text-base">
                    <span>{a === "included" ? t("pl.gst.rate.quotes") : t("pl.gst.rate")}</span>
                    <input inputMode="decimal" value={rate} maxLength={6} placeholder="18" aria-label={a === "included" ? t("pl.gst.rate.quotes") : t("pl.gst.rate")} onChange={(e) => (setRate(e.target.value), setReplace(false), stale())} className="min-h-11 w-24 rounded-xl border border-line bg-surface px-3 text-right text-base" />
                    <span aria-hidden="true">%</span>
                  </label>
                ) : null}
              </React.Fragment>
            ))}
          </fieldset>
          <div className="flex flex-wrap items-center gap-2">
            <button type="button" onClick={() => void go(true, replace)} disabled={busy || answer === null} className={quietButton} data-part="gst-preview">
              {busy && !shown ? t("pl.rows.saving") : t("pl.gst.preview")}
            </button>
            {shown && what(shown) ? (
              <button type="button" onClick={() => void go(false, replace)} disabled={busy} className={btnMain} data-part="gst-save">
                {busy ? t("pl.rows.saving") : t("pl.gst.save")}
              </button>
            ) : null}
          </div>
          {summary && !folded && summary.included + summary.extra + summary.none + summary.unclear > 0 ? (
            <p data-part="gst-counts" className={`${fieldHelp} m-0`}>
              {t("pl.gst.counts", { a: summary.included, b: summary.extra, c: summary.none, d: summary.notAnswered + summary.unclear })}
            </p>
          ) : null}
          {shown ? (
            <div data-part="gst-preview-result" className="flex flex-col gap-2 text-base">
              <p className="m-0">{what(shown) ? t("pl.gst.will", { what: what(shown) }) : t("pl.gst.nothing.waiting")}</p>
              {shown.alreadyAnswered > 0 ? (
                <label className="flex min-h-11 items-center gap-2 text-sm">
                  <input type="checkbox" checked={replace} disabled={busy} onChange={(e) => (setReplace(e.target.checked), setShown(null), void go(true, e.target.checked))} className="size-5" />
                  {t("pl.gst.already", { n: shown.alreadyAnswered })}
                </label>
              ) : null}
            </div>
          ) : null}
          {msg ? (
            <p role={msg.ok ? "status" : "alert"} className={`m-0 text-sm font-medium ${msg.ok ? "text-green-text" : "text-red-text"}`}>
              {msg.text}
              {msg.mfa ? (
                <a href={securityHref} className={`${quietButton} ml-2`}>
                  {t("today.err.mfa.link")}
                </a>
              ) : null}
            </p>
          ) : null}
        </>
      ) : null}
    </section>
  );
}
