"use client";

import * as React from "react";

import type { PriceRowOut } from "@/lib/api/prices";
import { MAX_ROWS_PER_SAVE, PRICE_MAX_PAISE, PRICE_MIN_PAISE } from "@/lib/api/prices";
import { rupeesToPaise } from "@/lib/money";
import { useLeaveWarning } from "@/lib/use-leave-warning";

import { quietButton } from "@/components/v2/quiet-button";
import { makeT, type Words } from "../words";
import { btnMain } from "../ui";

export type PriceItem = { id: string; name: string; thumb: string | null; /** the exact price now, as typed text ("4500"), "" = none */ price: string; /** what is shown to customers when there is no exact price ("₹5,000 to ₹10,000"), else null */ band: string | null };
export type SaveOut = { ok: true; rows: PriceRowOut[]; quotesUpdated: boolean } | { ok: false; error: "mfa" | "forbidden" | "refused" | "invalid" | "down"; rows?: PriceRowOut[] };

const paiseOf = (text: string): number | null => {
  const n = rupeesToPaise(text, PRICE_MAX_PAISE);
  return n !== null && n >= PRICE_MIN_PAISE ? n : null;
};
const asText = (paise: number): string => (paise % 100 === 0 ? String(paise / 100) : (paise / 100).toFixed(2));
const chunk = <T,>(xs: readonly T[], n: number): T[][] => Array.from({ length: Math.ceil(xs.length / n) }, (_, i) => xs.slice(i * n, i * n + n));

/**
 * The price page's own rows (planner, 28 Dec 2026, point 10): the shop's items (photo, name), ONE price field each, "Save all" once with the count of what changed, a filter "Without a price", and a warning before leaving with prices not
 * saved. Prices are typed by the Owner and never filled in by a guess; a field may stay empty; a cleared field goes back to the price it had (removing a price is done on the item). One call, all or nothing, at most 100 rows: more
 * go in several calls, each with its own id kept for this exact set, so a second press after a lost answer never saves twice. Says that quotes still use the uploaded price list until the API says they follow.
 */
