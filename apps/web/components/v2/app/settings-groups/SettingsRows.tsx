import { ChevronRight } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import { makeT, type Words } from "../words";

/** One row of a settings group: what it is, one plain sentence, and where it opens. A row never holds a control of its own here: it is the way in. */
export type SettingsRow = { id: string; title: string; line: string; href: string };

const row = "flex min-h-14 items-center gap-3 border-t border-line px-4 py-3 no-underline first:border-t-0 hover:bg-surface-2";

/**
 * The plain rows of Settings (owner, 2 Dec 2026: "very simple"): the five groups on the first page, and inside a group at most four rows with the rest behind ONE "More" (a plain disclosure: no script). Pure markup, no client code,
 * so a page made of these costs almost nothing in route size. Each row is a link with a title, one plain sentence and a chevron.
 */
export function SettingsRows({ rows, label, bare = false }: { rows: readonly SettingsRow[]; label: string; /** no box of its own (it sits inside one) */ bare?: boolean }) {
  return (
    <ul aria-label={label} data-part="settings-rows" className={`m-0 flex list-none flex-col overflow-hidden p-0 ${bare ? "" : "rounded-xl border border-line bg-surface shadow-[var(--v2-shadow)]"}`}>
      {rows.map((r) => (
        <li key={r.id}>
          <Link href={r.href} data-row={r.id} className={row}>
            <span className="min-w-0 flex-1">
              <span className="block text-[16px] font-semibold text-ink">{r.title}</span>
              <span className="block text-sm text-muted">{r.line}</span>
            </span>
            <ChevronRight aria-hidden="true" className="size-5 shrink-0 text-muted" />
          </Link>
        </li>
      ))}
    </ul>
  );
}

/** A group page: a promise line, up to four rows, then ONE More (collapsed) with the rest, and a way back. */
export function GroupPage({ words, promise, rows, more, back = null, lead = null }: { words: Words; promise: string; rows: readonly SettingsRow[]; more: readonly SettingsRow[]; /** the way back is drawn at the top of the page by the workspace layout (components/v2/app/back/BackTop.tsx); only a page that needs its own passes it */ back?: ReactNode; /** the group's own rows with a value or a control in them (ValueRows, a name field), drawn before the plain rows */ lead?: ReactNode }) {
  const t = makeT(words);
  return (
    <div className="mt-4 flex max-w-3xl flex-col gap-4" data-part="settings-group">
      <p className="m-0 text-[15px] text-muted">{promise}</p>
      {lead}
      {rows.length > 0 ? <SettingsRows rows={rows} label={t("sg.rows")} /> : null}
      {more.length > 0 ? (
        <details data-part="settings-more" className="rounded-xl border border-line bg-surface">
          <summary className="flex min-h-12 cursor-pointer list-none items-center px-4 text-[16px] font-semibold text-ink">{t("sg.more", { n: String(more.length) })}</summary>
          <div className="border-t border-line">
            <SettingsRows rows={more} label={t("sg.more.rows")} bare />
          </div>
        </details>
      ) : null}
      {back ? <p className="m-0">{back}</p> : null}
    </div>
  );
}

/** A row that SAYS where things stand ("Voice: Ramya, a woman's voice") and has one button to change it. `value` null = could not be read: the row says so and still has its button. Pure markup. */
export type ValueRow = { id: string; label: string; /** the words for where it stands; null = could not be read (the row says so); undefined = nothing to say (the row is just the way in) */ value?: string | null; /** the way in; absent = none (e.g. no Add credits for a free shop) */ action?: { label: string; href: string }; /** a small mark: "Recommended" (the value is the safe default) or "Changed from the usual" */ mark?: { kind: "recommended" | "changed" | "low"; text: string } | null };
export function ValueRows({ rows, label, unread }: { rows: readonly ValueRow[]; label: string; /** said when a value could not be read */ unread: string }) {
  return (
    <ul aria-label={label} data-part="value-rows" className="m-0 flex list-none flex-col overflow-hidden rounded-xl border border-line bg-surface p-0 shadow-[var(--v2-shadow)]">
      {rows.map((r) => (
        <li key={r.id} data-row={r.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-line px-4 py-3 first:border-t-0">
          <span className="min-w-0 flex-1">
            <span className="block text-sm font-semibold text-muted">{r.label}</span>
            <span className="block text-[16px] text-ink [overflow-wrap:anywhere]">
              {r.value === undefined ? null : (r.value ?? unread)}
              {r.mark ? <b data-part={r.mark.kind} className="ml-2 text-sm font-semibold text-brand-text">{r.mark.text}</b> : null}
            </span>
          </span>
          {r.action ? (
            <Link href={r.action.href} className="inline-flex min-h-11 items-center px-1 text-sm font-semibold text-brand-text underline underline-offset-4">
              {r.action.label}
            </Link>
          ) : null}
        </li>
      ))}
    </ul>
  );
}
