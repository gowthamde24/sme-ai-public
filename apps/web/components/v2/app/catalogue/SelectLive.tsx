"use client";

import { X } from "lucide-react";
import * as React from "react";
import { useRouter } from "next/navigation";
import { createPortal } from "react-dom";

import { MAX_SELECTED, type Picked } from "@/lib/catalogue/select-send";

import { say, type TodayWords } from "../today/today-words";
import { primary, secondary } from "../visits/styles";
import type { ManyActions } from "./catalogue-types";
import { SendMany } from "./SendMany";

/** An item of the page as the Select part needs it: what it is, and its cover (null = no photo, nothing to send). */
export type Pickable = { id: string; name: string; coverId: string | null; thumb: string | null; price: string | null };

/** The card or the row of an item, found by the marks the page already puts on them (`data-item` on a card's link, `data-item-row` on a row). */
const holderOf = (id: string): HTMLElement | null => {
  // the card or row in the list: the "Running low" card above it marks its rows with data-item too, and a tick frame must never land there
  for (const el of document.querySelectorAll(`[data-item="${id}"]`)) {
    const li = el.closest("li");
    if (li && !li.closest('[data-part="low-stock"]')) return li as HTMLElement;
  }
  return document.querySelector(`[data-item-row="${id}"]`) as HTMLElement | null;
};

/**
 * Everything of "Select" except its button (planner, 28 Dec 2026, point 9): the ticks, drawn into the cards and rows of the page, the bar ("3 selected · Send to a customer · Cancel") and the send window. It is loaded on the first press of
 * "Select", not with the page: the catalogue route's first-visit JavaScript has a budget. An item without a photo cannot be ticked (there is nothing to send). At most 12.
 */
/** "Put in a category" for the ticked items: an existing category (id), a typed name (made when new) or none (null); the answer is one sentence on a refusal. */
export type PutActions = {
  categories: readonly { id: string; name: string }[];
  assign: (to: { id: string } | { name: string } | null, ids: string[]) => Promise<{ ok: true; data: { category: { id: string; name: string } | null; changed: number } } | { ok: false; error: string }>;
};
export type SelectLiveProps = { words: TodayWords; actions: ManyActions; items: readonly Pickable[]; sendNow?: boolean; outboxHref: string; put?: PutActions | null };

