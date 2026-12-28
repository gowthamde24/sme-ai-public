"use client";

import { X } from "lucide-react";
import * as React from "react";

import type { ItemSummary } from "@/lib/api/catalogue";
import { MAX_SELECTED, type Picked } from "@/lib/catalogue/select-send";
import { formatRupees } from "@/lib/money";

import { say, type TodayWords } from "../today/today-words";
import { primary, secondary } from "../visits/styles";
import type { ManyActions } from "./catalogue-types";
import { SendMany } from "./SendMany";

type Ctx = { selecting: boolean; picked: readonly Picked[]; toggle: (item: ItemSummary) => void; words: TodayWords };
const SelectCtx = React.createContext<Ctx | null>(null);

const pickedOf = (item: ItemSummary): Picked | null => (item.cover ? { id: item.id, name: item.name, coverId: item.cover.id, thumb: item.cover.thumb_url, price: item.price_paise !== null ? formatRupees(item.price_paise) : null } : null);

/**
 * "Select" above the photos and the list (planner, 28 Dec 2026, point 9; the owner: "select multiple products at once and send to customer"): the button turns every card and row into something to tick, and a bar at the bottom says
 * "3 selected · Send to a customer · Cancel". Send opens the customer choice, the preview and the send, ONE person at a time. An item without a photo cannot be ticked (there is nothing to send). Offered to people who may write to customers.
 */
export function SelectShell({ words, actions, sendNow = false, outboxHref, children }: { words: TodayWords; actions: ManyActions | null; sendNow?: boolean; outboxHref: string; children: React.ReactNode }) {
  const [selecting, setSelecting] = React.useState(false);
  const [picked, setPicked] = React.useState<Picked[]>([]);
  const [sending, setSending] = React.useState(false);
  const [note, setNote] = React.useState<string | null>(null);
  const toggle = React.useCallback(
    (item: ItemSummary) => {
      const one = pickedOf(item);
      if (!one) return;
      setNote(null);
      setPicked((cur) => {
        if (cur.some((p) => p.id === item.id)) return cur.filter((p) => p.id !== item.id);
        if (cur.length >= MAX_SELECTED) {
          setNote(say(words, "catalogue.sel.max", { n: MAX_SELECTED }));
          return cur;
        }
        return [...cur, one];
      });
    },
    [words],
  );
  const stop = () => {
    setSelecting(false);
    setPicked([]);
    setSending(false);
    setNote(null);
  };
  const value = React.useMemo(() => ({ selecting, picked, toggle, words }), [selecting, picked, toggle, words]);
  if (!actions) return <>{children}</>;
  return (
    <SelectCtx.Provider value={value}>
      <div className="flex flex-wrap items-center gap-2" data-part="select-start">
        {/* with something ticked the bar below carries Cancel: never two of them at once */}
        {selecting && picked.length > 0 && !sending ? null : (
          <button type="button" onClick={() => (selecting ? stop() : setSelecting(true))} aria-pressed={selecting} className={secondary}>
            {say(words, selecting ? "catalogue.sel.cancel" : "catalogue.sel.start")}
          </button>
        )}
        {selecting ? <p className="m-0 text-sm text-muted">{say(words, "catalogue.sel.help", { n: MAX_SELECTED })}</p> : null}
      </div>
      {children}
      {selecting && picked.length > 0 && !sending ? (
        <div role="region" aria-label={say(words, "catalogue.sel.start")} data-part="select-bar" className="fixed inset-x-0 bottom-0 z-40 flex flex-wrap items-center gap-2 border-t border-line bg-surface px-4 py-3 shadow-[var(--v2-shadow)] max-md:bottom-[calc(env(safe-area-inset-bottom)+4.5rem)]">
          <p className="m-0 mr-auto min-w-0 text-base font-semibold" aria-live="polite">
            {say(words, "catalogue.sel.count", { n: picked.length })}
            {note ? <span className="ml-2 text-sm font-normal text-muted">{note}</span> : null}
          </p>
          <button type="button" onClick={() => setSending(true)} className={primary} data-part="select-send">
            {say(words, "catalogue.sel.send")}
          </button>
          <button type="button" onClick={stop} aria-label={say(words, "catalogue.sel.cancel")} className={`${secondary} max-md:size-11 max-md:px-0`} data-part="select-cancel">
            <X aria-hidden="true" className="hidden size-4 max-md:block" />
            <span className="max-md:sr-only">{say(words, "catalogue.sel.cancel")}</span>
          </button>
        </div>
      ) : null}
      {sending ? <SendMany words={words} actions={actions} picked={picked} sendNow={sendNow} outboxHref={outboxHref} onClose={() => setSending(false)} onFinished={stop} /> : null}
    </SelectCtx.Provider>
  );
}

/** The tick on a card or a row: drawn only while "Select" is on; it covers the card, so a tap ticks instead of opening it. */
export function PickBox({ item }: { item: ItemSummary }) {
  const c = React.useContext(SelectCtx);
  if (!c || !c.selecting) return null;
  const on = c.picked.some((p) => p.id === item.id);
  const none = item.cover === null;
  return (
    <label data-part="pick" data-picked={on ? "yes" : undefined} title={none ? say(c.words, "catalogue.sel.nophoto") : undefined} className={`absolute inset-0 z-10 flex min-h-11 cursor-pointer items-start justify-start rounded-xl border-2 p-2 ${on ? "border-brand-edge bg-brand-bg/20" : "border-transparent"} ${none ? "cursor-not-allowed bg-surface/60" : ""}`}>
      <input type="checkbox" checked={on} disabled={none} onChange={() => c.toggle(item)} aria-label={say(c.words, "catalogue.sel.pick", { name: item.name })} className="size-6 accent-brand-text" />
      {none ? <span className="ml-2 rounded bg-surface px-1.5 text-xs text-muted">{say(c.words, "catalogue.sel.nophoto")}</span> : null}
    </label>
  );
}
