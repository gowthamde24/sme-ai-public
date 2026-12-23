"use client";

import * as React from "react";

import type { PanelOpen, PanelPhotos } from "@/app/app/tenants/[tenantId]/chats/photo-actions";
import type { Photo as PhotoData } from "@/lib/api/catalogue";

import { Photo } from "../../../catalogue/Photo";
import { SendToCustomer } from "../../../catalogue/SendToCustomer";
import type { SendActions } from "../../../catalogue/catalogue-types";
import { say } from "../../../today/today-words";

export type PhotoPanelActions = {
  open: (after: string | null) => Promise<PanelOpen>;
  photos: (itemId: string) => Promise<PanelPhotos>;
  send: SendActions;
};

const b2 = "inline-flex min-h-11 items-center justify-center rounded-xl border border-line bg-surface px-3.5 text-[13px] font-semibold text-ink hover:bg-surface-2 disabled:opacity-60";

/**
 * "Send a photo" inside a chat (planner, 23 Dec 2026). Its own chunk: the Chats route never carries it, and its words and the catalogue are read only when it opens. Pick one of the shop's items that has photos, then the EXISTING
 * "Send to a customer" form (photos, caption, preview) sends them to this chat through the outbox: the shop's rules decide, and the same one-press rule as a typed reply applies (`sendNow` for the Owner and an Admin only).
 */
export function PhotoPanel({ label, closeLabel, backLabel, moreLabel, noneLabel, actions, leadId, name, sendNow, outboxHref, todayHref, onClose }: { label: string; closeLabel: string; backLabel: string; moreLabel: string; noneLabel: string; actions: PhotoPanelActions; leadId: string; name: string; sendNow: boolean; outboxHref: string; todayHref: string; onClose: () => void }) {
  const id = React.useId();
  const [words, setWords] = React.useState<Record<string, string> | null>(null);
  const [items, setItems] = React.useState<Extract<PanelOpen, { ok: true }>["items"]>([]);
  const [next, setNext] = React.useState<string | null>(null);
  const [problem, setProblem] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(true);
  const [picked, setPicked] = React.useState<{ id: string; name: string; photos: PhotoData[] } | null>(null);

  const apply = React.useCallback((r: PanelOpen, after: string | null) => {
    setBusy(false);
    if (!r.ok) return setProblem(r.error || null);
    setWords(r.words);
    setItems((was) => (after ? [...was, ...r.items] : r.items));
    setNext(r.next);
  }, []);
  const read = React.useCallback((after: string | null) => actions.open(after).catch((): PanelOpen => ({ ok: false, error: "" })), [actions]);
  async function more(after: string) {
    setBusy(true);
    setProblem(null);
    apply(await read(after), after);
  }
  // the first page is read once, when the panel opens (busy starts true; state is set only when the answer comes)
  React.useEffect(() => {
    let live = true;
    void read(null).then((r) => {
      if (live) apply(r, null);
    });
    return () => {
      live = false;
    };
  }, [read, apply]);

  async function pick(item: { id: string; name: string }) {
    setBusy(true);
    setProblem(null);
    const r = await actions.photos(item.id).catch((): PanelPhotos => ({ ok: false, error: "" }));
    setBusy(false);
    if (!r.ok || r.photos.length === 0) return setProblem((r.ok ? null : r.error) || (words ? say(words, "catalogue.send.inactive") : null));
    setPicked({ id: item.id, name: item.name, photos: r.photos });
  }

  return (
    <section aria-labelledby={`${id}-h`} data-part="photo-panel" className="flex flex-col gap-3 rounded-xl border border-line bg-surface p-3.5">
      <div className="flex items-center justify-between gap-2">
        <h3 id={`${id}-h`} className="m-0 text-[13px] font-bold text-ink">
          {label}
        </h3>
        <button type="button" onClick={onClose} className={b2} data-part="photo-close">
          {closeLabel}
        </button>
      </div>
      {problem ? (
        <p role="alert" className="m-0 text-sm font-medium text-red-text">
          {problem}
        </p>
      ) : null}
      {picked && words ? (
        <>
          <button type="button" onClick={() => setPicked(null)} className={`${b2} self-start`} data-part="photo-back">
            {backLabel}
          </button>
          <SendToCustomer key={picked.id} itemId={picked.id} name={picked.name} photos={picked.photos} words={words} actions={actions.send} lead={{ leadId, label: name }} outboxHref={outboxHref} todayHref={todayHref} sendNow={sendNow} />
        </>
      ) : words ? (
        items.length === 0 && !busy ? (
          <p className="m-0 text-sm text-muted" data-part="photo-none">
            {noneLabel}
          </p>
        ) : (
          <>
            <ul className="m-0 grid list-none grid-cols-3 gap-2 p-0 sm:grid-cols-4" data-part="photo-items">
              {items.map((i) => (
                <li key={i.id}>
                  <button type="button" disabled={busy} onClick={() => void pick(i)} className="flex w-full flex-col gap-1 rounded-lg border border-line bg-surface p-1 text-left hover:bg-surface-2 disabled:opacity-60">
                    <Photo src={i.cover?.thumb_url ?? null} width={i.cover?.width ?? 4} height={i.cover?.height ?? 5} alt="" words={words} shape="square" />
                    <span className="line-clamp-2 text-xs font-semibold text-ink">{i.name}</span>
                  </button>
                </li>
              ))}
            </ul>
            {next ? (
              <button type="button" disabled={busy} onClick={() => void more(next)} className={`${b2} self-start`} data-part="photo-more">
                {moreLabel}
              </button>
            ) : null}
          </>
        )
      ) : null}
      {busy ? <p role="status" className="m-0 text-sm text-muted">…</p> : null}
    </section>
  );
}
