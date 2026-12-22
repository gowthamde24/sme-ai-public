"use client";

import { Plus, X } from "lucide-react";
import { useRouter } from "next/navigation";
import * as React from "react";

import { LEFT_OUT, ASKED_MAX, NAME_MAX, isEmptyRow, problemsOf, readDate, readPasted, type RowProblem, type VisitAdded, type VisitError, type VisitPerson, type VisitSettings } from "@/lib/visit-list/types";

import { Tick } from "../ds/Tick";
import { alertBox, btnMain, btnQuiet, fieldInput, fieldLabel, fieldTextarea, mutedText, okBox, pageH3, surface } from "../ui";
import { dayShort } from "../visits/dates";
import { makeT, type Words } from "../words";

type Done<T> = { ok: true; data: T } | { ok: false; error: VisitError };
export type VisitActions = {
  add: (input: { listId: string; confirmed: boolean; statementVersion: string; statementLanguage: string; people: VisitPerson[] }) => Promise<Done<VisitAdded>>;
  plan: (listId: string) => Promise<Done<{ taskId: string }>>;
};
type Row = VisitPerson & { key: number };
const EMPTY: VisitPerson = { name: "", phone: "", visitedOn: "", askedAbout: "" };
const newId = (): string => crypto.randomUUID();

/**
 * People who visited or spoke to the shop and agreed to a call (owner's line RC-VISIT1): typed one by one or pasted, each with the day and what they asked, and ONE sentence to confirm, word for word as the API sends it. The tick is never set
 * for the person and no date is filled in for them. Sending calls nobody: the answer says who was added and who was left out and why, and "See the call plan" opens the ordinary plan that waits for the Owner.
 */
