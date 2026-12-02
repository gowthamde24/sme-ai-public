"use client";

import Link from "next/link";
import * as React from "react";

import { DEFAULT_TAG, FIELD_KEYS, MAX_FILE_BYTES, importTagsFor, mappingHasContact, rupeesToPaise, type Basis, type Failure, type ImportBody, type ImportResult, type Mapping, type Out, type ReadBody, type ReadKind, type ReadResult, type SheetAccess, type SheetLink, type SheetLinkBody, type SourceTag } from "@/lib/lead-desk/imports/types";
import { BASES } from "@/lib/lead-desk/imports/types";

import { Pill } from "../parts";
import { alertBox, btnMain, btnQuiet, dataTable, dataTd, dataThCol, dataTr, fieldHelp, fieldInput, fieldLabel, fieldTextarea, listPlain, noteBox, okBox, surface, tableWrap, warnBox } from "../ui";
import { indiaClock, indiaDay } from "../today/time";
import { makeT, type Words } from "../words";
import { FailureNote } from "./FailureNote";
import type { ImportActions } from "./ImportScreen";
import { SheetLinkRow } from "./SheetLinkRow";

const READ_ERR = "down" as const;
const WRITE_ERR = "unconfirmed" as const;
const whenOf = (iso: string) => `${indiaDay(iso)} ${indiaClock(iso)}`;
const SHEET_URL = /^https:\/\/docs\.google\.com\/spreadsheets\/\S+$/i;

function toBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("read"));
    reader.onload = () => {
      const url = String(reader.result ?? "");
      const at = url.indexOf("base64,");
      if (at < 0) reject(new Error("read"));
      else resolve(url.slice(at + 7));
    };
    reader.readAsDataURL(file);
  });
}
/** The words of a Failure the server answered with: only a closed word is trusted from the network. */
function failureFrom(v: unknown, fallback: Failure["error"]): Failure {
  const r = typeof v === "object" && v !== null ? (v as Record<string, unknown>) : {};
  const error = typeof r.error === "string" && /^[a-z_]{1,40}$/.test(r.error) ? r.error : fallback;
  const reason = typeof r.reason === "string" && /^[a-z_]{1,30}$/.test(r.reason) ? r.reason : undefined;
  return { ok: false, error: error as Failure["error"], ...(reason ? { reason: reason as Failure["reason"] } : {}) };
}
/** What the one box holds: a Google Sheets link on its own is a sheet; any other text is a pasted list. */
export function kindOfText(text: string): ReadKind {
  return SHEET_URL.test(text.trim()) ? "sheet" : "paste";
}

type Props = {
  words: Words;
  base: string;
  role: "owner" | "admin" | "sales";
  test: boolean;
  /** Where a FILE goes (a server action's body is too small for 3 MB): `/app/tenants/{id}/import/send`. */
  fileEndpoint: string;
  actions: ImportActions;
  sheets: { access: SheetAccess; links: SheetLink[] } | null;
  /** which source the page opens on (?source=) */
  start?: ReadKind;
  /** today's date as the lists are named ("Sheet 2 Dec"); a test passes its own */
  today?: () => Date;
};
type Answer = null | "asked" | "keep";
type Done = { kind: "import"; added: number; already: number; skipped: number; problems: ImportResult["problems"] } | { kind: "link"; link: SheetLink };

const pickBtn = (on: boolean) => `flex w-full flex-col items-start gap-1 rounded-xl border p-3 text-left ${on ? "border-ink bg-ink text-bg" : "border-edge bg-surface text-ink hover:bg-surface-2"} disabled:opacity-60`;

