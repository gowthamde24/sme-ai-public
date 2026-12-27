"use client";

import * as React from "react";

import type { Refusal, SetupField } from "@/lib/api/setup-draft";
import { formatRupeesShort } from "@/lib/money";

import { btnMain, btnQuiet, link, pillAmber, pillGreen, pillInfo, pillNeutral, surfaceFlat, warnBox } from "../../ui";
import { errorLine } from "../../visits/styles";
import type { Say } from "../../words";
import { Editor } from "./Editor";
import { formOf, hoursLines, labelOf, readForm, sendsOf, unfinished, wrongWith, type Note, type Row, type Saved, type Told } from "./logic";
import { quietButton } from "@/components/v2/quiet-button";

/** A list of prices: the thing on the left, its price on the right, so a wrong number is seen at a glance. */
function Priced({ lines }: { lines: [string, string][] }) {
  return (
    <ul data-part="value" className="m-0 flex list-none flex-col divide-y divide-line p-0 text-base text-ink">
      {lines.map(([name, price], i) => (
        <li key={i} className="flex items-baseline justify-between gap-3 py-1.5">
          <span className="min-w-0 [overflow-wrap:anywhere]">{name}</span> <b className="max-w-[60%] text-right tabular-nums">{price}</b>
        </li>
      ))}
    </ul>
  );
}
function Lines({ lines }: { lines: string[] }) {
  return (
    <ul data-part="value" className="m-0 flex list-disc flex-col gap-0.5 pl-5 text-base font-semibold text-ink [overflow-wrap:anywhere]">
      {lines.map((l, i) => (
        <li key={i}>{l}</li>
      ))}
    </ul>
  );
}

/** The answer in plain words. One amount is one price. */
function Value({ told, t }: { told: Told; t: Say }) {
  switch (told.field) {
    case "hours":
      return <Lines lines={hoursLines(told.value, t)} />;
    case "items":
      return <Lines lines={told.value.map((i) => i.name)} />;
    case "never_promise":
      return <Lines lines={told.value} />;
    case "prices":
      return <Priced lines={told.value.map((p) => [p.name, formatRupeesShort(p.paise)])} />;
    case "price_ranges":
      return <Priced lines={told.value.map((p) => [p.name, p.from_paise === p.up_to_paise ? formatRupeesShort(p.from_paise) : t("knows.fact.range", { from: formatRupeesShort(p.from_paise), to: formatRupeesShort(p.up_to_paise) })])} />;
    default:
      return (
        <p data-part="value" className="m-0 text-lg font-semibold text-ink [overflow-wrap:anywhere]">
          {told.value}
        </p>
      );
  }
}

/** Sign-in opens beside this page, so nothing typed here is lost. */
export function SignInAgain({ base, t }: { base: string; t: Say }) {
  return (
    <a href={`/login?next=${encodeURIComponent(base)}`} target="_blank" rel="noopener" className={link}>
      {t("og.signin")}
    </a>
  );
}

/** What is looked at first, prices before all else. */
const LOOK = [["price_ranges", "prices"], ["items"], ["hours"]] as const;

type Props = {
  start: readonly Row[];
  /** the answers came from a photo or a file, not from what the person said */
  fromFile: boolean;
  /** the owner named more things than one list holds: only the first ones are here (the draft's `itemsCut`) */
  cut?: boolean;
  /** how many things there were before the cut (C1's `items_total`); absent = not said: the sentence without it */
  total?: number;
  /** the fields this person's role cannot save (C1's `owner_only`, an Admin's): those rows say so and are never sent; absent (an older API) = the confirm's own refusal says it */
  ownerOnly?: readonly SetupField[];
  base: string;
  t: Say;
  heading: React.Ref<HTMLHeadingElement>;
  /** One confirm. null = the API answered saved: true; else why not. */
  send: (part: Told) => Promise<Refusal | null>;
  onSaved: (saved: Saved) => void;
  /** The draft ran out: the rows the person had changed, to be shown again. */
  onExpired: (kept: Row[]) => void;
  /** `left`: the names of answers that were not saved. */
  onDone: (left: string[]) => void;
};

