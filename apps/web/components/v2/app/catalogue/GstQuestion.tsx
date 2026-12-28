"use client";

import * as React from "react";

import type { GstResult } from "@/lib/api/prices";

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
export function GstQuestion({ words, run, canSave, securityHref }: { words: Words; run: GstRun; canSave: boolean; securityHref: string }) {
  const t = makeT(words);
  const [answer, setAnswer] = React.useState<GstAnswer | null>(null);
  const [rate, setRate] = React.useState("");
  const [replace, setReplace] = React.useState(false);
  const [shown, setShown] = React.useState<GstResult | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [msg, setMsg] = React.useState<{ ok: boolean; text: string; mfa?: boolean } | null>(null);
  // after the shop has answered here, the card folds to one line ("GST: added on top, 5 %") with a Change button
  const [folded, setFolded] = React.useState<string | null>(null);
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
    const r = await run({ preview, answer, rate, replaceAnswered }).catch((): GstOut => ({ ok: false, error: "down" }));
    setBusy(false);
    if (!r.ok) return setMsg({ ok: false, text: t(`pl.gst.err.${r.error}` as "pl.gst.err.down"), mfa: r.error === "mfa" });
    if (preview) return setShown(r.data);
    const c = r.data.changed;
    setShown(null);
    setFolded(answer === "included" ? t("pl.gst.sum.included") : answer === "none" ? t("pl.gst.sum.none") : t("pl.gst.sum.extra", { rate: rate.trim().replace(",", ".").replace(/%$/, "").trim() }));
    setMsg({ ok: true, text: t("pl.gst.saved", { what: c ? what({ ...r.data, catalogue: c.catalogue, entries: c.entries, lists: c.lists }) || t("pl.gst.nothing") : what(r.data) || t("pl.gst.nothing") }) });
  }
  const pick = (a: GstAnswer) => (setAnswer(a), stale());
  if (folded && canSave)
    return (
      <section id="gst" data-part="gst-question" data-folded="yes" aria-labelledby="gst-h" className="mb-6 flex flex-wrap items-center gap-3 rounded-xl border border-line bg-surface px-4 py-3">
        <h2 id="gst-h" className="m-0 text-base font-semibold text-ink">
          {folded}
        </h2>
        <button type="button" onClick={() => (setFolded(null), setMsg(null))} className={quietButton} data-part="gst-change">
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
                {/* the rate stands directly under "No, GST is added on top" */}
                {a === "extra" && answer === "extra" ? (
                  <label className="ml-7 flex items-center gap-2 text-base">
                    <span>{t("pl.gst.rate")}</span>
                    <input inputMode="decimal" value={rate} maxLength={6} placeholder="18" aria-label={t("pl.gst.rate")} onChange={(e) => (setRate(e.target.value), stale())} className="min-h-11 w-24 rounded-xl border border-line bg-surface px-3 text-right text-base" />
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
            {shown ? (
              <button type="button" onClick={() => void go(false, replace)} disabled={busy} className={btnMain} data-part="gst-save">
                {busy ? t("pl.rows.saving") : t("pl.gst.save")}
              </button>
            ) : null}
          </div>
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
