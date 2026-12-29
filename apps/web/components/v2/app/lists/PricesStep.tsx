"use client";

import Link from "next/link";
import { quietButton } from "@/components/v2/quiet-button";
import { useRouter } from "next/navigation";
import * as React from "react";

import type { ColumnInput } from "@/lib/api/lists";
import { parseRupees, priceColumns, type Done, type Row, type RowPage, type SellList } from "@/lib/lists/types";

import { cardBox } from "../Card";
import { btnMain, btnQuiet, fieldHelp, fieldInput } from "../ui";
import { makeT, type Words } from "../words";

type Actions = {
  load: (q: string, cursor: string | null) => Promise<Done<RowPage>>;
  save: (rowId: string, input: { name: string; cells: Record<string, unknown>; active: boolean }, rupeeKeys: readonly string[]) => Promise<Done<Row>>;
  saveColumns: (columns: readonly ColumnInput[], confirm: boolean) => Promise<Done<SellList>>;
};
/** Whole rupees for an input box: 150000 paise -> "1500", with paise only when there are some. */
const boxText = (v: unknown): string => (typeof v === "number" && v > 0 ? String(v / 100).replace(/\.0+$/, "") : "");

/**
 * "Prices" for each item of a list, in the words of a shop: "From ₹__ up to ₹__" (owner, 9 Dec 2026: the shop's mother should never have to find a "price list"). It reads and writes the list's own rows and its first two
 * price columns: the first is "from", the second "up to". A list with one price column offers to add the second. Only the Owner changes a price. Nothing is sent until Save; a row that is not a number or whose top is
 * below its start is said in words, with the row.
 */
