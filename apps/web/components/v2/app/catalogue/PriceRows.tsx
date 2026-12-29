"use client";

import * as React from "react";

import type { PriceRowOut, QuotesInfo } from "@/lib/api/prices";
import { MAX_ROWS_PER_SAVE, PRICE_MAX_PAISE, PRICE_MIN_PAISE } from "@/lib/api/prices";
import { bpsToRate, rateToBps } from "@/lib/gst-rate";
import { rupeesToPaise } from "@/lib/money";
import { useLeaveWarning } from "@/lib/use-leave-warning";

import { quietButton } from "@/components/v2/quiet-button";
import { makeT, type Words } from "../words";
import { btnMain } from "../ui";

/** The saved GST rate (basis points), "price includes GST" and smallest quantity of an item (null = not set). Present only when the API sends all three. */
export type ItemFields = { gstBps: number | null; gstIncluded: boolean | null; minQty: number | null };
export type PriceItem = { id: string; name: string; thumb: string | null; /** the exact price now, as typed text ("4500"), "" = none */ price: string; /** what is shown to customers when there is no exact price ("₹5,000 to ₹10,000"), else null */ band: string | null; /** the saved "More" fields: no key from the API = no "More" on this row (never empty fields that look like "not set") */ fields?: ItemFields };
export type FieldRowIn = { id: string; gst_bps?: number | null; gst_included?: boolean | null; min_qty?: number | null };
export type SaveOut = { ok: true; rows: PriceRowOut[]; quotes: QuotesInfo } | { ok: false; error: "mfa" | "forbidden" | "refused" | "invalid" | "down"; rows?: PriceRowOut[] };
type Typed = { rate?: string; inc?: "" | "yes" | "no"; min?: string };

const paiseOf = (text: string): number | null => {
  const n = rupeesToPaise(text, PRICE_MAX_PAISE);
  return n !== null && n >= PRICE_MIN_PAISE ? n : null;
};
const asText = (paise: number): string => (paise % 100 === 0 ? String(paise / 100) : (paise / 100).toFixed(2));
const chunk = <T,>(xs: readonly T[], n: number): T[][] => Array.from({ length: Math.ceil(xs.length / n) }, (_, i) => xs.slice(i * n, i * n + n));
/** The quote store's answers of two calls as one: what the earlier call said stays unless the later call touched that item (then the later answer is the truth for it); "quotes off" from either call wins. */
const mergeQuotes = (a: QuotesInfo | null, b: QuotesInfo, touched: readonly string[]): QuotesInfo => {
  if (!a) return b;
  const gone = new Set(touched);
  const kept = a.quotesMissing.filter((m) => !gone.has(m.id));
  return { quotesUpdated: a.quotesUpdated || b.quotesUpdated, quotesReason: a.quotesReason === "quotes_off" || b.quotesReason === "quotes_off" ? "quotes_off" : b.quotesReason, quotesMissing: [...kept, ...b.quotesMissing] };
};
const EMPTY = { prices: {} as Record<string, string>, fields: {} as Record<string, ItemFields> };

/** What changed in one row's "More" fields, as the keys the API wants (a left-out key keeps the saved value, an explicit null clears it), or null when nothing changed; `bad` when a typed value is not a value. */
function fieldPatch(id: string, base: ItemFields, typed: Typed | undefined): { row: FieldRowIn; bad: boolean } | null {
  if (!typed) return null;
  const row: FieldRowIn = { id };
  let bad = false;
  if (typed.rate !== undefined) {
    const r = typed.rate.trim();
    const bps = r === "" ? null : rateToBps(r);
    if (r !== "" && bps === null) bad = true;
    else if (bps !== base.gstBps) row.gst_bps = bps;
  }
  if (typed.inc !== undefined) {
    const inc = typed.inc === "yes" ? true : typed.inc === "no" ? false : null;
    if (inc !== base.gstIncluded) row.gst_included = inc;
  }
  if (typed.min !== undefined) {
    const m = typed.min.trim();
    const n = m === "" ? null : /^\d{1,5}$/.test(m) && Number(m) >= 1 && Number(m) <= 10_000 ? Number(m) : undefined;
    if (n === undefined) bad = true;
    else if (n !== base.minQty) row.min_qty = n;
  }
  return Object.keys(row).length > 1 || bad ? { row, bad } : null;
}