export function VisitListForm({ words, lang, base, settings, today, actions }: { words: Words; lang: string; base: string; settings: VisitSettings; /** the day in India, from the server */ today: string; actions: VisitActions }) {
  const t = makeT(words);
  const router = useRouter();
  const nextKey = React.useRef(1);
  const row = (p: VisitPerson): Row => ({ ...p, key: nextKey.current++ });
  const [rows, setRows] = React.useState<Row[]>(() => [{ ...EMPTY, key: 0 }]);
  const [pasted, setPasted] = React.useState("");
  const [note, setNote] = React.useState<string | null>(null);
  const [agreed, setAgreed] = React.useState(false);
  const [checked, setChecked] = React.useState(false); // the row problems show after the first press, not while the person types
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<VisitError | "rows" | null>(null);
  const [sent, setSent] = React.useState<{ result: VisitAdded; people: VisitPerson[] } | null>(null);
  // the same list sent twice is ONE list (a lost answer can be asked again); a changed list is a new one
  const attempt = React.useRef<{ id: string; of: string } | null>(null);

  const filled = rows.filter((r) => !isEmptyRow(r));
  const problems = (r: Row): RowProblem[] => (checked && !isEmptyRow(r) ? problemsOf(r, today, settings.days) : []);
  const change = (key: number, patch: Partial<VisitPerson>) => {
    setError(null);
    setRows((was) => was.map((r) => (r.key === key ? { ...r, ...patch } : r)));
  };
  const fillFromPaste = () => {
    const room = settings.maxPeople - filled.length;
    const got = readPasted(pasted, today, Math.max(0, room));
    setRows([...filled, ...got.people.map(row)].length > 0 ? [...filled, ...got.people.map(row)] : [row(EMPTY)]);
    setPasted("");
    setChecked(true);
    setNote(got.tooMany ? t("vl.paste.too_many", { max: settings.maxPeople }) : t("vl.paste.read", { n: got.people.length }));
  };
  const send = async () => {
    setChecked(true);
    if (filled.length === 0 || filled.some((r) => problemsOf(r, today, settings.days).length > 0)) return setError("rows");
    const people = filled.map(({ name, phone, visitedOn, askedAbout }) => ({ name, phone, visitedOn: readDate(visitedOn, today) ?? visitedOn, askedAbout }));
    const of = JSON.stringify(people);
    if (attempt.current?.of !== of) attempt.current = { id: newId(), of };
    setBusy(true);
    setError(null);
    const out = await actions.add({ listId: attempt.current.id, confirmed: agreed, statementVersion: settings.statementVersion, statementLanguage: settings.statementLanguage, people }).catch((): Done<VisitAdded> => ({ ok: false, error: "down" }));
    setBusy(false);
    if (out.ok) return setSent({ result: out.data, people });
    setError(out.error);
    if (out.error === "changed") {
      setAgreed(false); // another sentence is in force: it is read again and ticked again
      router.refresh();
    }
  };
  const plan = async () => {
    if (!sent) return;
    setBusy(true);
    setError(null);
    const out = await actions.plan(sent.result.listId).catch((): Done<{ taskId: string }> => ({ ok: false, error: "down" }));
    if (out.ok) return router.push(`${base}/tasks/${out.data.taskId}`);
    setBusy(false);
    setError(out.error);
  };

  if (sent) {
    const { added, leftOut, callUntil } = sent.result;
    const again = () => {
      setRows(leftOut.map((l) => row(sent.people[l.row] ?? EMPTY)));
      setSent(null);
      setAgreed(false);
      setNote(null);
    };
    return (
      <section data-part="visit-sent" aria-labelledby="vl-sent" className={`${surface} mt-6 flex max-w-3xl flex-col gap-3`}>
        <h2 id="vl-sent" className={`${pageH3} !mt-0`}>
          {added > 0 ? t(added === 1 ? "vl.sent.one" : "vl.sent.n", { n: added }) : t("vl.sent.none")}
        </h2>
        {added > 0 ? (
          <p role="status" className={`${okBox} !mt-0`}>
            {t("vl.sent.next")}
            {callUntil ? ` ${t("vl.sent.until", { day: dayShort(callUntil, lang) })}` : ""}
          </p>
        ) : null}
        {leftOut.length > 0 ? (
          <div data-part="visit-left-out">
            <h3 className="m-0 text-base font-semibold">{t("vl.left.title", { n: leftOut.length })}</h3>
            <ul className="m-0 mt-1 list-disc pl-5">
              {leftOut.map((l, i) => (
                <li key={i} className="[overflow-wrap:anywhere]">
                  {sent.people[l.row]?.name ?? t("vl.left.row", { n: l.row + 1 })}: {t((LEFT_OUT as readonly string[]).includes(l.reason) ? `vl.r.${l.reason}` : "vl.r.other")}
                </li>
              ))}
            </ul>
          </div>
        ) : null}
        <div className="flex flex-wrap gap-2">
          {added > 0 ? (
            <button type="button" className={btnMain} disabled={busy} onClick={() => void plan()}>
              {busy ? t("vl.busy") : t("vl.plan")}
            </button>
          ) : null}
          {leftOut.length > 0 ? (
            <button type="button" className={btnQuiet} disabled={busy} onClick={again}>
              {t("vl.left.fix")}
            </button>
          ) : null}
        </div>
        {error ? (
          <p role="alert" className={`${alertBox} !mt-0`}>
            {t(`vl.err.${error}`)}
          </p>
        ) : null}
      </section>
    );
  }

  return (
    <div data-part="visit-form" className="mt-6 flex max-w-3xl flex-col gap-5">
      <section aria-labelledby="vl-paste-h" className={surface}>
        <h2 id="vl-paste-h" className={`${pageH3} !mt-0`}>
          {t("vl.paste.title")}
        </h2>
        <label htmlFor="vl-paste" className={`${mutedText} mb-2 block`}>
          {t("vl.paste.help")}
        </label>
        <textarea id="vl-paste" rows={4} className={fieldTextarea} value={pasted} placeholder={t("vl.paste.ph")} onChange={(e) => setPasted(e.target.value)} />
        <button type="button" className={`${btnQuiet} mt-2`} disabled={pasted.trim() === ""} onClick={fillFromPaste}>
          {t("vl.paste.use")}
        </button>
        {note ? (
          <p role="status" className={mutedText}>
            {note}
          </p>
        ) : null}
      </section>

      <section aria-labelledby="vl-people-h" className="flex flex-col gap-3">
        <h2 id="vl-people-h" className={`${pageH3} !mt-0`}>
          {t("vl.people.title", { n: filled.length })}
        </h2>
        <ul className="m-0 flex list-none flex-col gap-3 p-0">
          {rows.map((r, i) => {
            const bad = problems(r);
            const day = readDate(r.visitedOn, today);
            const id = (f: string) => `vl-${f}-${r.key}`;
            return (
              <li key={r.key} data-row={i} className={surface}>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label htmlFor={id("name")} className={fieldLabel}>{t("vl.f.name")}</label>
                    <input id={id("name")} className={fieldInput} value={r.name} maxLength={NAME_MAX} autoComplete="off" onChange={(e) => change(r.key, { name: e.target.value })} />
                  </div>
                  <div>
                    <label htmlFor={id("phone")} className={fieldLabel}>{t("vl.f.phone")}</label>
                    <input id={id("phone")} type="tel" inputMode="tel" className={fieldInput} value={r.phone} maxLength={20} autoComplete="off" onChange={(e) => change(r.key, { phone: e.target.value })} />
                  </div>
                  <div>
                    <label htmlFor={id("day")} className={fieldLabel}>{t("vl.f.day")}</label>
                    <input id={id("day")} type="date" max={today} className={fieldInput} value={day ?? ""} onChange={(e) => change(r.key, { visitedOn: e.target.value })} />
                    {day ? <span data-part="visit-day" className={mutedText}>{dayShort(day, lang)}</span> : null}
                  </div>
                  <div>
                    <label htmlFor={id("asked")} className={fieldLabel}>{t("vl.f.asked")}</label>
                    <input id={id("asked")} className={fieldInput} value={r.askedAbout} maxLength={ASKED_MAX} placeholder={t("vl.f.asked.ph")} onChange={(e) => change(r.key, { askedAbout: e.target.value })} />
                  </div>
                </div>
                {bad.length > 0 ? (
                  <p data-part="row-problems" className="m-0 mt-2 text-sm font-semibold text-red-text">
                    {bad.map((b) => t(`vl.p.${b}`, { days: settings.days })).join(" ")}
                  </p>
                ) : null}
                {rows.length > 1 ? (
                  <button type="button" className="mt-2 inline-flex min-h-11 items-center gap-1.5 text-sm font-semibold text-muted hover:text-ink" aria-label={t("vl.remove.who", { name: r.name || String(i + 1) })} onClick={() => setRows((was) => was.filter((x) => x.key !== r.key))}>
                    <X aria-hidden="true" className="size-4" />
                    {t("vl.remove")}
                  </button>
                ) : null}
              </li>
            );
          })}
        </ul>
        <div>
          <button type="button" className={btnQuiet} disabled={rows.length >= settings.maxPeople} onClick={() => setRows((was) => [...was, row(EMPTY)])}>
            <Plus aria-hidden="true" className="mr-1.5 inline size-4" />
            {t("vl.add")}
          </button>
        </div>
      </section>

      <section aria-label={t("vl.agree.label")} className={surface}>
        <Tick id="vl-agree" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} label={<span lang={settings.statementLanguage} className="text-base font-semibold leading-snug text-ink">{settings.statement}</span>} sub={t("vl.agree.help", { days: settings.days })} />
        <button type="button" data-action="send" className={`${btnMain} mt-3`} disabled={busy || !agreed || filled.length === 0} onClick={() => void send()}>
          {busy ? t("vl.busy") : t("vl.send")}
        </button>
        <p className={mutedText}>{t("vl.send.help")}</p>
        {error ? (
          <p role="alert" className={alertBox}>
            {t(`vl.err.${error}`)}
          </p>
        ) : null}
      </section>
    </div>
  );
}