/**
 * ADD LEADS, ONE SCREEN (owner, 2 Dec 2026: "the Add leads process is far too long"). One box takes a Google Sheet link, a pasted list or a dropped file and works out which; the columns are read at once and shown in ONE line
 * (a table only when a column is not sure, under "Change columns"); the permission is ONE plain question with two buttons and its statement beside them; the consent record's other facts (list name, what for, how the numbers came,
 * cost, where from) are filled in for you under "Details (optional)" and are STILL sent, because the record is a legal record; a sheet is kept in sync by default; ONE final button; then a clear result.
 * Nothing is chosen for the person on the permission question: the button stays off until one of the two is pressed. The server enforces consent again; a Sales member can keep leads but not confirm.
 */
export function AddLeads({ words, base, role, test, fileEndpoint, actions, sheets, start = "file", today = () => new Date() }: Props) {
  const t = makeT(words);
  const canConfirm = role === "owner" || role === "admin";
  const [kind, setKind] = React.useState<ReadKind>(start);
  const [text, setText] = React.useState("");
  const [file, setFile] = React.useState<{ name: string; b64: string } | null>(null);
  const [fileNote, setFileNote] = React.useState<null | "big" | "fail">(null);
  const [dragging, setDragging] = React.useState(false);
  const [read, setRead] = React.useState<ReadResult | null>(null);
  const [choice, setChoice] = React.useState<(string | null)[]>([]);
  const [answer, setAnswer] = React.useState<Answer>(canConfirm ? null : "keep");
  const [keepSync, setKeepSync] = React.useState(true);
  const [d, setD] = React.useState<{ list_name: string | null; purpose: string | null; how: string | null; basis: Basis; cost: string; source: SourceTag | null }>({ list_name: null, purpose: null, how: null, basis: BASES[0], cost: "", source: null });
  const [busy, setBusy] = React.useState<null | "read" | "add">(null);
  const [failure, setFailure] = React.useState<(Failure & { at: "read" | "add" }) | null>(null);
  const [done, setDone] = React.useState<Done | null>(null);
  const [links, setLinks] = React.useState<SheetLink[]>(sheets?.links ?? []);
  const pasted = React.useRef(false);
  const fileInput = React.useRef<HTMLInputElement | null>(null);
  const importId = React.useRef<{ key: string; id: string } | null>(null);
  const linkId = React.useRef<string | null>(null);

  const tabular = kind === "file" || kind === "sheet";
  const sheetUrl = kind === "sheet" ? text.trim() : "";
  const mapping: Mapping | null = React.useMemo(() => {
    if (!read || !tabular) return null;
    const m: Mapping = {};
    choice.forEach((f, i) => {
      if (f) (m as Record<string, number>)[f] = i;
    });
    return m;
  }, [read, tabular, choice]);
  const hasContact = !tabular || mappingHasContact(mapping);
  const kindWord = t(`al.kind.${kind === "sheet" ? "sheet" : kind === "paste" ? "list" : kind === "vcard" ? "contacts" : "file"}`);
  const date = today().toLocaleDateString("en-IN", { day: "numeric", month: "short" });
  const listName = d.list_name ?? `${kindWord} ${date}`;
  const purpose = d.purpose ?? t("al.def.purpose");
  const how = d.how ?? t("al.def.how", { kind: kindWord.toLowerCase() });
  const costPaise = rupeesToPaise(d.cost);
  const costBad = costPaise === null;
  const source: SourceTag = d.source ?? DEFAULT_TAG[kind];
  const detailsBad = answer === "asked" && (listName.trim() === "" || listName.length > 120 || purpose.trim() === "" || purpose.length > 300 || how.trim() === "" || how.length > 300);
  const syncing = kind === "sheet" && keepSync && canConfirm && sheets !== null;
  const unsure = read !== null && tabular && (read.needs_confirmation || !mappingHasContact(mapping) || read.columns.some((c, i) => choice[i] && (c.confidence === "weak" || c.confidence === "ai")));
  const ready = read !== null && hasContact && answer !== null && !costBad && !detailsBad && busy === null;
  const everyMin = links.find((l) => typeof l.sync_every_min === "number")?.sync_every_min ?? null;

  const reset = (next: ReadKind, keepText = false) => {
    setKind(next);
    setRead(null);
    setChoice([]);
    setDone(null);
    setFailure(null);
    setFileNote(null);
    if (!keepText) setText("");
    setFile(null);
    setD((x) => ({ ...x, source: null, list_name: null, how: null }));
  };

  const readBodyOf = (input: { kind: ReadKind; text: string; file: { name: string; b64: string } | null }): ReadBody => ({
    kind: input.kind,
    filename: input.kind === "file" || input.kind === "vcard" ? (input.file?.name ?? null) : null,
    content_base64: (input.kind === "file" || input.kind === "vcard") && input.file ? input.file.b64 : null,
    text: input.kind === "paste" ? input.text : null,
    sheet_url: input.kind === "sheet" ? input.text.trim() : null,
    use_ai: true,
  });

  /** A file goes to the route (a server action's body is too small for it); everything else through the server actions. */
  async function send<T>(step: "read" | "import", k: ReadKind, body: unknown, action: (b: never) => Promise<Out<T>>): Promise<Out<T>> {
    try {
      if (k === "file") {
        const response = await fetch(`${fileEndpoint}/${step}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
        const json: unknown = await response.json().catch(() => null);
        if (typeof json === "object" && json !== null && (json as { ok?: unknown }).ok === true) return { ok: true, data: (json as { data: T }).data };
        return failureFrom(json, step === "import" ? WRITE_ERR : READ_ERR);
      }
      return await action(body as never);
    } catch {
      return { ok: false, error: step === "import" ? WRITE_ERR : READ_ERR };
    }
  }

  async function doRead(input: { kind: ReadKind; text: string; file: { name: string; b64: string } | null }) {
    setBusy("read");
    setFailure(null);
    setRead(null);
    setDone(null);
    const out = await send<ReadResult>("read", input.kind, readBodyOf(input), actions.read as never);
    setBusy(null);
    if (!out.ok) return setFailure({ ...out, at: "read" });
    setRead(out.data);
    const m = out.data.mapping ?? {};
    setChoice(out.data.columns.map((c) => (Object.entries(m).find(([, i]) => i === c.index)?.[0] as string | undefined) ?? c.field ?? null));
  }

  async function onFile(f: File | null | undefined) {
    if (!f) return;
    setFileNote(null);
    const k: ReadKind = /\.vcf$/i.test(f.name) ? "vcard" : "file";
    if (f.size > MAX_FILE_BYTES) {
      reset(k);
      return setFileNote("big");
    }
    let picked: { name: string; b64: string };
    try {
      picked = { name: f.name, b64: await toBase64(f) };
    } catch {
      reset(k);
      return setFileNote("fail");
    }
    reset(k);
    setFile(picked);
    await doRead({ kind: k, text: "", file: picked });
  }

  const onBox = (value: string) => {
    const k = kindOfText(value);
    const wasPaste = pasted.current;
    pasted.current = false;
    setText(value);
    setFile(null);
    setRead(null);
    setChoice([]);
    setDone(null);
    setFailure(null);
    if (value.trim() === "") return;
    setKind(k);
    // a pasted link or list is read at once; typing waits for the button
    if (wasPaste || (k === "sheet" && SHEET_URL.test(value.trim()))) void doRead({ kind: k, text: value, file: null });
  };

  async function doAdd() {
    if (!read || !ready) return;
    setBusy("add");
    setFailure(null);
    const consent = answer === "asked" ? ({ confirmed: true, list_name: listName.trim(), purpose: purpose.trim(), basis: d.basis, how_collected: how.trim() } as const) : null;
    const cost = typeof costPaise === "number" ? costPaise : null;
    if (syncing && mapping) {
      if (!linkId.current) linkId.current = crypto.randomUUID();
      const body: SheetLinkBody = { link_id: linkId.current, sheet_url: sheetUrl, mapping, consent, cost_per_lead_paise: cost };
      let out: Out<SheetLink>;
      try {
        out = await actions.createLink(body);
      } catch {
        out = { ok: false, error: WRITE_ERR };
      }
      setBusy(null);
      if (!out.ok) return setFailure({ ...out, at: "add" });
      const link = out.data;
      setLinks((all) => [link, ...all.filter((x) => x.id !== link.id)]);
      return setDone({ kind: "link", link });
    }
    const body: ImportBody = { ...readBodyOf({ kind, text, file }), mapping, source, consent_confirmed: consent !== null, import_id: "", consent, cost_per_lead_paise: cost };
    // the same content keeps the same id, so a retry after a dropped connection cannot add the list twice
    const key = JSON.stringify({ ...body, import_id: "" });
    if (!importId.current || importId.current.key !== key) importId.current = { key, id: crypto.randomUUID() };
    body.import_id = importId.current.id;
    const out = await send<ImportResult>("import", kind, body, actions.import as never);
    setBusy(null);
    if (!out.ok) return setFailure({ ...out, at: "add" });
    const c = out.data.counts;
    setDone({ kind: "import", added: c.ready, already: c.duplicates_merged + c.duplicates_in_file + c.already_imported, skipped: c.invalid + c.dnd + c.blocked, problems: out.data.problems });
  }

  const recognised = read ? [...new Set(choice.filter((f): f is string => !!f && (FIELD_KEYS as readonly string[]).includes(f)))] : [];
  const fieldsLine = recognised.map((f) => t(`al.field.${f}`)).join(", ");
  const rows = read?.rows ?? 0;

  const restart = () => {
    importId.current = null;
    linkId.current = null;
    setAnswer(canConfirm ? null : "keep");
    setKeepSync(true);
    setD({ list_name: null, purpose: null, how: null, basis: BASES[0], cost: "", source: null });
    reset(kind === "sheet" ? "file" : kind);
  };

  return (
    <div className="flex flex-col gap-4" data-part="add-leads">
      {test ? <p role="note" className={noteBox}>{t("li.mock")}</p> : null}

      {done ? (
        <section aria-labelledby="al-done" className={surface} data-part="al-done">
          <h2 id="al-done" className="m-0 font-display text-xl font-bold">
            {done.kind === "link" ? t("al.done.link") : t("al.done.title")}
          </h2>
          {done.kind === "import" ? (
            <>
              <p className="mb-0 mt-2 text-lg font-semibold" data-part="al-result">{t("al.result", { added: done.added, already: done.already, skipped: done.skipped })}</p>
              {done.problems.length > 0 || done.skipped > 0 ? (
                <details className="mt-1" data-part="al-why">
                  <summary className="flex min-h-11 cursor-pointer items-center font-semibold text-brand-text">{t("li.link.why")}</summary>
                  <ul className={listPlain + " !mt-1 !gap-1"}>
                    {done.problems.slice(0, 20).map((p) => (
                      <li key={`${p.row}-${p.reason}`} className="text-base">
                        <span className="font-semibold">{t("li.pv.row", { n: p.row })}</span>: {t(`li.problem.${p.reason}`) === `li.problem.${p.reason}` ? t("li.problem.row_refused") : t(`li.problem.${p.reason}`)}
                      </li>
                    ))}
                  </ul>
                </details>
              ) : null}
              {answer === "keep" ? <p className={fieldHelp}>{t("al.keep.hint")}</p> : null}
            </>
          ) : (
            <ul className={listPlain}>
              <SheetLinkRow words={words} link={done.link} whenOf={whenOf} actions={{ linkAct: actions.linkAct, listLinks: actions.listLinks }} watch onLink={(next) => (setLinks((all) => all.map((x) => (x.id === next.id ? next : x))), setDone({ kind: "link", link: next }))} />
            </ul>
          )}
          <div className="mt-3 flex flex-wrap gap-2">
            <Link href={`${base}/lead-desk`} className={btnMain}>{t("al.goto")}</Link>
            <button type="button" className={btnQuiet} onClick={restart}>{t("al.more")}</button>
          </div>
        </section>
      ) : (
        <>
          <section aria-labelledby="al-box-h" className={surface}>
            <h2 id="al-box-h" className="m-0 font-display text-lg font-bold">{t("al.box.label")}</h2>
            <div
              className={`mt-3 rounded-xl border-2 border-dashed p-3 ${dragging ? "border-ink bg-surface-2" : "border-edge"}`}
              onDragOver={(e) => (e.preventDefault(), setDragging(true))}
              onDragLeave={() => setDragging(false)}
              onDrop={(e) => (e.preventDefault(), setDragging(false), void onFile(e.dataTransfer.files?.[0]))}
              data-part="al-box"
            >
              {file ? (
                <p className="m-0 font-semibold [overflow-wrap:anywhere]" data-part="al-file">{t("li.file.picked", { name: file.name })}</p>
              ) : (
                <textarea
                  id="al-box"
                  aria-labelledby="al-box-h"
                  rows={4}
                  className={fieldTextarea}
                  value={text}
                  placeholder={kind === "sheet" ? t("al.box.ph.sheet") : t("al.box.ph")}
                  onPaste={() => (pasted.current = true)}
                  onChange={(e) => onBox(e.target.value)}
                />
              )}
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <button type="button" className={btnQuiet} onClick={() => fileInput.current?.click()}>{t("li.file.choose")}</button>
                <input ref={fileInput} type="file" accept=".xlsx,.xls,.csv,.vcf,text/csv,text/vcard" className="sr-only" tabIndex={-1} aria-hidden="true" onChange={(e) => void onFile(e.target.files?.[0])} />
                {!file && text.trim() !== "" && !read && busy === null && !SHEET_URL.test(text.trim()) ? (
                  <button type="button" className={btnMain} onClick={() => void doRead({ kind, text, file: null })}>{t("li.read")}</button>
                ) : null}
              </div>
              <p className={fieldHelp + " !mb-0"}>{t("al.box.hint")}</p>
            </div>
            <div role="radiogroup" aria-label={t("li.src.title")} className="mt-3 flex flex-wrap gap-2">
              {(["file", "sheet", "paste", "vcard"] as const).map((k) => (
                <button
                  key={k}
                  type="button"
                  role="radio"
                  aria-checked={kind === k}
                  className={`min-h-[44px] rounded-md border px-3 text-sm font-semibold ${kind === k ? "border-ink bg-ink text-bg" : "border-edge bg-surface text-ink hover:bg-surface-2"}`}
                  onClick={() => {
                    reset(k);
                    if (k === "file" || k === "vcard") fileInput.current?.click();
                  }}
                >
                  {kind === k ? <span aria-hidden="true">✓ </span> : null}
                  {t(`li.src.${k}`)}
                </button>
              ))}
            </div>
            {fileNote ? <p role="alert" className={alertBox}>{t(fileNote === "big" ? "li.file.big" : "li.file.fail")}</p> : null}
            {busy === "read" ? <p role="status" className="mb-0 mt-3 text-sm font-medium">{t("li.reading")}</p> : null}
            {failure?.at === "read" ? <FailureNote words={words} failure={failure} /> : null}
          </section>

          {read ? (
            <section aria-label={t("al.found.title")} className={surface} data-part="al-found">
              <p className="m-0 text-lg font-semibold" data-part="al-found-line">
                {tabular ? (unsure ? t(rows === 1 ? "al.found.unsure.one" : "al.found.unsure", { n: rows }) : t(rows === 1 ? "al.found.one" : "al.found", { n: rows, fields: fieldsLine })) : t(rows === 1 ? "al.found.list.one" : "al.found.list", { n: rows })}
              </p>
              {read.warnings.map((w) => (
                <p key={w} className={fieldHelp}>{t(`li.warn.${w}`)}</p>
              ))}
              {tabular ? (
                <details className="mt-2" open={unsure} data-part="al-columns" key={unsure ? "open" : "closed"}>
                  <summary className="flex min-h-11 cursor-pointer items-center font-semibold text-brand-text">{t("al.columns")}</summary>
                  <div className={tableWrap}>
                    <table className={dataTable}>
                      <thead>
                        <tr>
                          <th scope="col" className={dataThCol}>{t("li.map.col")}</th>
                          <th scope="col" className={dataThCol}>{t("li.map.samples")}</th>
                          <th scope="col" className={dataThCol}>{t("li.map.means")}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {read.columns.map((c, i) => (
                          <tr key={c.index} className={dataTr}>
                            <td className={dataTd + " font-semibold [overflow-wrap:anywhere]"} data-label={t("li.map.col")}>{c.header || t("li.map.empty")}</td>
                            <td className={dataTd + " text-muted [overflow-wrap:anywhere]"} data-label={t("li.map.samples")}>{c.samples.filter((s) => s !== "").join(" · ") || t("li.map.empty")}</td>
                            <td className={dataTd} data-label={t("li.map.means")}>
                              <div className="flex flex-wrap items-center gap-2">
                                <select aria-label={`${t("li.map.means")}: ${c.header}`} className={fieldInput + " !w-auto min-w-44"} value={choice[i] ?? ""} onChange={(e) => (setChoice((old) => old.map((x, j) => (j === i ? e.target.value || null : e.target.value && x === e.target.value ? null : x))), setDone(null))}>
                                  <option value="">{t("li.field.ignore")}</option>
                                  {FIELD_KEYS.map((f) => (
                                    <option key={f} value={f}>{t(`li.field.${f}`)}</option>
                                  ))}
                                </select>
                                <Pill tone={c.confidence === "exact" ? "green" : c.confidence === "partial" ? "info" : c.confidence === "weak" ? "amber" : c.confidence === "ai" ? "brand" : "neutral"}>{t(`li.map.conf.${c.confidence}`)}</Pill>
                              </div>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  {!mappingHasContact(mapping) ? <p role="alert" className={warnBox}>{t("li.map.need")}</p> : null}
                </details>
              ) : null}
            </section>
          ) : null}

          {read ? (
            <section aria-labelledby="al-ask" className={surface} data-part="al-ask">
              <h2 id="al-ask" className="m-0 font-display text-lg font-bold">{t("al.ask")}</h2>
              {canConfirm ? (
                <div role="radiogroup" aria-labelledby="al-ask" className="mt-3 grid gap-2 sm:grid-cols-2">
                  <button type="button" role="radio" aria-checked={answer === "asked"} className={pickBtn(answer === "asked")} onClick={() => setAnswer("asked")} data-part="al-yes">
                    <span className="text-[16px] font-semibold">{answer === "asked" ? <span aria-hidden="true">✓ </span> : null}{t("al.yes")}</span>
                    <span className="text-sm">{t("al.yes.hint")}</span>
                  </button>
                  <button type="button" role="radio" aria-checked={answer === "keep"} className={pickBtn(answer === "keep")} onClick={() => setAnswer("keep")} data-part="al-keep">
                    <span className="text-[16px] font-semibold">{answer === "keep" ? <span aria-hidden="true">✓ </span> : null}{t("al.keep")}</span>
                    <span className="text-sm">{t("al.keep.hint")}</span>
                  </button>
                </div>
              ) : (
                <p className="mb-0 mt-2 text-base" data-part="al-sales">{t("li.consent.sales")} {t("al.keep.hint")}</p>
              )}

              <details className="mt-4" data-part="al-details">
                <summary className="flex min-h-11 cursor-pointer items-center font-semibold text-brand-text">{t("al.details")}</summary>
                <p className={fieldHelp}>{t("al.details.hint")}</p>
                <div className="grid gap-4 sm:grid-cols-2">
                  {answer === "asked" ? (
                    <>
                      <div>
                        <label htmlFor="al-list" className={fieldLabel}>{t("li.consent.list_name")}</label>
                        <input id="al-list" className={fieldInput} value={listName} maxLength={120} onChange={(e) => setD({ ...d, list_name: e.target.value })} />
                      </div>
                      <div>
                        <label htmlFor="al-purpose" className={fieldLabel}>{t("li.consent.purpose")}</label>
                        <input id="al-purpose" className={fieldInput} value={purpose} maxLength={300} onChange={(e) => setD({ ...d, purpose: e.target.value })} />
                      </div>
                      <div>
                        <label htmlFor="al-how" className={fieldLabel}>{t("li.consent.how")}</label>
                        <input id="al-how" className={fieldInput} value={how} maxLength={300} onChange={(e) => setD({ ...d, how: e.target.value })} />
                      </div>
                      <div>
                        <label htmlFor="al-basis" className={fieldLabel}>{t("li.consent.basis")}</label>
                        <select id="al-basis" className={fieldInput} value={d.basis} onChange={(e) => setD({ ...d, basis: e.target.value as Basis })}>
                          {BASES.map((b) => (
                            <option key={b} value={b}>{t(`li.consent.basis.${b}`)}</option>
                          ))}
                        </select>
                      </div>
                    </>
                  ) : null}
                  <div>
                    <label htmlFor="al-source" className={fieldLabel}>{t("li.source.title")}</label>
                    <select id="al-source" className={fieldInput} value={source} onChange={(e) => setD({ ...d, source: e.target.value as SourceTag })} disabled={syncing}>
                      {importTagsFor(kind).map((tag) => (
                        <option key={tag} value={tag}>{t(`li.tag.${tag}`)}</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label htmlFor="al-cost" className={fieldLabel}>{t("li.cost.label")}</label>
                    <input id="al-cost" inputMode="decimal" className={fieldInput + (costBad ? " border-red-text" : "")} value={d.cost} aria-invalid={costBad} onChange={(e) => setD({ ...d, cost: e.target.value })} />
                    <p className={fieldHelp}>{costBad ? t("li.cost.bad") : t("li.cost.hint")}</p>
                  </div>
                </div>
              </details>

              {kind === "sheet" && canConfirm && sheets ? (
                <label className="mt-4 flex min-h-11 items-center gap-3 text-base" data-part="al-sync">
                  <input type="checkbox" className="size-5 accent-brand-text" checked={keepSync} onChange={(e) => setKeepSync(e.target.checked)} />
                  {everyMin ? t("al.keepsync.n", { n: everyMin }) : t("al.keepsync")}
                </label>
              ) : null}

              <div className="mt-4 flex flex-col gap-2">
                <button type="button" className={btnMain} disabled={!ready} onClick={() => void doAdd()} data-part="al-add">
                  {busy === "add" ? t("al.adding") : syncing ? t("al.add.sync") : t("al.add")}
                </button>
                {answer === null && canConfirm ? <p className={fieldHelp + " !mt-0"} data-part="al-choose">{t("al.choose")}</p> : null}
                {detailsBad ? <p role="alert" className={warnBox + " !mt-0"}>{t("al.details.bad")}</p> : null}
                {failure?.at === "add" ? <FailureNote words={words} failure={failure} /> : null}
              </div>
            </section>
          ) : null}
        </>
      )}

      {canConfirm && sheets && links.length > 0 && !done ? (
        <section aria-labelledby="al-links" className={surface} id="sheets">
          <h2 id="al-links" className="m-0 font-display text-lg font-bold">{t("li.links.title")}</h2>
          <ul className={listPlain}>
            {links.map((l) => (
              <SheetLinkRow key={l.id} words={words} link={l} whenOf={whenOf} actions={{ linkAct: actions.linkAct, listLinks: actions.listLinks }} onLink={(next) => setLinks((all) => all.map((x) => (x.id === next.id ? next : x)))} />
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}
