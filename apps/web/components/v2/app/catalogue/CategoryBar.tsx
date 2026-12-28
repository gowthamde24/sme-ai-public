import type { Categories } from "@/lib/api/categories";

import { say, type TodayWords } from "../today/today-words";
import { quietButton } from "@/components/v2/quiet-button";
import { ManageButton } from "./ManageButton";
import type { CategoryActions } from "./ManageCategories";

export type Chip = { key: string; label: string; n: number; href: string; on: boolean };
const MAX_SHOWN = 8; // on a computer; the rest are under "More". A phone scrolls one row.

/**
 * The shop's categories as a VIEW of the page (planner, 28 Dec 2026, point 11; the owner: "it would be good if we can view a specific category"): "All 23 · Kanchipuram pattu 8 · … · Without a category 5", each a plain link that keeps the search and the filters and
 * the address (`?category=`), so it survives going into an item and back and a link can be opened again. Drawn on the server: no JavaScript for the chips, none for "More" (a `details`). Many categories: one scrolling row on a phone, "More" on a computer.
 * Owner and Admin also get "Edit categories", whose window is loaded on its first press.
 */
export function CategoryBar({ words, chips, categories, actions }: { words: TodayWords; chips: readonly Chip[]; categories: Categories; actions: CategoryActions | null }) {
  const shown = chips.slice(0, MAX_SHOWN + 1); // "All" and the first eight
  const rest = chips.slice(MAX_SHOWN + 1);
  const chip = (c: Chip) => (
    <a key={c.key} href={c.href} aria-current={c.on ? "true" : undefined} data-cat={c.key} title={c.label} className={`inline-flex min-h-11 max-w-[20rem] shrink-0 items-center gap-1 whitespace-nowrap rounded-md border px-3 text-sm ${c.on ? "border-ink font-semibold text-ink shadow-[0_0_0_1px_var(--v2-ink)]" : "border-line bg-surface text-ink hover:bg-surface-2"}`}>
      <span className="min-w-0 truncate">{c.label}</span>
      <span className="tabular-nums text-muted">{c.n.toLocaleString("en-IN")}</span>
    </a>
  );
  return (
    <nav aria-label={say(words, "catalogue.cat.label")} data-part="category-bar" className="flex items-center gap-1.5 overflow-x-auto [scrollbar-width:none] md:flex-wrap md:overflow-visible">
      {shown.map(chip)}
      {rest.length > 0 ? (
        <details className="relative max-md:hidden">
          <summary className="inline-flex min-h-11 cursor-pointer list-none items-center rounded-md border border-line bg-surface px-3 text-sm font-semibold">{say(words, "catalogue.cat.more")}</summary>
          <div className="absolute left-0 top-full z-20 mt-1 flex w-64 flex-col gap-1 rounded-xl border border-line bg-surface p-2 shadow-[var(--v2-shadow)]">{rest.map(chip)}</div>
        </details>
      ) : null}
      {rest.map((c) => (
        <span key={`p-${c.key}`} className="md:hidden">
          {chip(c)}
        </span>
      ))}
      {actions ? <ManageButton buttonClass={quietButton} label={say(words, categories.items.length === 0 ? "catalogue.cat.add" : "catalogue.cat.manage")} loading={say(words, "catalogue.sel.loading")} failed={say(words, "catalogue.sel.loaderr")} words={words} categories={categories} actions={actions} /> : null}
    </nav>
  );
}