/**
 * The price page's own rows (planner, 28 Dec 2026, point 10): the shop's items (photo, name), ONE price field each, "Save all" once with the count of what changed, a filter "Without a price", and a warning before leaving with prices not
 * saved. Prices are typed by the Owner and never filled in by a guess; a field may stay empty; a cleared field goes back to the price it had (removing a price is done on the item). One call, all or nothing, at most 100 rows: more
 * go in several calls, each with its own id kept for this exact set, so a second press after a lost answer never saves twice.
 * Review, 29 Dec 2026: the rows remember ONLY what the person typed; the saved price of every row is read from the list the page gives each time it changes (a new item, a price changed elsewhere, the refresh after a save),
 * so a refresh never crashes on a row it has not seen and never shows a stale price. "More" (GST rate, price includes GST, smallest quantity) stands on a row only when the API sent the three saved values.
 * After a save the sentence about quotes comes from what the quote store said (never "they will follow later" as a guess).
 */
export function PriceRows({ words, items, save, canSave, securityHref, moreHref }: { words: Words; items: readonly PriceItem[]; save: (requestId: string, rows: { id: string; price_paise: number }[] | FieldRowIn[], fields?: boolean) => Promise<SaveOut>; canSave: boolean; securityHref: string; moreHref: string | null }) {
  const t = makeT(words);
  const [typed, setTyped] = React.useState<Record<string, string>>({}); // only what the person typed
  const [more, setMore] = React.useState<Record<string, Typed>>({});
  const [open, setOpen] = React.useState<Record<string, boolean>>({});
  // what was just saved here, until the page's own list shows it: ignored as soon as the list is a new one
  const [bridge, setBridge] = React.useState<{ of: readonly PriceItem[]; prices: Record<string, string>; fields: Record<string, ItemFields> }>({ of: items, ...EMPTY });
  const live = bridge.of === items ? bridge : { of: items, ...EMPTY };
  const [only, setOnly] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [msg, setMsg] = React.useState<{ ok: boolean; text: string; mfa?: boolean } | null>(null);
  const carry = React.useRef<QuotesInfo | null>(null); // what the quote store said in EARLIER presses: kept until those items are fixed
  const lastError = React.useRef<"mfa" | "forbidden" | "refused" | "invalid" | "down">("down");
  const [marks, setMarks] = React.useState<Record<string, string>>({}); // id -> sentence
  const [bulk, setBulk] = React.useState("1");
  const attempt = React.useRef<{ key: string; ids: string[]; done: number } | null>(null);
  const attemptF = React.useRef<{ key: string; ids: string[]; done: number } | null>(null);

  const baseOf = (i: PriceItem): string => live.prices[i.id] ?? i.price;
  const valueOf = (i: PriceItem): string => typed[i.id] ?? baseOf(i);
  const fieldsOf = (i: PriceItem): ItemFields | undefined => live.fields[i.id] ?? i.fields;
  const changed = items.filter((i) => valueOf(i).trim() !== "" && valueOf(i).trim() !== baseOf(i));
  const bad = changed.filter((i) => paiseOf(valueOf(i)) === null);
  const patches = items.flatMap((i) => {
    const f = fieldsOf(i);
    const p = f ? fieldPatch(i.id, f, more[i.id]) : null;
    return p ? [{ item: i, ...p }] : [];
  });
  const badFields = patches.filter((p) => p.bad);
  const total = changed.length + patches.length;
  const noPrice = items.filter((i) => baseOf(i) === "");
  const withoutMin = items.filter((i) => fieldsOf(i) !== undefined && fieldsOf(i)?.minQty === null);
  useLeaveWarning(total > 0 && !busy);
  const shown = only ? items.filter((i) => baseOf(i) === "") : items;

  /** What the quote store said, in plain words: nothing when the business has no quotes, what is missing, or that new quotes use the prices. The answer is shown AS IT IS: the server's fresh answer is never filtered against the rows of before the save. */
  function quotesSentence(q: QuotesInfo): string {
    if (q.quotesReason === "quotes_off") return "";
    const n = (w: string[]) => q.quotesMissing.filter((m) => m.missing.some((x) => w.includes(x))).length;
    const parts = [
      [n(["min_qty"]), "pl.rows.q.minqty"],
      [n(["gst", "gst_included"]), "pl.rows.q.gst"],
      [n(["price_too_high"]), "pl.rows.q.high"],
      [n(["price"]), "pl.rows.q.price"],
    ].flatMap(([c, key]) => (c ? [t((c === 1 ? `${key}.one` : key) as "pl.rows.q.minqty", { n: c as number })] : []));
    if (parts.length > 0) return parts.join(" ");
    if (q.quotesReason === "too_many_rows") return t("pl.rows.q.many");
    // "New quotes use these prices" only when nothing is missing
    return q.quotesUpdated || q.quotesReason === "unchanged" ? t("pl.rows.q.follow") : "";
  }

  /**
   * The answer of EARLIER presses, kept: without the items this press touched (its own answer replaces them), and only what is still missing now: an item that has its quantity, its GST answer or its price since, or is gone from the list, is dropped.
   * Only this carried part is checked against the rows; never the fresh answer of the press (the server knows better than the row values from before the save).
   */
  const carriedLive = (c: QuotesInfo | null, touched: readonly string[]): QuotesInfo | null => {
    if (!c) return null;
    const gone = new Set(touched);
    const still = (id: string, w: string): boolean => {
      const it = items.find((x) => x.id === id);
      if (!it) return false;
      const f = fieldsOf(it);
      if (w === "min_qty") return !f || f.minQty === null;
      if (w === "gst" || w === "gst_included") return !f || !(f.gstBps !== null && (f.gstIncluded !== null || f.gstBps === 0));
      if (w === "price") return baseOf(it) === "";
      return true;
    };
    return { ...c, quotesMissing: c.quotesMissing.filter((m) => !gone.has(m.id)).map((m) => ({ ...m, missing: m.missing.filter((w) => still(m.id, w)) })).filter((m) => m.missing.length > 0) };
  };

  /** Saves `rows` in calls of at most 100, each call with its own id kept for this exact set (a second press after a lost answer replays); returns the last answer's quotes info, or null when something stopped. */
  async function saveRows(rows: ({ id: string; price_paise: number } | FieldRowIn)[], fields: boolean, ref: React.MutableRefObject<{ key: string; ids: string[]; done: number } | null>, onPart: (part: typeof rows) => void): Promise<QuotesInfo | null> {
    const parts = chunk(rows, MAX_ROWS_PER_SAVE);
    const key = JSON.stringify(rows);
    if (ref.current?.key !== key) ref.current = { key, ids: parts.map(() => crypto.randomUUID()), done: 0 };
    const run = ref.current;
    let last: QuotesInfo | null = null;
    for (let p = run.done; p < parts.length; p++) {
      let out: SaveOut;
      try {
        out = await save(run.ids[p], parts[p] as never, fields);
      } catch {
        out = { ok: false, error: "down" };
      }
      if (!out.ok) {
        if (out.error === "refused") {
          const m: Record<string, string> = {};
          for (const r of out.rows ?? []) if (r.result === "refused") m[r.id] = t(`pl.rows.reason.${["not_found", "removed", "invalid_amount"].includes(r.reason ?? "") ? r.reason : "other"}` as "pl.rows.reason.other");
          setMarks(m);
          setMsg({ ok: false, text: t("pl.rows.refused") });
        } else setMsg({ ok: false, text: t(`pl.rows.err.${out.error}` as "pl.rows.err.down"), mfa: out.error === "mfa" });
        lastError.current = out.error;
        return null;
      }
      run.done = p + 1;
      last = mergeQuotes(last, out.quotes, parts[p].map((r) => r.id));
      onPart(parts[p]);
    }
    ref.current = null;
    return last;
  }

  async function saveAll() {
    if (!canSave || busy || total === 0 || bad.length > 0 || badFields.length > 0) return;
    setBusy(true);
    setMsg(null);
    setMarks({});
    const earlier = carry.current; // what earlier presses said
    let savedN = 0; // prices saved
    let fieldN = 0; // rows whose GST or smallest quantity were saved
    let q: QuotesInfo | null = null;
    if (changed.length > 0) {
      const rows = changed.map((i) => ({ id: i.id, price_paise: paiseOf(valueOf(i)) as number }));
      q = await saveRows(rows, false, attempt, (part) => {
        savedN += part.length;
        setBridge((b) => ({ ...(b.of === items ? b : { of: items, ...EMPTY }), prices: { ...(b.of === items ? b.prices : {}), ...Object.fromEntries((part as typeof rows).map((r) => [r.id, asText(r.price_paise)])) } }));
        setTyped((v) => Object.fromEntries(Object.entries(v).filter(([id]) => !(part as typeof rows).some((r) => r.id === id))));
      });
      if (q === null) return setBusy(false);
      carry.current = mergeQuotes(carriedLive(earlier, rows.map((r) => r.id)), q, rows.map((r) => r.id)); // kept across presses: a failed second call must not make the next press forget this answer
    }
    if (patches.length > 0) {
      const rows = patches.map((p) => p.row);
      const q2 = await saveRows(rows, true, attemptF, (part) => {
        const ids = new Set((part as FieldRowIn[]).map((r) => r.id));
        setBridge((b) => {
          const cur = b.of === items ? b : { of: items, ...EMPTY };
          const fields = { ...cur.fields };
          for (const r of part as FieldRowIn[]) {
            const it = items.find((x) => x.id === r.id);
            const base = (it && (cur.fields[r.id] ?? it.fields)) as ItemFields;
            fields[r.id] = { gstBps: "gst_bps" in r ? (r.gst_bps ?? null) : base.gstBps, gstIncluded: "gst_included" in r ? (r.gst_included ?? null) : base.gstIncluded, minQty: "min_qty" in r ? (r.min_qty ?? null) : base.minQty };
          }
          return { ...cur, fields };
        });
        setMore((m) => Object.fromEntries(Object.entries(m).filter(([id]) => !ids.has(id))));
        fieldN += part.length;
      });
      if (q2 === null) {
        // the prices went through, the second call did not: say so, and keep what was typed in the fields
        // ...with the reason the second call gave (and the Open Security button for a two-step refusal); a refusal of the rows says no more than "not saved yet"
        if (savedN > 0) {
          const why = lastError.current;
          setMsg({ ok: false, text: t(why === "refused" ? "pl.rows.partial" : (`pl.rows.partial.${why}` as "pl.rows.partial.down")), mfa: why === "mfa" });
        }
        return setBusy(false);
      }
      q = mergeQuotes(q, q2, rows.map((r) => r.id));
    }
    // the answer of this press as the server gave it, joined with what EARLIER presses said about items this press did not touch (and that are still missing)
    const touchedAll = [...changed.map((i) => i.id), ...patches.map((p) => p.row.id)];
    const all = q ? mergeQuotes(carriedLive(earlier, touchedAll), q, touchedAll) : carriedLive(earlier, touchedAll);
    carry.current = all;
    const sentence = all ? quotesSentence(all) : "";
    const lead = savedN === 0 ? t("pl.rows.saved.fields") : savedN === 1 ? t("pl.rows.saved.one") : t("pl.rows.saved", { n: savedN });
    setMsg({ ok: true, text: `${lead}${savedN > 0 && fieldN > 0 ? ` ${t("pl.rows.saved.fields2")}` : ""}${sentence ? ` ${sentence}` : ""}` });
    setBusy(false);
  }

  /** "Smallest quantity for the items on this page without one": one call per 100 rows, only the one key, so nothing else of a row is touched. */
  async function saveBulk() {
    const n = Number(bulk.trim());
    if (!canSave || busy || withoutMin.length === 0 || !/^\d{1,5}$/.test(bulk.trim()) || n < 1 || n > 10_000) return;
    setBusy(true);
    setMsg(null);
    const rows: FieldRowIn[] = withoutMin.map((i) => ({ id: i.id, min_qty: n }));
    const q = await saveRows(rows, true, attemptF, (part) => setBridge((b) => {
      const cur = b.of === items ? b : { of: items, ...EMPTY };
      const fields = { ...cur.fields };
      for (const r of part as FieldRowIn[]) {
        const it = items.find((x) => x.id === r.id);
        if (it?.fields) fields[r.id] = { ...(cur.fields[r.id] ?? it.fields), minQty: n };
      }
      return { ...cur, fields };
    }));
    if (q) {
      carry.current = mergeQuotes(carriedLive(carry.current, rows.map((r) => r.id)), q, rows.map((r) => r.id));
      const sentence = quotesSentence(carry.current);
      setMsg({ ok: true, text: `${t("pl.rows.bulk.done", { n: rows.length })}${sentence ? ` ${sentence}` : ""}` });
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
      {canSave && withoutMin.length > 0 ? (
        <form
          data-part="bulk-min"
          className="flex flex-wrap items-center gap-2 rounded-xl border border-line bg-surface p-3 text-sm"
          onSubmit={(e) => {
            e.preventDefault();
            void saveBulk();
          }}
        >
          <label className="flex flex-wrap items-center gap-2">
            <span>{t(withoutMin.length === 1 ? "pl.rows.bulk.one" : "pl.rows.bulk", { n: withoutMin.length })}</span>
            <input inputMode="numeric" value={bulk} maxLength={5} aria-label={t("pl.rows.f.min")} disabled={busy} onChange={(e) => setBulk(e.target.value)} className="min-h-11 w-24 rounded-xl border border-line bg-surface px-3 text-right text-base text-ink" />
          </label>
          <button type="submit" disabled={busy || !/^\d{1,5}$/.test(bulk.trim()) || Number(bulk) < 1 || Number(bulk) > 10_000} className={quietButton} data-part="bulk-min-save">
            {t("pl.rows.bulk.save")}
          </button>
        </form>
      ) : null}
      <ul className={`m-0 flex list-none flex-col border-t border-line p-0 ${total > 0 || msg ? "pb-24" : ""}`} data-part="price-list-rows">
        {shown.map((i) => {
          const wrong = changed.includes(i) && paiseOf(valueOf(i)) === null;
          const f = fieldsOf(i);
          const mt = more[i.id];
          const patch = patches.find((x) => x.item.id === i.id);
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
                {baseOf(i) === "" && i.band ? <span className="block truncate text-sm text-muted">{t("pl.rows.band", { band: i.band })}</span> : null}
                {wrong ? <span role="alert" className="block text-sm font-medium text-red-text">{t("pl.rows.bad")}</span> : null}
                {marks[i.id] ? <span role="alert" className="block text-sm font-medium text-red-text">{marks[i.id]}</span> : null}
              </span>
              <label className="flex items-center gap-1.5">
                <span className="text-base text-muted" aria-hidden="true">₹</span>
                <input
                  inputMode="decimal"
                  autoComplete="off"
                  value={valueOf(i)}
                  readOnly={!canSave}
                  disabled={busy}
                  aria-label={t("pl.rows.field", { name: i.name })}
                  aria-invalid={wrong || marks[i.id] ? true : undefined}
                  onChange={(e) => setTyped((v) => ({ ...v, [i.id]: e.target.value }))}
                  onBlur={() => valueOf(i).trim() === "" && setTyped((v) => Object.fromEntries(Object.entries(v).filter(([id]) => id !== i.id)))}
                  className={`min-h-11 w-32 rounded-xl border bg-surface px-3 text-right text-base text-ink ${wrong || marks[i.id] ? "border-red-text" : "border-line"}`}
                />
              </label>
              {f ? (
                <>
                  <button type="button" aria-expanded={!!open[i.id]} onClick={() => setOpen((o) => ({ ...o, [i.id]: !o[i.id] }))} className={`${quietButton} ml-auto`} data-part="row-more">
                    {t("pl.rows.fields")}
                    {patch ? <span aria-hidden="true"> •</span> : null}
                  </button>
                  {open[i.id] ? (
                    <div data-part="row-fields" className="flex w-full flex-wrap items-end gap-3 rounded-xl bg-surface-2 p-3 text-sm">
                      <label className="flex flex-col gap-1">
                        <span>{t("pl.rows.f.rate")}</span>
                        <input inputMode="decimal" maxLength={6} disabled={busy || !canSave} value={mt?.rate ?? (f.gstBps === null ? "" : bpsToRate(f.gstBps))} placeholder="18" aria-label={`${t("pl.rows.f.rate")}: ${i.name}`} onChange={(e) => setMore((m) => ({ ...m, [i.id]: { ...m[i.id], rate: e.target.value } }))} className="min-h-11 w-24 rounded-xl border border-line bg-surface px-3 text-right text-base text-ink" />
                      </label>
                      <label className="flex flex-col gap-1">
                        <span>{t("pl.rows.f.inc")}</span>
                        <select disabled={busy || !canSave} value={mt?.inc ?? (f.gstIncluded === null ? "" : f.gstIncluded ? "yes" : "no")} aria-label={`${t("pl.rows.f.inc")}: ${i.name}`} onChange={(e) => setMore((m) => ({ ...m, [i.id]: { ...m[i.id], inc: e.target.value as "" | "yes" | "no" } }))} className="min-h-11 rounded-xl border border-line bg-surface px-3 text-base text-ink">
                          <option value="">{t("pl.rows.f.inc.none")}</option>
                          <option value="yes">{t("pl.rows.f.inc.yes")}</option>
                          <option value="no">{t("pl.rows.f.inc.no")}</option>
                        </select>
                      </label>
                      <label className="flex flex-col gap-1">
                        <span>{t("pl.rows.f.min")}</span>
                        <input inputMode="numeric" maxLength={5} disabled={busy || !canSave} value={mt?.min ?? (f.minQty === null ? "" : String(f.minQty))} aria-label={`${t("pl.rows.f.min")}: ${i.name}`} onChange={(e) => setMore((m) => ({ ...m, [i.id]: { ...m[i.id], min: e.target.value } }))} className="min-h-11 w-24 rounded-xl border border-line bg-surface px-3 text-right text-base text-ink" />
                      </label>
                      {patch?.bad ? <span role="alert" className="w-full text-sm font-medium text-red-text">{t("pl.rows.f.bad")}</span> : null}
                    </div>
                  ) : null}
                </>
              ) : null}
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
      {canSave && (total > 0 || busy || msg) ? (
        <div className="sticky bottom-24 z-10 flex flex-wrap items-center gap-3 rounded-xl border border-line bg-surface p-3 md:bottom-4" data-part="price-save-bar">
          <button type="button" onClick={() => void saveAll()} disabled={busy || total === 0 || bad.length > 0 || badFields.length > 0} className={btnMain} data-part="save-all">
            {busy ? t("pl.rows.saving") : total > 0 ? t("pl.rows.save.n", { n: total }) : t("pl.rows.save")}
          </button>
          {total > 0 && !busy ? <span className="text-sm text-muted">{t("pl.rows.unsaved", { n: total })}</span> : null}
          {msg ? (
            <span role={msg.ok ? "status" : "alert"} className={`text-sm font-medium ${msg.ok ? "text-green-text" : "text-red-text"}`}>
              {msg.text}
              {!msg.ok && msg.mfa ? (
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
