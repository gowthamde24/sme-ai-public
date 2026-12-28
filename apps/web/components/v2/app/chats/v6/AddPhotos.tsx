"use client";

import { ImagePlus, X } from "lucide-react";
import * as React from "react";

import { MAX_CHAT_PHOTOS, type PhotoItem } from "@/lib/chats/photos";

import { makeT, type Words } from "../../words";

type Load = () => Promise<{ ok: true; data: PhotoItem[] } | { ok: false; error?: string }>;

/**
 * "Add photos" beside the reply box (planner, 28 Dec 2026): a button that opens two choices. "From what you sell": pick up to four items of the business (any kind: products, services, rooms, courses); one photo of each goes with its name,
 * and the price only when the person ticks it. "From this device" is drawn only when the API can take such a photo (`device`, C1 has not built it yet). Only offered inside WhatsApp's 24 hours (the composer is not drawn outside them).
 * The chosen items stay above the box until the message goes.
 */
export function AddPhotos({ words, load, picked, onPick, withPrice, onWithPrice, disabled = false, device = null }: { words: Words; load: Load; picked: readonly PhotoItem[]; onPick: (items: PhotoItem[]) => void; withPrice: boolean; onWithPrice: (on: boolean) => void; disabled?: boolean; device?: (() => void) | null }) {
  const t = makeT(words);
  const [open, setOpen] = React.useState(false);
  const [choice, setChoice] = React.useState<"items" | null>(null);
  const [items, setItems] = React.useState<PhotoItem[] | null>(null);
  const [failed, setFailed] = React.useState<string | null>(null);
  const showItems = () => {
    setChoice("items");
    if (items !== null) return;
    setFailed(null);
    void load()
      .then((r) => (r.ok ? setItems(r.data) : setFailed(r.error ?? t("today.err.generic"))))
      .catch(() => setFailed(t("today.err.generic")));
  };
  const toggle = (it: PhotoItem) => {
    const has = picked.some((p) => p.id === it.id);
    if (has) onPick(picked.filter((p) => p.id !== it.id));
    else if (picked.length < MAX_CHAT_PHOTOS) onPick([...picked, it]);
  };
  const full = picked.length >= MAX_CHAT_PHOTOS;
  const anyPrice = picked.some((p) => p.price);
  return (
    <div className="flex flex-col gap-1.5" data-part="add-photos">
      {picked.length > 0 ? (
        <ul className="m-0 flex list-none flex-wrap gap-1.5 p-0" data-part="photos-picked">
          {picked.map((it) => (
            <li key={it.id} className="flex items-center gap-1.5 rounded-xl border border-line bg-surface py-1 pl-1 pr-1 text-[13px] text-ink">
              {it.thumb ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={it.thumb} alt="" className="size-9 shrink-0 rounded-lg object-cover" />
              ) : null}
              <span className="max-w-[10rem] truncate">{it.name}</span>
              <button type="button" onClick={() => toggle(it)} disabled={disabled} aria-label={t("chats6.photos.remove", { name: it.name })} className="inline-flex size-8 items-center justify-center rounded-lg text-muted hover:bg-surface-2 hover:text-ink">
                <X aria-hidden="true" className="size-4" />
              </button>
            </li>
          ))}
        </ul>
      ) : null}
      <div>
        <button type="button" onClick={() => setOpen((v) => !v)} aria-expanded={open} disabled={disabled} data-part="add-photos-open" className="inline-flex min-h-11 items-center gap-1.5 rounded-xl border border-edge bg-surface px-3 text-[13px] font-semibold text-ink hover:bg-surface-2 disabled:opacity-60">
          <ImagePlus aria-hidden="true" className="size-4 shrink-0" />
          {t("chats6.photos.add")}
        </button>
      </div>
      {open ? (
        <div className="flex flex-col gap-2 rounded-xl border border-line bg-surface-2 p-3" data-part="add-photos-panel">
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={showItems} aria-pressed={choice === "items"} data-part="photos-from-items" className={`inline-flex min-h-11 items-center rounded-xl border px-3 text-[13px] font-semibold ${choice === "items" ? "border-ink bg-surface text-ink" : "border-line bg-surface text-ink hover:bg-surface-2"}`}>
              {t("chats6.photos.items")}
            </button>
            {device ? (
              <button type="button" onClick={device} data-part="photos-from-device" className="inline-flex min-h-11 items-center rounded-xl border border-line bg-surface px-3 text-[13px] font-semibold text-ink hover:bg-surface-2">
                {t("chats6.photos.device")}
              </button>
            ) : null}
          </div>
          {choice === "items" ? (
            <>
              <p className="m-0 text-sm text-muted">{t("chats6.photos.pick", { n: MAX_CHAT_PHOTOS })}</p>
              {failed ? (
                <p role="alert" className="m-0 text-sm text-red-text">{failed}</p>
              ) : items === null ? (
                <p role="status" className="m-0 text-sm text-muted">{t("chats6.photos.loading")}</p>
              ) : items.length === 0 ? (
                <p className="m-0 text-sm text-muted" data-part="photos-none">{t("chats6.photos.none")}</p>
              ) : (
                <ul className="m-0 grid max-h-64 list-none grid-cols-1 gap-1.5 overflow-y-auto p-0 sm:grid-cols-2" data-part="photos-items">
                  {items.map((it) => {
                    const on = picked.some((p) => p.id === it.id);
                    return (
                      <li key={it.id}>
                        <label className={`flex min-h-11 cursor-pointer items-center gap-2 rounded-xl border bg-surface p-1.5 text-[13px] text-ink ${on ? "border-ink" : "border-line"} ${!on && full ? "opacity-60" : ""}`}>
                          <input type="checkbox" checked={on} disabled={!on && full} onChange={() => toggle(it)} className="size-4 shrink-0" />
                          {it.thumb ? (
                            // eslint-disable-next-line @next/next/no-img-element
                            <img src={it.thumb} alt="" className="size-10 shrink-0 rounded-lg object-cover" />
                          ) : null}
                          <span className="min-w-0 flex-1 truncate">{it.name}</span>
                          {it.price ? <span className="shrink-0 text-muted">{it.price}</span> : null}
                        </label>
                      </li>
                    );
                  })}
                </ul>
              )}
              {full ? <p className="m-0 text-sm text-muted" data-part="photos-max">{t("chats6.photos.max", { n: MAX_CHAT_PHOTOS })}</p> : null}
              {anyPrice ? (
                <label className="flex min-h-11 items-center gap-2 text-sm text-ink">
                  <input type="checkbox" checked={withPrice} onChange={(e) => onWithPrice(e.target.checked)} className="size-4" />
                  {t("chats6.photos.price")}
                </label>
              ) : null}
            </>
          ) : null}
          <div>
            <button type="button" onClick={() => setOpen(false)} className="inline-flex min-h-11 items-center rounded-xl border border-line bg-surface px-3 text-[13px] font-semibold text-ink hover:bg-surface-2">
              {t("chats6.photos.done")}
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