export function PriceRows({ words, items, save, canSave, securityHref, moreHref }: { words: Words; items: readonly PriceItem[]; save: (requestId: string, rows: { id: string; price_paise: number }[]) => Promise<SaveOut>; canSave: boolean; securityHref: string; moreHref: string | null }) {
  const t = makeT(words);
  const [base, setBase] = React.useState<Record<string, string>>(() => Object.fromEntries(items.map((i) => [i.id, i.price])));
  const [values, setValues] = React.useState<Record<string, string>>(() => Object.fromEntries(items.map((i) => [i.id, i.price])));
  const [only, setOnly] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [msg, setMsg] = React.useState<{ ok: boolean; text: string } | null>(null);
  const [marks, setMarks] = React.useState<Record<string, string>>({}); // id -> sentence
  const attempt = React.useRef<{ key: string; ids: string[]; done: number } | null>(null);

  const changed = items.filter((i) => values[i.id].trim() !== "" && values[i.id].trim() !== base[i.id]);
  const bad = changed.filter((i) => paiseOf(values[i.id]) === null);
  const noPrice = items.filter((i) => base[i.id] === "");
  useLeaveWarning(changed.length > 0 && !busy);
  const shown = only ? items.filter((i) => base[i.id] === "") : items;

  async function saveAll() {
    if (!canSave || busy || changed.length === 0 || bad.length > 0) return;
    const rows = changed.map((i) => ({ id: i.id, price_paise: paiseOf(values[i.id]) as number }));
    const parts = chunk(rows, MAX_ROWS_PER_SAVE);
    const key = JSON.stringify(rows);
    if (attempt.current?.key !== key) attempt.current = { key, ids: parts.map(() => crypto.randomUUID()), done: 0 };
    const run = attempt.current;
    setBusy(true);
    setMsg(null);
    setMarks({});
    let saved = 0;
    for (let p = run.done; p < parts.length; p++) {
      let out: SaveOut;
      try {
        out = await save(run.ids[p], parts[p]);
      } catch {
        out = { ok: false, error: "down" };
      }
      if (!out.ok) {
        if (out.error === "refused") {
          const m: Record<string, string> = {};
          for (const r of out.rows ?? []) if (r.result === "refused") m[r.id] = t(`pl.rows.reason.${["not_found", "removed", "invalid_amount"].includes(r.reason ?? "") ? r.reason : "other"}` as "pl.rows.reason.other");
          setMarks(m);
          setMsg({ ok: false, text: t("pl.rows.refused") });
        } else setMsg({ ok: false, text: t(`pl.rows.err.${out.error}` as "pl.rows.err.down") });
        break;
      }
      run.done = p + 1;
      saved += parts[p].length;
      setBase((b) => ({ ...b, ...Object.fromEntries(parts[p].map((r) => [r.id, asText(r.price_paise)])) }));
      setValues((v) => ({ ...v, ...Object.fromEntries(parts[p].map((r) => [r.id, asText(r.price_paise)])) }));
      if (p === parts.length - 1) {
        attempt.current = null;
        setMsg({ ok: true, text: `${t("pl.rows.saved", { n: saved })}${out.quotesUpdated ? "" : ` ${t("pl.rows.quotes")}`}` });
      }
    }
    setBusy(false);
  }

  if (items.length === 0)
    return (
      <p className="m-0 text-base text-muted" data-part="price-rows-none">
        {t("pl.rows.none")}
      </p>
    );
  return (
    <section data-part="price-rows" aria-labelledby="pr-h" className="flex flex-col gap-3">
      <div>
        <h2 id="pr-h" className="m-0 font-display text-2xl font-bold leading-tight text-ink">
          {t("pl.rows.title")}
        </h2>
        <p className="mt-1 text-sm text-muted">{canSave ? t("pl.rows.intro") : t("pl.rows.owner")}</p>
      </div>
      <nav className="flex flex-wrap gap-2" aria-label={t("pl.rows.title")}>
        <button type="button" aria-pressed={!only} onClick={() => setOnly(false)} className={`${quietButton} ${!only ? "border-ink" : ""}`}>
          {t("pl.rows.all", { n: items.length })}
        </button>
        <button type="button" aria-pressed={only} onClick={() => setOnly(true)} className={`${quietButton} ${only ? "border-ink" : ""}`} data-part="filter-noprice">
          {t("pl.rows.noprice", { n: noPrice.length })}
        </button>
      </nav>
      <ul className={`m-0 flex list-none flex-col border-t border-line p-0 ${changed.length > 0 || msg ? "pb-24" : ""}`} data-part="price-list-rows">
        {shown.map((i) => {
          const wrong = changed.includes(i) && paiseOf(values[i.id]) === null;
          return (
            <li key={i.id} data-row={i.id} data-changed={changed.includes(i) ? "yes" : undefined} className="flex flex-wrap items-center gap-3 border-b border-line py-2.5">
              <span className="flex size-12 shrink-0 items-center justify-center overflow-hidden rounded-lg bg-surface-2 text-[10px] text-muted">
                {i.thumb ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={i.thumb} alt="" className="size-12 object-cover" />
                ) : (
                  t("pl.rows.nophoto")
                )}
              </span>
              <span className="min-w-0 flex-1 basis-40">
                <span className="block truncate text-base font-semibold">{i.name}</span>
                {i.price === "" && i.band ? <span className="block truncate text-sm text-muted">{t("pl.rows.band", { band: i.band })}</span> : null}
                {wrong ? <span role="alert" className="block text-sm font-medium text-red-text">{t("pl.rows.bad")}</span> : null}
                {marks[i.id] ? <span role="alert" className="block text-sm font-medium text-red-text">{marks[i.id]}</span> : null}
              </span>
              <label className="flex items-center gap-1.5">
                <span className="text-base text-muted" aria-hidden="true">₹</span>
                <input
                  inputMode="decimal"
                  autoComplete="off"
                  value={values[i.id]}
                  readOnly={!canSave}
                  disabled={busy}
                  aria-label={t("pl.rows.field", { name: i.name })}
                  aria-invalid={wrong || marks[i.id] ? true : undefined}
                  onChange={(e) => setValues((v) => ({ ...v, [i.id]: e.target.value }))}
                  onBlur={() => values[i.id].trim() === "" && base[i.id] !== "" && setValues((v) => ({ ...v, [i.id]: base[i.id] }))}
                  className={`min-h-11 w-32 rounded-xl border bg-surface px-3 text-right text-base text-ink ${wrong || marks[i.id] ? "border-red-text" : "border-line"}`}
                />
              </label>
            </li>
          );
        })}
      </ul>
      {moreHref ? (
        <p className="m-0">
          <a href={moreHref} className={quietButton}>
            {t("pl.rows.more")}
          </a>
        </p>
      ) : null}
      {canSave && (changed.length > 0 || busy || msg) ? (
        <div className="sticky bottom-24 z-10 flex flex-wrap items-center gap-3 rounded-xl border border-line bg-surface p-3 md:bottom-4" data-part="price-save-bar">
          <button type="button" onClick={() => void saveAll()} disabled={busy || changed.length === 0 || bad.length > 0} className={btnMain} data-part="save-all">
            {busy ? t("pl.rows.saving") : changed.length > 0 ? t("pl.rows.save.n", { n: changed.length }) : t("pl.rows.save")}
          </button>
          {changed.length > 0 && !busy ? <span className="text-sm text-muted">{t("pl.rows.unsaved", { n: changed.length })}</span> : null}
          {msg ? (
            <span role={msg.ok ? "status" : "alert"} className={`text-sm font-medium ${msg.ok ? "text-green-text" : "text-red-text"}`}>
              {msg.text}
              {!msg.ok && msg.text === t("pl.rows.err.mfa") ? (
                <a href={securityHref} className={`${quietButton} ml-2`}>
                  {t("today.err.mfa.link")}
                </a>
              ) : null}
            </span>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