export function PricesStep({ list, initial, owner, words, base, actions }: { list: SellList; initial: RowPage; owner: boolean; words: Words; base: string; actions: Actions }) {
  const t = makeT(words);
  const router = useRouter();
  const [rows, setRows] = React.useState<readonly Row[]>(initial.items);
  const [cursor, setCursor] = React.useState<string | null>(initial.nextCursor);
  const price = priceColumns(list).filter((c) => c.key);
  // the range is stored as a "from" and an "up to" column (C1 #1688); a list made before has its two price columns in order, shown the same and offered a one-press fix
  const from = price.find((c) => c.billingPeriod === "from") ?? price[0] ?? null;
  const up = price.find((c) => c.billingPeriod === "up_to") ?? price.find((c) => c !== from) ?? null;
  const stored = !!from && !!up && from.billingPeriod === "from" && up.billingPeriod === "up_to"; // by the period alone: the server always keeps one default price column in a list with price columns, so a default is no sign of a missing range
  // the range buttons only for a plain price list: at most two price columns, each a one-time price (or already from / up to); a "per month" or "per hour" price is never turned into a range
  const plain = (c: (typeof price)[number] | null) => !c || c.billingPeriod === null || c.billingPeriod === "one_time" || c.billingPeriod === "from" || c.billingPeriod === "up_to";
  const canRange = price.length <= 2 && plain(from) && plain(up);
  const rupeeKeys = list.columns.filter((c) => c.type === "rupees" && c.key).map((c) => c.key as string);
  const [typed, setTyped] = React.useState<Record<string, { from: string; up: string }>>(() => Object.fromEntries(initial.items.map((r) => [r.id, { from: boxText(from && r.cells[from.key as string]), up: boxText(up && r.cells[up.key as string]) }])));
  const [bad, setBad] = React.useState<Record<string, "number" | "order">>({});
  const [busy, setBusy] = React.useState(false);
  const [note, setNote] = React.useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const edit = (id: string, p: Partial<{ from: string; up: string }>) => {
    setNote(null);
    setBad((b) => {
      const { [id]: _drop, ...rest } = b;
      return rest;
    });
    setTyped((cur) => ({ ...cur, [id]: { ...(cur[id] ?? { from: "", up: "" }), ...p } }));
  };
  const dirty = (r: Row) => {
    const x = typed[r.id];
    return !!x && (x.from !== boxText(from && r.cells[from.key as string]) || x.up !== boxText(up && r.cells[up.key as string]));
  };
  const more = async () => {
    const r = await actions.load("", cursor);
    if (!r.ok) return setNote({ kind: "err", text: t(`wls.err.${r.error}` as "wls.err.unavailable") });
    setRows((cur) => [...cur, ...r.data.items]);
    setCursor(r.data.nextCursor);
    setTyped((cur) => ({ ...Object.fromEntries(r.data.items.map((x) => [x.id, { from: boxText(from && x.cells[from.key as string]), up: boxText(up && x.cells[up.key as string]) }])), ...cur }));
  };
  const save = async () => {
    if (!from) return;
    const wrong: Record<string, "number" | "order"> = {};
    const jobs = rows.filter(dirty).map((r) => {
      const x = typed[r.id];
      const a = x.from.trim() === "" ? null : parseRupees(x.from);
      const b = up && x.up.trim() !== "" ? parseRupees(x.up) : null;
      if ((x.from.trim() !== "" && a === null) || (up && x.up.trim() !== "" && b === null)) wrong[r.id] = "number";
      else if (a !== null && b !== null && b < a) wrong[r.id] = "order";
      return { r, x };
    });
    setBad(wrong);
    if (Object.keys(wrong).length > 0) return setNote({ kind: "err", text: t("wls.px.err") });
    setBusy(true);
    let done = 0;
    for (const { r, x } of jobs) {
      const cells: Record<string, unknown> = { ...r.cells, [from.key as string]: x.from.trim() === "" ? null : x.from };
      if (up) cells[up.key as string] = x.up.trim() === "" ? null : x.up;
      const out = await actions.save(r.id, { name: r.name, cells, active: r.active }, rupeeKeys).catch(() => ({ ok: false as const, error: "unavailable" as const }));
      if (!out.ok) {
        setBusy(false);
        setBad((b) => ({ ...b, [r.id]: "number" }));
        return setNote({ kind: "err", text: `${r.name}: ${t(`wls.err.${out.error}` as "wls.err.unavailable")}` });
      }
      setRows((cur) => cur.map((x2) => (x2.id === r.id ? out.data : x2)));
      done += 1;
    }
    setBusy(false);
    setNote({ kind: "ok", text: done === 0 ? t("wls.px.nothing") : t("wls.px.saved", { n: done }) });
    router.refresh();
  };
  // the low price becomes "from" and is never the usual price; the high one is "up to" (a lone "from" or "up to" is never read as a plain price on calls)
  const asRange = (c: SellList["columns"][number]): ColumnInput => ({ ...(c.key ? { key: c.key } : {}), label: c.label, type: c.type, choices: c.choices, role: c.role, billingPeriod: c === from ? "from" : c === up ? "up_to" : c.billingPeriod, quoteDefault: c === from || c === up ? false : c.quoteDefault });
  const saveRange = async (cols: ColumnInput[]) => {
    setBusy(true);
    const out = await actions.saveColumns(cols, false).catch(() => ({ ok: false as const, error: "unavailable" as const }));
    setBusy(false);
    if (!out.ok) return setNote({ kind: "err", text: t(`wls.err.${out.error}` as "wls.err.unavailable") });
    setNote({ kind: "ok", text: t("wls.px.rangesaved") });
    router.refresh();
  };
  const addUp = () => void saveRange([...list.columns.map(asRange), { label: t("wls.px.col"), type: "rupees", role: "price", billingPeriod: "up_to", quoteDefault: false }]);
  const fixRange = () => void saveRange(list.columns.map(asRange));
  return (
    <div data-part="prices-step" className={`${cardBox} flex flex-col gap-4`}>
      <div>
        <h2 className="m-0 text-[17px] font-bold text-ink">{t("wls.px.title")}</h2>
        <p className={fieldHelp}>{t("wls.px.sub")}</p>
      </div>
      {!from ? (
        <p data-part="prices-none" className="m-0 text-[15px] text-ink">
          {t("wls.px.nocol")}{" "}
          <Link href={`${base}/columns`} className={quietButton}>{t("wls.edit_columns")}</Link>
        </p>
      ) : rows.length === 0 ? (
        <p data-part="prices-empty" className="m-0 text-[15px] text-muted">{t("wls.px.empty")}</p>
      ) : (
        <ul className="m-0 flex list-none flex-col divide-y divide-line p-0">
          {rows.map((r) => (
            <li key={r.id} data-price-row={r.id} className="flex flex-col gap-2 py-3 md:flex-row md:items-center md:gap-4">
              <span className="min-w-0 flex-1 text-[16px] font-semibold text-ink [overflow-wrap:anywhere]">{r.name}</span>
              <span className="flex flex-wrap items-center gap-2 text-[15px] text-muted">
                <label className="flex items-center gap-2">
                  {t("wls.px.from")}
                  <input inputMode="decimal" aria-label={`${r.name}: ${t("wls.px.from")}`} aria-invalid={bad[r.id] ? true : undefined} disabled={!owner || busy} value={typed[r.id]?.from ?? ""} onChange={(e) => edit(r.id, { from: e.target.value })} className={`${fieldInput} !w-28`} />
                </label>
                {up ? (
                  <label className="flex items-center gap-2">
                    {t("wls.px.up")}
                    <input inputMode="decimal" aria-label={`${r.name}: ${t("wls.px.up")}`} aria-invalid={bad[r.id] ? true : undefined} disabled={!owner || busy} value={typed[r.id]?.up ?? ""} onChange={(e) => edit(r.id, { up: e.target.value })} className={`${fieldInput} !w-28`} />
                  </label>
                ) : null}
              </span>
              {bad[r.id] ? <span role="alert" className="text-sm font-semibold text-red-text">{t(bad[r.id] === "order" ? "wls.px.err.order" : "wls.px.err.number")}</span> : null}
            </li>
          ))}
        </ul>
      )}
      {from && up && !stored && canRange && owner ? (
        <div data-part="prices-fix-range" className="flex flex-col gap-2">
          <p className={`${fieldHelp} !mt-0`}>{t("wls.px.fix.d")}</p>
          <p className={`${fieldHelp} !mt-0`} data-part="lone-from">{t("wls.px.lonefrom")}</p>
          <div>
            <button type="button" className={btnQuiet} disabled={busy} onClick={fixRange}>{t("wls.px.fix")}</button>
          </div>
        </div>
      ) : null}
      {from && !up && canRange && owner ? (
        <div data-part="prices-add-up" className="flex flex-col gap-2">
          <p className={`${fieldHelp} !mt-0`}>{t("wls.px.addup.d")}</p>
          <p className={`${fieldHelp} !mt-0`} data-part="lone-from">{t("wls.px.lonefrom")}</p>
          <div>
            <button type="button" className={btnQuiet} disabled={busy} onClick={addUp}>{t("wls.px.addup")}</button>
          </div>
        </div>
      ) : null}
      {cursor ? (
        <div>
          <button type="button" className={btnQuiet} onClick={() => void more()}>{t("wls.px.more")}</button>
        </div>
      ) : null}
      {from && owner ? (
        <div className="flex flex-wrap items-center gap-3">
          <button type="button" className={btnMain} disabled={busy} onClick={() => void save()}>{busy ? t("wls.saving") : t("wls.px.save")}</button>
          {note ? <p role={note.kind === "err" ? "alert" : "status"} data-part="prices-note" className={`m-0 text-[15px] font-semibold ${note.kind === "err" ? "text-red-text" : "text-green-text"}`}>{note.text}</p> : null}
        </div>
      ) : from ? (
        <p className={`${fieldHelp} !mt-0`}>{t("wls.px.owneronly")}</p>
      ) : null}
    </div>
  );
}
