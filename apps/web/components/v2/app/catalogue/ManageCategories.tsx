"use client";

import { useRouter } from "next/navigation";
import * as React from "react";

import { MAX_CATEGORY_NAME, type Categories, type Category, type CategoryRefusal } from "@/lib/api/categories";

import { quietButton } from "@/components/v2/quiet-button";
import { say, type TodayWords } from "../today/today-words";
import { field, primary, secondary } from "../visits/styles";

export type Out<T> = { ok: true; data: T } | { ok: false; error: CategoryRefusal };
export type CategoryActions = {
  add: (id: string, name: string) => Promise<Out<Category>>;
  rename: (id: string, name: string) => Promise<Out<Category>>;
  order: (ids: string[]) => Promise<Out<Categories>>;
  remove: (id: string) => Promise<Out<{ products: number; entries: number }>>;
};

/** "Edit categories": rename, order, delete in one small window (Owner and Admin). Loaded on the first press of its button, never with the page. */
export function ManageCategories({ words, initial, actions, onClose }: { words: TodayWords; initial: Categories; actions: CategoryActions; onClose: () => void }) {
  const router = useRouter();
  const [items, setItems] = React.useState<Category[]>(initial.items);
  const [busy, setBusy] = React.useState(false);
  const [problem, setProblem] = React.useState<string | null>(null);
  const [editing, setEditing] = React.useState<{ id: string; name: string } | null>(null);
  const [adding, setAdding] = React.useState("");
  const [asking, setAsking] = React.useState<string | null>(null);
  const newId = React.useRef<string | null>(null); // the id of the category being added: kept until it worked, so a second press is a retry
  const err = (e: CategoryRefusal) => say(words, `catalogue.cat.err.${e === "items_not_set" ? "items_not_set" : e}`, { n: initial.limit });
  const done = () => router.refresh();
  React.useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  const run = async <T,>(work: () => Promise<Out<T>>, then: (d: T) => void) => {
    setBusy(true);
    setProblem(null);
    const r = await work().catch((): Out<T> => ({ ok: false, error: "down" }));
    setBusy(false);
    if (r.ok) then(r.data);
    else setProblem(err(r.error));
  };
  const move = (i: number, by: -1 | 1) => {
    const next = [...items];
    const j = i + by;
    if (j < 0 || j >= next.length) return;
    [next[i], next[j]] = [next[j], next[i]];
    void run(() => actions.order(next.map((c) => c.id)), (d) => (setItems(d.items), done()));
  };
  return (
    <div role="dialog" aria-modal="true" aria-labelledby="cat-h" data-part="category-window" className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-0 md:items-center md:p-6">
      <div className="flex max-h-dvh w-full max-w-lg flex-col rounded-t-xl bg-surface md:max-h-[85dvh] md:rounded-xl">
       <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto p-4 md:p-6">
        <div>
          <h2 id="cat-h" className="m-0 font-display text-2xl font-bold text-ink">{say(words, "catalogue.cat.window")}</h2>
          <p className="mt-1 text-sm text-muted">{say(words, "catalogue.cat.window.help")}</p>
        </div>
        <ul className="m-0 flex list-none flex-col gap-1.5 p-0">
          {items.map((c, i) => (
            <li key={c.id} data-category={c.id} className="flex flex-col gap-2 rounded-xl border border-line p-2">
              {editing?.id === c.id ? (
                <>
                  <input aria-label={say(words, "catalogue.cat.name")} value={editing.name} maxLength={MAX_CATEGORY_NAME} onChange={(e) => setEditing({ id: c.id, name: e.target.value })} className={`${field} min-w-0 flex-1`} />
                  <button type="button" disabled={busy || editing.name.trim() === ""} className={primary} onClick={() => void run(() => actions.rename(c.id, editing.name), (d) => (setItems((l) => l.map((x) => (x.id === d.id ? { ...x, name: d.name } : x))), setEditing(null), done()))}>
                    {say(words, "catalogue.cat.save")}
                  </button>
                </>
              ) : (
                <>
                  <span data-part="category-name" className="block w-full min-w-0 break-words text-base font-semibold text-ink">{c.name}<span className="ml-2 text-sm font-normal text-muted">{c.products + c.entries}</span></span>
                  <div className="flex flex-wrap items-center gap-2">
                  <button type="button" aria-label={say(words, "catalogue.cat.up", { name: c.name })} disabled={busy || i === 0} onClick={() => move(i, -1)} className={`${secondary} size-11 p-0`}>↑</button>
                  <button type="button" aria-label={say(words, "catalogue.cat.down", { name: c.name })} disabled={busy || i === items.length - 1} onClick={() => move(i, 1)} className={`${secondary} size-11 p-0`}>↓</button>
                  <button type="button" disabled={busy} onClick={() => setEditing({ id: c.id, name: c.name })} className={quietButton} aria-label={say(words, "catalogue.cat.rename", { name: c.name })}>{say(words, "catalogue.cat.rename.btn")}</button>
                  <button type="button" disabled={busy} onClick={() => setAsking(c.id)} className={quietButton} aria-label={say(words, "catalogue.cat.delete", { name: c.name })}>{say(words, "catalogue.cat.delete.btn")}</button>
                  </div>
                </>
              )}
              {asking === c.id ? (
                <div role="alert" className="flex w-full flex-wrap items-center gap-2 text-sm">
                  <span className="flex-1">{say(words, c.products + c.entries === 1 ? "catalogue.cat.delete.ask.one" : "catalogue.cat.delete.ask", { name: c.name, n: c.products + c.entries })}</span>
                  <button type="button" disabled={busy} className={primary} onClick={() => void run(() => actions.remove(c.id), () => (setItems((l) => l.filter((x) => x.id !== c.id)), setAsking(null), done()))}>{say(words, "catalogue.cat.delete.yes")}</button>
                  <button type="button" className={secondary} onClick={() => setAsking(null)}>{say(words, "catalogue.sel.cancel")}</button>
                </div>
              ) : null}
            </li>
          ))}
        </ul>
        <form
          className="flex flex-wrap items-end gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            const name = adding.trim();
            if (!name || busy) return;
            newId.current ??= crypto.randomUUID();
            const id = newId.current;
            void run(() => actions.add(id, name), (d) => (setItems((l) => [...l, d]), setAdding(""), (newId.current = null), done()));
          }}
        >
          <label className="min-w-0 flex-1 basis-48">
            <span className="mb-1 block text-sm font-semibold">{say(words, "catalogue.cat.new")}</span>
            <input value={adding} maxLength={MAX_CATEGORY_NAME} onChange={(e) => (setAdding(e.target.value), (newId.current = null))} className={field} />
          </label>
          <button type="submit" disabled={busy || adding.trim() === ""} className={primary}>{say(words, "catalogue.cat.add")}</button>
        </form>
        {problem ? <p role="alert" className="m-0 text-sm font-medium text-red-text" data-part="cat-problem">{problem}</p> : null}
       </div>
       <div className="flex shrink-0 justify-end border-t border-line p-3">
        <button type="button" onClick={onClose} className={primary} data-part="category-close">{say(words, "catalogue.cat.close")}</button>
       </div>
      </div>
    </div>
  );
}
