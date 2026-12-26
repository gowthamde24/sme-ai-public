"use client";

import * as React from "react";

import { clockWord } from "@/lib/jobs/clock-words";
import type { SetupField } from "@/lib/api/setup-draft";

import { btnQuiet, checkBox, checkRow, fieldHelp, fieldInput, fieldLabel, fieldsetLine, fieldTextarea, fieldBlock } from "../../ui";
import { DictInput, DictTextarea } from "../../voice-input/Dictatable";
import type { Say } from "../../words";
import { DAYS, emptyRow, ITEM_MAX, LINE_MAX, type AmountRow, type DayForm, type Form } from "./logic";

const clocks = (from: number, until: number): string[] => {
  const out: string[] = [];
  for (let m = from; m <= until; m += 30) out.push(`${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`);
  return out;
};
const OPENS = clocks(0, 23 * 60 + 30);
const CLOSES = clocks(30, 24 * 60);

type Props = { /** starts the ids of its boxes: several rows can be open at once */ id: string; field: SetupField; form: Form; onChange: (next: Form) => void; t: Say; /** the id of the error line, while there is one */ errorId?: string };

/** The edit box fit for the field: one line, one thing per line, the week, or the prices in rupees. */
export function Editor({ id, field, form, onChange, t, errorId }: Props) {
  const wrong = { "aria-invalid": errorId ? true : undefined, "aria-describedby": errorId };
  switch (form.kind) {
    case "line":
      return (
        <div className={fieldBlock}>
          <label htmlFor={id} className={fieldLabel}>
            {t(`og.f.${field}`)}
          </label>
          <DictInput id={id} autoComplete="off" maxLength={LINE_MAX[field]} value={form.text} onChange={(e) => onChange({ ...form, text: e.target.value })} className={fieldInput} {...wrong} />
        </div>
      );
    case "lines":
      return (
        <div className={fieldBlock}>
          <label htmlFor={id} className={fieldLabel}>
            {t(`og.f.${field}`)}
          </label>
          <DictTextarea id={id} rows={Math.min(10, Math.max(4, form.text.split("\n").length + 1))} value={form.text} onChange={(e) => onChange({ ...form, text: e.target.value })} className={fieldTextarea} aria-invalid={wrong["aria-invalid"]} aria-describedby={errorId ? `${id}-help ${errorId}` : `${id}-help`} />
          <p id={`${id}-help`} className={fieldHelp}>
            {t("og.help.lines")}
          </p>
        </div>
      );
    case "hours":
      return <Hours form={form} onChange={onChange} t={t} errorId={errorId} />;
    case "amounts":
      return <Amounts form={form} onChange={onChange} t={t} errorId={errorId} />;
  }
}

function Clock({ name, word, value, times, onPick, t, errorId }: { name: string; word: string; value: string; times: readonly string[]; onPick: (v: string) => void; t: Say; errorId?: string }) {
  return (
    <label className="flex min-w-0 flex-col gap-1 text-sm text-muted">
      <span aria-hidden="true">{word}</span>
      <select aria-label={name} aria-describedby={errorId} value={value} onChange={(e) => onPick(e.target.value)} className={`${fieldInput} tabular-nums`}>
        <option value="">{t("og.hours.pick")}</option>
        {(value === "" || times.includes(value) ? times : [...times, value].sort()).map((c) => (
          <option key={c} value={c}>
            {clockWord(c)}
          </option>
        ))}
      </select>
    </label>
  );
}

