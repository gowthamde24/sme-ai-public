"use client";

import { RefreshCw } from "lucide-react";
import * as React from "react";

import { NUMBER_TYPES, isPrefix, type NumberType, type PickNumber, type SearchResult } from "@/lib/phone-picker/types";

import { btnMain, fieldHelp, fieldInput } from "../ui";
import type { Say } from "../words";

/**
 * "Choose a number" (owner, 27 Nov 2026; IA step 2, the clarity of Outpero's number chooser, our own words and prices): ONE part for the two places that pick a number (Get a phone number, step 1; the number picker's step 1).
 * Tabs "Mobile | Landline" (Mobile first and open; a tab the API does not offer is not drawn: `types`), a search box for digits ("Search digits, e.g. 786": filters the numbers on the list as you type; Enter, or the one quiet button when
 * nothing on the list has them, asks the server for numbers that START with those digits), the numbers as one radio group (real radios, the arrow keys, rows 44 px high): "+91 94xxx xxxxx" and, on the right, "Mobile · ₹499/mo".
 * The price is OURS (`price`, from lib/site/plans.ts on the server); `null` = the number comes with the plan, and the row says so. ONE button, "Next" (or what the caller names), that hands the picked number on. The server decides
 * everything else; this part only lists and picks. A refusal is the caller's sentence (`error`).
 */
/** "Tell me when mobile numbers are available" (owner, 15 Dec 2026; C1: told once, on Today and by e-mail, then it turns itself off). */
export type StockAlert = { on: boolean; set: (on: boolean) => Promise<boolean> };

export type NumberChoiceProps = {
  stockAlert?: StockAlert | null;
  t: Say;
  search: (type: NumberType, prefix: string, page: number) => Promise<SearchResult>;
  /** The tabs that are offered, in order; the first is open. */
  types?: readonly NumberType[];
  /** "₹499": what one number costs a month. null = included in the plan. */
  price: string | null;
  picked: PickNumber | null;
  onPick: (n: PickNumber | null) => void;
  nextLabel: string;
  onNext: () => void;
  /** The caller is working (claiming, buying): the button and the list wait. */
  busy?: boolean;
  /** false = the person can look but not take (Admin): no button. */
  canNext?: boolean;
  /** A refusal of the caller's own move, drawn under the list. */
  error?: React.ReactNode;
  /** Bumped by the caller to ask the server for the list again (a number was just taken). */
  reload?: number;
  /** A refusal of the search itself is reported to the caller, which owns the sentences. */
  onFail?: (f: { error: string; reason?: string } | null) => void;
  idPrefix?: string;
};

const STEP = 6; // six at a time: the server sends 20 a page, the list is not a wall
const digitsOf = (n: PickNumber): string => n.number.slice(3);