/**
 * All answers on one page (22 Dec 2026): look, change what is wrong, one button. The button confirms the rows one after another; each row says for itself whether it is saved, a refusal does not stop the others, and "Try again" sends only what is
 * not saved. The page is left by itself only when every answer on it was saved.
 */
export function ReviewStep({ start, fromFile, cut = false, total, ownerOnly = [], base, t, heading, send, onSaved, onExpired, onDone }: Props) {
  const [rows, setRows] = React.useState<readonly Row[]>(start);
  const [busy, setBusy] = React.useState(false);
  const [status, setStatus] = React.useState("");
  const [alert, setAlert] = React.useState<{ n: number; text: string } | null>(null);
  const lock = React.useRef(false); // set before the first await: a double press never sends twice
  const box = React.useRef<HTMLDivElement>(null);

  /** only the Owner may save it (each part of a mixed price list counts) */
  const locked = (r: Row): boolean => ownerOnly.includes(r.question.field) || (r.told !== null && sendsOf(r.told).some((p) => ownerOnly.includes(p.field)));
  const patch = (row: Row, change: Partial<Row>) => setRows((all) => all.map((r) => (r.question.field === row.question.field ? { ...r, ...change } : r)));
  const name = (r: Row) => t(labelOf(r));
  const names = (some: readonly Row[]) => some.map(name).join(", ");
  const say = (text: string) => setAlert((a) => ({ n: (a?.n ?? 0) + 1, text }));
  const noteText = ({ key, n, day }: Note) => t(key, { ...(n === undefined ? {} : { n }), ...(day ? { day: t(`sv6.hours.${day}`) } : {}) });
  /** once the change is on the screen */
  const focusIn = (field: string, what: string) => requestAnimationFrame(() => box.current?.querySelector<HTMLElement>(`[data-field="${field}"] :is(${what})`)?.focus());

  function open(row: Row) {
    if (lock.current) return;
    const form = row.typed ?? formOf(row.question);
    patch(row, { open: { form, start: JSON.stringify(form) }, note: null });
    setAlert(null);
    focusIn(row.question.field, "input, textarea, select");
  }
  function close(row: Row, change: Partial<Row> = {}) {
    patch(row, { open: null, note: null, ...change });
    setAlert(null);
    focusIn(row.question.field, "[data-part=open]");
  }
  function use(row: Row) {
    if (!row.open) return;
    const read = readForm(row.question, row.open.form);
    if (!read.ok) return patch(row, { note: read.note });
    close(row, { told: read.told, typed: row.open.form, state: "idle", sent: [], out: false });
  }

  /** false = an edit box still holds typing that was not taken over; it is said and shown. */
  function allWritten(): boolean {
    const writing = rows.filter(unfinished);
    if (writing.length === 0) return true;
    say(t("og.err.open", { what: names(writing) }));
    focusIn(writing[0].question.field, "input, textarea, select");
    return false;
  }

  async function saveAll() {
    if (lock.current || !allWritten()) return;
    lock.current = true;
    setBusy(true);
    setAlert(null);
    setRows((all) => all.map((r) => (r.open ? { ...r, open: null, note: null } : r))); // boxes that were only looked at
    const failed: Row[] = [];
    const saved = new Set<Row>();
    for (const row of rows) {
      if (!row.told || row.state === "saved" || locked(row)) continue;
      setStatus(`${t("og.saving")} ${name(row)}`);
      patch(row, { state: "saving", note: null });
      let note = wrongWith(row.told);
      let sent = row.sent;
      for (const part of note ? [] : sendsOf(row.told).filter((p) => !row.sent.includes(p.field))) {
        const refused = await send(part);
        if (refused === "draft_expired") return onExpired(rows.filter((r) => r.state !== "saved" && !saved.has(r) && (r.typed || r.out))); // (this page is leaving the screen: it stays locked)
        if (refused) {
          note = { key: `og.err.${refused}` };
          break;
        }
        sent = [...sent, part.field];
      }
      patch(row, { state: note ? "failed" : "saved", note, sent });
      if (note) failed.push(row);
      else {
        saved.add(row);
        setStatus(t("og.saved", { what: name(row) }));
        onSaved({ field: row.told.field, value: row.told.value, drafted: row.question.answer?.value ?? null });
      }
    }
    if (failed.length === 0) return onDone(rows.filter((r) => r.told && locked(r)).map(name));
    lock.current = false;
    setBusy(false);
    say(t("og.err.some", { what: names(failed) }));
  }

  const told = rows.filter((r) => r.told);
  const untold = rows.filter((r) => !r.told);
  const waiting = told.filter((r) => r.state !== "saved" && !locked(r));
  const ownerLine = <p data-part="owner-only" className="m-0 text-sm text-muted">{t("og.err.forbidden_field")}</p>;
  const tried = !busy && told.some((r) => r.state === "failed");
  const look = LOOK.flatMap((fields) => told.find((r) => (fields as readonly string[]).includes(r.question.field)) ?? []);
  const wait = "aria-disabled:opacity-60";

  const editor = (row: Row) => {
    const { field } = row.question;
    const errorId = row.note ? `og-${field}-problem` : undefined;
    return row.open ? (
      <form
        noValidate
        className="flex min-w-0 flex-col gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          use(row);
        }}
      >
        <Editor id={`og-${field}`} field={field} form={row.open.form} onChange={(form) => patch(row, { open: { form, start: row.open?.start ?? "" } })} t={t} errorId={errorId} />
        {row.note ? (
          <p id={errorId} role="alert" className={`${errorLine} m-0`}>
            {noteText(row.note)}
          </p>
        ) : null}
        <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap">
          <button type="submit" className={btnMain}>
            {t("og.use")}
          </button>
          <button type="button" onClick={() => close(row, { state: "idle" })} className={btnQuiet}>
            {t("og.cancel")}
          </button>
          {row.told ? (
            <button type="button" onClick={() => close(row, { told: null, out: true, state: "idle", sent: [] })} className={btnQuiet}>
              {t("og.leave")}
            </button>
          ) : null}
        </div>
      </form>
    ) : null;
  };
  const opener = (row: Row, word: string) => (
    <button type="button" data-part="open" aria-disabled={busy} aria-label={`${word}: ${name(row)}`} onClick={() => open(row)} className={`${btnQuiet} ${wait} shrink-0`}>
      {word}
    </button>
  );
  const title = (row: Row) => (
    <h3 tabIndex={-1} className="m-0 min-w-0 text-base font-bold text-ink outline-none [overflow-wrap:anywhere]">
      {name(row)}
    </h3>
  );

  return (
    <div ref={box} data-part="onego-review" className="flex min-w-0 flex-col gap-4">
      <p role="status" className="sr-only">
        {status}
      </p>
      <div>
        <h2 ref={heading} tabIndex={-1} className="m-0 font-display text-2xl font-semibold leading-tight text-ink outline-none">
          {t("og.review.title")}
        </h2>
        <p className="m-0 mt-1 text-base text-muted">{t("og.review.sub")}</p>
        {cut ? (
          <p data-part="items-cut" className="m-0 mt-2 text-base text-ink">
            {typeof total === "number" ? t("og.review.cut.total", { n: 50, total }) : t("og.review.cut", { n: 50 })}
          </p>
        ) : null}
      </div>

      {look.length > 0 ? (
        <div data-part="look" className={`${warnBox} mt-0 flex flex-col items-start`}>
          {look.map((r) => (
            <button key={r.question.field} type="button" onClick={() => focusIn(r.question.field, "h3")} className={`${quietButton} text-left`}>
              {t(`og.look.${r.question.field === "price_ranges" ? "prices" : r.question.field}`)}
            </button>
          ))}
        </div>
      ) : null}

      {told.length > 0 ? (
        <ul data-part="told" className="m-0 flex list-none flex-col gap-3 p-0">
          {told.map((row) => (
            <li key={row.question.field} data-field={row.question.field} data-state={row.state} className={`${surfaceFlat} flex min-w-0 flex-col gap-2 ${look.includes(row) ? "border-amber-text" : ""}`}>
              <div className="flex items-start justify-between gap-3">
                {title(row)}
                {row.state === "saved" ? <span className={`${pillGreen} shrink-0`}>{t("og.row.saved")}</span> : row.state === "saving" ? <span className={`${pillNeutral} shrink-0`}>{t("og.saving")}</span> : row.open || locked(row) ? null : opener(row, t("og.change"))}
              </div>
              {locked(row) ? ownerLine : null}
              {row.over ? <p className="m-0"><span className={pillInfo}>{t(`og.over.${row.over}`)}</span></p> : null}
              {row.open || !row.told ? null : <Value told={row.told} t={t} />}
              {row.question.answer?.words ? (
                <p data-part="words" className="m-0 text-sm text-muted [overflow-wrap:anywhere]">
                  {t(fromFile ? "og.read" : "og.said", { words: row.question.answer.words })}
                </p>
              ) : null}
              {row.typed && !row.open && row.state === "idle" ? <p className="m-0"><span className={pillAmber}>{t("og.edited")}</span></p> : null}
              {row.state === "failed" && row.note && !row.open ? (
                <p data-part="why" className={`${errorLine} m-0`}>
                  {t("og.err.notsaved")} {noteText(row.note)}
                </p>
              ) : null}
              {editor(row)}
            </li>
          ))}
        </ul>
      ) : null}

      {untold.length > 0 ? (
        <section data-part="untold" aria-labelledby="og-untold">
          <h3 id="og-untold" className="m-0 text-base font-bold text-ink">
            {t("og.untold")}
          </h3>
          <ul className="m-0 mt-1 flex list-none flex-col divide-y divide-line p-0">
            {untold.map((row) => (
              <li key={row.question.field} data-field={row.question.field} className="flex min-w-0 flex-col gap-2 py-2">
                {row.open ? (
                  <>
                    {title(row)}
                    {editor(row)}
                  </>
                ) : (
                  <div className="flex items-center justify-between gap-3">
                    <span className="min-w-0 text-base text-ink [overflow-wrap:anywhere]">{name(row)}</span>
                    {locked(row) ? null : opener(row, t("og.add"))}
                  </div>
                )}
                {locked(row) ? ownerLine : null}
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      {alert ? (
        <p key={alert.n} role="alert" data-part="alert" className={`${errorLine} m-0`}>
          {alert.text}
        </p>
      ) : null}
      {tried && told.some((r) => r.note?.key === "og.err.signed_out") ? <SignInAgain base={base} t={t} /> : null}
      <div className="flex flex-col gap-3 sm:flex-row">
        <button type="button" aria-disabled={busy} onClick={() => (waiting.length > 0 ? void saveAll() : !lock.current && allWritten() && onDone(told.filter(locked).map(name)))} className={`${btnMain} ${wait}`}>
          {t(busy ? "og.saving" : waiting.length === 0 ? "og.done.finish" : tried ? "og.again" : "og.all")}
        </button>
        {/* an answer that cannot be saved must not hold the person here; the Owner's answers (owner_only) are named as not saved on every way out, as after a save */}
        {tried ? (
          <button type="button" onClick={() => !lock.current && allWritten() && onDone([...waiting, ...told.filter(locked)].map(name))} className={btnQuiet}>
            {t("og.without")}
          </button>
        ) : null}
      </div>
    </div>
  );
}