function Hours({ form, onChange, t, errorId }: { form: Extract<Form, { kind: "hours" }>; onChange: Props["onChange"]; t: Say; errorId?: string }) {
  const set = (day: (typeof DAYS)[number], patch: Partial<DayForm>) => onChange({ ...form, days: { ...form.days, [day]: { ...form.days[day], ...patch } } });
  const first = DAYS.map((d) => form.days[d]).find((d) => !d.closed && d.open !== "" && d.close !== "");
  const sameForAll = () => first && onChange({ ...form, days: Object.fromEntries(DAYS.map((d) => [d, form.days[d].closed ? form.days[d] : { ...form.days[d], open: first.open, close: first.close }])) as typeof form.days });
  return (
    <div className="flex flex-col gap-2" role="group" aria-label={t("og.f.hours")}>
      {DAYS.map((d) => {
        const day = form.days[d];
        const name = t(`sv6.hours.${d}`);
        return (
          <fieldset key={d} data-day={d} className={`${fieldsetLine} mt-0 min-w-0`}>
            <legend className="sr-only">{name}</legend>
            <div className="flex items-center justify-between gap-3">
              <span aria-hidden="true" className="text-base font-semibold text-ink">
                {name}
              </span>
              <label className={checkRow}>
                <input type="checkbox" className={checkBox} checked={day.closed} onChange={(e) => set(d, { closed: e.target.checked })} />
                {t("sv6.hours.closed")}
              </label>
            </div>
            {day.closed ? null : (
              <div className="grid grid-cols-2 gap-3">
                <Clock name={`${name}: ${t("og.hours.opens")}`} word={t("og.hours.opens")} value={day.open} times={OPENS} onPick={(open) => set(d, { open })} t={t} errorId={errorId} />
                <Clock name={`${name}: ${t("og.hours.closes")}`} word={t("og.hours.closes")} value={day.close} times={CLOSES} onPick={(close) => set(d, { close })} t={t} errorId={errorId} />
              </div>
            )}
          </fieldset>
        );
      })}
      {first ? (
        <button type="button" onClick={sameForAll} className={btnQuiet}>
          {t("og.hours.same")} ({first.open}–{first.close})
        </button>
      ) : null}
    </div>
  );
}

function Amounts({ form, onChange, t, errorId }: { form: Extract<Form, { kind: "amounts" }>; onChange: Props["onChange"]; t: Say; errorId?: string }) {
  const box = React.useRef<HTMLDivElement>(null);
  const [added, setAdded] = React.useState<number | null>(null);
  React.useEffect(() => {
    if (added !== null) box.current?.querySelector<HTMLInputElement>(`[data-row="${added}"] input`)?.focus();
  }, [added]);
  const set = (id: number, patch: Partial<AmountRow>) => onChange({ ...form, rows: form.rows.map((r) => (r.id === id ? { ...r, ...patch } : r)) });
  const add = () => {
    const row = emptyRow(form.rows);
    onChange({ ...form, rows: [...form.rows, row] });
    setAdded(row.id);
  };
  const amount = (r: AmountRow, key: "from" | "upTo", word: string) => (
    <label className="flex min-w-0 flex-col gap-1 text-sm font-semibold">
      {word}
      <input inputMode="decimal" autoComplete="off" maxLength={24} value={r[key]} onChange={(e) => set(r.id, { [key]: e.target.value })} aria-describedby={errorId} className={`${fieldInput} font-normal tabular-nums`} />
    </label>
  );
  return (
    <div ref={box} className="flex flex-col gap-3">
      {form.range ? <p className="m-0 text-sm text-muted">{t("og.amt.help")}</p> : null}
      {form.rows.map((r, i) => (
        <fieldset key={r.id} data-row={r.id} className={`${fieldsetLine} mt-0 min-w-0`}>
          <legend className="sr-only">{r.name.trim() || `${t("og.amt.name")} ${i + 1}`}</legend>
          <label className="flex min-w-0 flex-col gap-1 text-sm font-semibold">
            {t("og.amt.name")}
            <DictInput autoComplete="off" maxLength={ITEM_MAX} value={r.name} onChange={(e) => set(r.id, { name: e.target.value })} aria-describedby={errorId} className={`${fieldInput} font-normal`} />
          </label>
          <div className={form.range ? "grid grid-cols-2 items-end gap-3" : "grid gap-3"}>
            {amount(r, "from", t(form.range ? "og.amt.from" : "og.amt.one"))}
            {form.range ? amount(r, "upTo", t("og.amt.to")) : null}
          </div>
          {form.rows.length > 1 ? (
            <button type="button" onClick={() => onChange({ ...form, rows: form.rows.filter((x) => x.id !== r.id) })} className="inline-flex min-h-11 items-center self-start rounded-lg text-base font-semibold text-brand-text hover:underline [overflow-wrap:anywhere]">
              {t("og.amt.remove", { name: r.name.trim() || i + 1 })}
            </button>
          ) : null}
        </fieldset>
      ))}
      <button type="button" onClick={add} className={btnQuiet}>
        {t("og.amt.add")}
      </button>
    </div>
  );
}
