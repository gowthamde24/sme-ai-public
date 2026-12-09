"use client";

import { useRouter } from "next/navigation";
import * as React from "react";

import type { Column } from "@/lib/lists/types";

import { btnMain, btnQuiet, fieldInput, fieldLabel } from "../ui";
import { makeT, type Words } from "../words";
import { cardBox } from "../Card";

export type PasteReply = { ok: true; created: number; updated: number } | { ok: false; error: string };

/** One pasted line as a name and, when the list has a free-text column for it, a note: "Pure silk meenakari sarees - 100" (a dash, an en dash or a tab separates them). */
export function parsePasted(text: string, noteKey: string | null): { name: string; cells: Record<string, string> }[] {
  const seen = new Set<string>();
  const out: { name: string; cells: Record<string, string> }[] = [];
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trim();
    if (!line) continue;
    const m = noteKey ? line.match(/^(.*?)\s*(?:\t|\s[-–—]\s)\s*(.+)$/) : null;
    const name = (m ? m[1] : line).trim();
    const note = m ? m[2].trim() : "";
    const key = name.toLowerCase();
    if (!name || seen.has(key)) continue;
    seen.add(key);
    out.push({ name, cells: noteKey && note ? { [noteKey]: note } : {} });
  }
  return out;
}

/**
 * "Paste a list" (9 Dec 2026, the shop that thinks in collections): paste the names, one on each line, and every line becomes a row of THIS list (a collection of sarees, a course, a property). A note after a dash goes
 * into the list's free-text column when it has one. Nothing is read from a file; the rows are saved with the same call the sheet import uses, and the owner fills prices and photos after. Same words for every kind of business.
 */
export function PasteNames({ words, columns, commit }: { words: Words; columns: readonly Column[]; commit: (rows: { name: string; cells: Record<string, string> }[]) => Promise<PasteReply> }) {
  const t = makeT(words);
  const router = useRouter();
  const [open, setOpen] = React.useState(false);
  const [text, setText] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [message, setMessage] = React.useState<{ ok: boolean; text: string } | null>(null);
  const noteKey = columns.slice(1).find((c) => c.type === "text" && c.role === null && c.key)?.key ?? null;
  const rows = React.useMemo(() => parsePasted(text, noteKey), [text, noteKey]);
  const add = async () => {
    if (rows.length === 0 || busy) return;
    setBusy(true);
    setMessage(null);
    const r = await commit(rows.slice(0, 200));
    setBusy(false);
    if (r.ok) {
      setMessage({ ok: true, text: t("wls.paste.done", { n: String(r.created + r.updated) }) });
      setText("");
      router.refresh();
    } else setMessage({ ok: false, text: r.error });
  };
  if (!open) {
    return (
      <p className="m-0">
        <button type="button" className={btnQuiet} onClick={() => setOpen(true)} data-part="paste-open">
          {t("wls.paste.open")}
        </button>
      </p>
    );
  }
  return (
    <section className={`${cardBox} flex flex-col gap-3`} data-part="paste-names" aria-label={t("wls.paste.title")}>
      <h2 className="m-0 text-[18px] font-semibold text-ink">{t("wls.paste.title")}</h2>
      <label className={fieldLabel} htmlFor="paste-names-text">{t("wls.paste.help")}</label>
      <textarea id="paste-names-text" className={`${fieldInput} min-h-40`} value={text} onChange={(e) => setText(e.target.value)} disabled={busy} placeholder={t("wls.paste.placeholder")} />
      <p className="m-0 text-[14px] text-muted" aria-live="polite">{rows.length > 0 ? t("wls.paste.count", { n: String(rows.length) }) : t("wls.paste.none")}</p>
      {message ? <p role={message.ok ? "status" : "alert"} className="m-0 text-[15px] font-semibold text-ink">{message.text}</p> : null}
      <div className="flex flex-wrap gap-3">
        <button type="button" className={btnMain} disabled={rows.length === 0 || busy} onClick={() => void add()}>
          {busy ? t("wls.paste.busy") : t("wls.paste.add", { n: String(rows.length) })}
        </button>
        <button type="button" className={btnQuiet} disabled={busy} onClick={() => setOpen(false)}>
          {t("wls.paste.close")}
        </button>
      </div>
    </section>
  );
}