export function NumberChoice({ stockAlert = null, t, search, types = NUMBER_TYPES, price, picked, onPick, nextLabel, onNext, busy = false, canNext = true, error = null, reload = 0, onFail, idPrefix = "nc" }: NumberChoiceProps) {
  const [type, setType] = React.useState<NumberType>(picked?.type && types.includes(picked.type) ? picked.type : (types[0] ?? "mobile"));
  const [query, setQuery] = React.useState("");
  const [rows, setRows] = React.useState<PickNumber[] | null>(null);
  const [more, setMore] = React.useState(false);
  const [page, setPage] = React.useState(1);
  const [shown, setShown] = React.useState(STEP);
  const [asked, setAsked] = React.useState(""); // the digits the server list was asked for ("" = the plain list)
  const [wait, setWait] = React.useState(false);
  const [failed, setFailed] = React.useState(false);
  // mobile has none but landline has some (owner, 15 Dec 2026: say so calmly and offer the other tab); null = not known
  const [otherIn, setOtherIn] = React.useState<boolean | null>(null);
  const tabs = React.useRef<Array<HTMLButtonElement | null>>([]);
  const onFailRef = React.useRef(onFail);
  const pickedRef = React.useRef(picked);
  const onPickRef = React.useRef(onPick);
  React.useEffect(() => {
    onFailRef.current = onFail;
    pickedRef.current = picked;
    onPickRef.current = onPick;
  });

  const look = React.useCallback(
    async (nextType: NumberType, prefix: string, nextPage: number) => {
      if (!isPrefix(prefix)) return;
      setWait(true);
      setFailed(false);
      onFailRef.current?.(null);
      const r = await search(nextType, prefix, nextPage);
      setWait(false);
      if (!r.ok) {
        setFailed(true);
        onFailRef.current?.({ error: r.error, reason: r.reason });
        return;
      }
      setRows((cur) => (nextPage > 1 && cur ? [...cur, ...r.numbers] : r.numbers));
      // no stock is an empty list, never an error (C1, 15 Dec 2026): when the plain mobile list is empty, ask quietly whether landline has numbers
      if (nextPage === 1 && prefix === "") {
        setOtherIn(null);
        if (r.numbers.length === 0 && nextType === "mobile" && types.includes("landline")) {
          const other = await search("landline", "", 1);
          setOtherIn(other.ok && other.numbers.length > 0);
        }
      }
      if (nextPage === 1) {
        setShown(STEP);
        setAsked(prefix);
        const keep = pickedRef.current;
        onPickRef.current(keep && r.numbers.some((n) => n.number === keep.number) ? keep : null);
      }
      setMore(r.more);
      setPage(r.page);
    },
    [search, types],
  );
  // the numbers of the tab are there at once, and again when the tab changes or the caller asks (the plain list: the digits are a filter on it)
  React.useEffect(() => {
    queueMicrotask(() => void look(type, "", 1));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [type, reload]);

  const q = query.replace(/\D/g, "");
  const list = rows === null ? null : q === "" ? rows : rows.filter((n) => digitsOf(n).includes(q));
  const here = (list ?? []).slice(0, shown);
  const canAsk = q !== "" && q !== asked && q.length <= 6;
  const inactive = busy || wait;

  const onTabKey = (e: React.KeyboardEvent, i: number) => {
    const step = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0;
    if (!step) return;
    e.preventDefault();
    const to = (i + step + types.length) % types.length;
    tabs.current[to]?.focus();
    setType(types[to]);
  };
  const change = (value: string) => {
    const next = value.replace(/\D/g, "").slice(0, 10);
    setQuery(next);
    // the box was emptied after the server was asked for some digits: the plain list again
    if (next === "" && asked !== "") void look(type, "", 1);
  };
  const rowText = (n: PickNumber) => (price === null ? t("pick.row.inc", { type: t(`pick.type.short.${n.type}` as "pick.type.short.mobile") }) : t("pick.row", { type: t(`pick.type.short.${n.type}` as "pick.type.short.mobile"), price }));

  return (
    <div className="flex flex-col gap-4" data-part="number-choice">
      <div className="flex items-center gap-2">
      {types.length > 1 ? (
        <div role="tablist" aria-label={t("pick.type")} className="inline-flex max-w-full self-start rounded-md border border-line bg-surface p-1">
          {types.map((x, i) => (
            <button
              key={x}
              ref={(el) => {
                tabs.current[i] = el;
              }}
              type="button"
              role="tab"
              id={`${idPrefix}-tab-${x}`}
              aria-selected={type === x}
              aria-controls={`${idPrefix}-panel`}
              tabIndex={type === x ? 0 : -1}
              data-seg={x}
              disabled={busy}
              onClick={() => setType(x)}
              onKeyDown={(e) => onTabKey(e, i)}
              className={`min-h-11 min-w-0 rounded px-5 text-[15px] font-semibold ${type === x ? "bg-ink text-surface" : "text-muted"}`}
            >
              {t(`pick.type.short.${x}` as "pick.type.short.mobile")}
            </button>
          ))}
        </div>
      ) : null}
        {/* Refresh (owner, 15 Dec 2026): asks again without leaving the page; an icon with its name for screen readers and on hover */}
        <button type="button" data-part="refresh" disabled={inactive} onClick={() => void look(type, asked, 1)} aria-label={t("pick.refresh")} title={t("pick.refresh")} className="inline-flex size-11 shrink-0 items-center justify-center rounded-md border border-line bg-surface text-ink">
          <RefreshCw className="size-5" aria-hidden="true" />
        </button>
      </div>
      <div id={`${idPrefix}-panel`} role={types.length > 1 ? "tabpanel" : undefined} aria-labelledby={types.length > 1 ? `${idPrefix}-tab-${type}` : undefined} className="flex flex-col gap-3">
        <input
          type="search"
          inputMode="numeric"
          autoComplete="off"
          maxLength={10}
          value={query}
          placeholder={t("pick.q")}
          aria-label={t("pick.q")}
          disabled={busy}
          onChange={(e) => change(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), canAsk && void look(type, q.slice(0, 6), 1))}
          className={`${fieldInput} max-w-sm`}
          data-part="number-search"
        />
        {list !== null && list.length > 0 ? (
          <fieldset className="m-0 border-0 p-0" data-part="number-list" disabled={busy}>
            <legend className="sr-only">{t("pick.list")}</legend>
            <div className="flex flex-col">
              {here.map((n) => (
                <label key={n.number} data-number={n.number} className={`flex min-h-11 cursor-pointer items-center gap-3 border-b border-line px-2 py-2 first:border-t first:border-t-ink ${picked?.number === n.number ? "bg-surface-2" : ""}`}>
                  <input type="radio" name={`${idPrefix}-number`} value={n.number} checked={picked?.number === n.number} onChange={() => onPick(n)} className="size-5 shrink-0 accent-ink" />
                  {/* on a phone the price goes under the number, so the number stays on one line (it broke into three at 360 px) */}
                  <span className="flex min-w-0 flex-1 flex-col sm:flex-row sm:items-center sm:justify-between sm:gap-3">
                    <b className="whitespace-nowrap text-[17px] font-semibold tabular-nums text-ink">{n.display}</b>
                    <small className="min-w-0 text-sm text-muted sm:text-right" data-part="number-price">
                      {rowText(n)}
                    </small>
                  </span>
                </label>
              ))}
            </div>
            {(here.length < list.length || (more && q === "")) ? (
              <button type="button" disabled={inactive} onClick={() => (shown < list.length ? setShown(shown + STEP) : void look(type, asked, page + 1))} className="mt-2 min-h-11 text-sm text-muted underline underline-offset-4">
                {t("pick.more")}
              </button>
            ) : null}
          </fieldset>
        ) : list !== null && !failed ? (
          q === "" && asked === "" ? (
            type === "mobile" && otherIn ? (
              <div className="flex flex-col items-start gap-2" data-part="none">
                <p className="m-0 text-[15px] font-semibold text-ink">{t("pick.stock.none.title")}</p>
                <p className="m-0 text-[15px] text-muted">{t("pick.stock.mobile_out")}</p>
                <button type="button" data-part="see-landline" disabled={inactive} onClick={() => setType("landline")} className="min-h-11 text-[15px] font-semibold text-ink underline underline-offset-4">
                  {t("pick.stock.see_landline")}
                </button>
                {stockAlert ? <AlertBox t={t} alert={stockAlert} /> : null}
              </div>
            ) : (
              <div className="flex flex-col gap-1" data-part="none">
                <p className="m-0 text-[15px] font-semibold text-ink">{t("pick.stock.none.title")}</p>
                <p className="m-0 text-[15px] text-muted">{t("pick.stock.none")}</p>
              </div>
            )
          ) : (
            <p className="m-0 text-[15px] text-muted" data-part="none">
              {q === "" ? t("pick.none") : t("pick.q.none")}
            </p>
          )
        ) : null}
        {canAsk && list !== null && list.length === 0 ? (
          <div>
            <button type="button" data-part="search-all" disabled={inactive} onClick={() => void look(type, q.slice(0, 6), 1)} className="min-h-11 text-[15px] font-semibold text-ink underline underline-offset-4">
              {t("pick.q.all")}
            </button>
          </div>
        ) : null}
      </div>
      <p className={`${fieldHelp} m-0`} data-part="stock-note">{t("pick.stock.note")}</p>
      <p className={`${fieldHelp} m-0`}>{t("pick.buy.s1.note")}</p>
      {error}
      {canNext ? (
        <div>
          <button type="button" data-part="next" disabled={inactive || !picked} onClick={onNext} className={btnMain}>
            {nextLabel}
          </button>
        </div>
      ) : (
        <p className="m-0 text-sm text-muted">{t("pick.err.forbidden")}</p>
      )}
    </div>
  );
}

function AlertBox({ t, alert }: { t: Say; alert: StockAlert }) {
  const [on, setOn] = React.useState(alert.on);
  const [busy, setBusy] = React.useState(false);
  return (
    <label className="flex min-h-11 items-center gap-3 text-[15px] text-ink" data-part="stock-alert">
      <input
        type="checkbox"
        checked={on}
        disabled={busy}
        onChange={async (e) => {
          const want = e.target.checked;
          setBusy(true);
          if (await alert.set(want)) setOn(want);
          setBusy(false);
        }}
        className="size-5 accent-ink"
      />
      {t("pick.stock.alert")}
    </label>
  );
}