export function SelectLive({ words, actions, items, sendNow = false, outboxHref, put = null }: SelectLiveProps) {
  // it is loaded because "Select" was pressed: it opens ticking; Cancel (or a finished send) goes back to the plain "Select" button, and this part stays loaded for the next time
  const [selecting, setSelecting] = React.useState(true);
  const [picked, setPicked] = React.useState<Picked[]>([]);
  const [sending, setSending] = React.useState(false);
  const [note, setNote] = React.useState<string | null>(null);
  const router = useRouter();
  const [putting, setPutting] = React.useState(false);
  const [typed, setTyped] = React.useState("");
  const [putBusy, setPutBusy] = React.useState(false);
  const [putMsg, setPutMsg] = React.useState<{ ok: boolean; text: string } | null>(null);
  const [, bump] = React.useReducer((n: number) => n + 1, 0);
  // the page can be drawn anew under us (a refresh): find the cards again
  React.useEffect(() => {
    queueMicrotask(bump);
  }, [items]);
  const toggle = (it: Pickable) => {
    if (!it.coverId) return;
    const one: Picked = { id: it.id, name: it.name, coverId: it.coverId, thumb: it.thumb, price: it.price };
    setNote(null);
    setPicked((cur) => {
      if (cur.some((p) => p.id === it.id)) return cur.filter((p) => p.id !== it.id);
      if (cur.length >= MAX_SELECTED) {
        setNote(say(words, "catalogue.sel.max", { n: MAX_SELECTED }));
        return cur;
      }
      return [...cur, one];
    });
  };
  const onStop = () => {
    setSelecting(false);
    setPicked([]);
    setSending(false);
    setNote(null);
  };
  if (!selecting)
    return (
      <div className="flex flex-wrap items-center gap-2" data-part="select-start">
        <button type="button" onClick={() => setSelecting(true)} className={secondary}>
          {say(words, "catalogue.sel.start")}
        </button>
      </div>
    );
  const putIn = async (to: { id: string } | { name: string } | null) => {
    if (!put || putBusy || picked.length === 0) return;
    setPutBusy(true);
    setPutMsg(null);
    const r = await put.assign(to, picked.map((p) => p.id)).catch(() => ({ ok: false as const, error: say(words, "catalogue.cat.err.down") }));
    setPutBusy(false);
    if (!r.ok) return setPutMsg({ ok: false, text: r.error });
    setPutMsg({ ok: true, text: r.data.category ? say(words, "catalogue.cat.put.done", { n: picked.length, name: r.data.category.name }) : say(words, "catalogue.cat.put.done.none", { n: picked.length }) });
    setPutting(false);
    setTyped("");
    setPicked([]);
    router.refresh();
  };
  const barShown = picked.length > 0 && !sending;
  return (
    <>
      <div className="flex flex-wrap items-center gap-2" data-part="select-start">
        {/* with something ticked the bar carries Cancel: never two of them at once */}
        {barShown ? null : (
          <button type="button" onClick={onStop} aria-pressed="true" className={secondary}>
            {say(words, "catalogue.sel.cancel")}
          </button>
        )}
        <p className="m-0 text-sm text-muted">{say(words, "catalogue.sel.help", { n: MAX_SELECTED })}</p>
      </div>
      {items.map((it) => {
        const host = holderOf(it.id);
        if (!host) return null;
        const on = picked.some((p) => p.id === it.id);
        const none = it.coverId === null;
        return createPortal(
          <label data-part="pick" data-picked={on ? "yes" : undefined} title={none ? say(words, "catalogue.sel.nophoto") : undefined} className={`absolute inset-0 z-10 flex min-h-11 cursor-pointer items-start justify-start rounded-xl border-2 p-2 ${on ? "border-brand-edge bg-brand-bg/20" : "border-transparent"} ${none ? "cursor-not-allowed bg-surface/60" : ""}`}>
            <input type="checkbox" checked={on} disabled={none} onChange={() => toggle(it)} aria-label={say(words, "catalogue.sel.pick", { name: it.name })} className="size-6 accent-brand-text" />
            {none ? <span className="ml-2 rounded bg-surface px-1.5 text-xs text-muted">{say(words, "catalogue.sel.nophoto")}</span> : null}
          </label>,
          host,
          it.id,
        );
      })}
      {barShown ? (
        <div role="region" aria-label={say(words, "catalogue.sel.start")} data-part="select-bar" className="fixed inset-x-0 bottom-0 z-40 flex flex-wrap items-center gap-2 border-t border-line bg-surface px-4 py-3 shadow-[var(--v2-shadow)] max-md:bottom-[calc(env(safe-area-inset-bottom)+4.5rem)]">
          {putting && put ? (
          <div role="dialog" aria-label={say(words, "catalogue.cat.put")} data-part="put-panel" className="order-first flex w-full flex-col gap-2 border-b border-line pb-3">
            <p className="m-0 text-sm font-semibold">{say(words, "catalogue.cat.put.pick")}</p>
            <div className="flex max-h-[26dvh] flex-wrap gap-1.5 overflow-y-auto" data-part="put-choices">
              {put.categories.map((c) => (
                <button key={c.id} type="button" disabled={putBusy} onClick={() => void putIn({ id: c.id })} className={`${secondary} h-auto max-w-full whitespace-normal break-words py-2 text-left`} data-cat-pick={c.id}>
                  {c.name}
                </button>
              ))}
            </div>
            <form className="flex flex-wrap items-center gap-2" onSubmit={(e) => (e.preventDefault(), typed.trim() && void putIn({ name: typed.trim() }))}>
              <input value={typed} maxLength={60} aria-label={say(words, "catalogue.cat.new")} placeholder={say(words, "catalogue.cat.new")} onChange={(e) => setTyped(e.target.value)} className="min-h-11 min-w-0 flex-1 rounded-xl border border-line bg-surface px-3 text-base" />
              <button type="submit" disabled={putBusy || typed.trim() === ""} className={primary}>
                {say(words, "catalogue.cat.save")}
              </button>
            </form>
            <button type="button" disabled={putBusy} onClick={() => void putIn(null)} className={`${secondary} self-start`}>
              {say(words, "catalogue.cat.put.remove")}
            </button>
          </div>
        ) : null}
          <p className="m-0 mr-auto min-w-0 text-base font-semibold" aria-live="polite">
            {say(words, "catalogue.sel.count", { n: picked.length })}
            {note ? <span className="ml-2 text-sm font-normal text-muted">{note}</span> : null}
          </p>
          {put ? (
            <button type="button" onClick={() => setPutting((v) => !v)} aria-expanded={putting} className={secondary} data-part="select-put">
              {say(words, "catalogue.cat.put")}
            </button>
          ) : null}
          <button type="button" onClick={() => setSending(true)} className={primary} data-part="select-send">
            {say(words, "catalogue.sel.send")}
          </button>
          <button type="button" onClick={onStop} aria-label={say(words, "catalogue.sel.cancel")} className={`${secondary} max-md:size-11 max-md:px-0`} data-part="select-cancel">
            <X aria-hidden="true" className="hidden size-4 max-md:block" />
            <span className="max-md:sr-only">{say(words, "catalogue.sel.cancel")}</span>
          </button>
        </div>
      ) : null}
      {putMsg ? (
        <p role={putMsg.ok ? "status" : "alert"} data-part="put-msg" className={`fixed inset-x-4 bottom-[calc(env(safe-area-inset-bottom)+5.5rem)] z-40 m-0 mx-auto w-fit max-w-full rounded-xl border border-line bg-surface px-4 py-3 text-sm font-medium shadow-[var(--v2-shadow)] md:bottom-6 ${putMsg.ok ? "text-green-text" : "text-red-text"}`}>
          {putMsg.text}
        </p>
      ) : null}
      {sending ? <SendMany words={words} actions={actions} picked={picked} sendNow={sendNow} outboxHref={outboxHref} onClose={() => setSending(false)} onFinished={onStop} /> : null}
    </>
  );
}
