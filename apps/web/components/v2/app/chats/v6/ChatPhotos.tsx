"use client";

import * as React from "react";

import type { ThreadPhoto } from "@/lib/api/whatsapp";

import { Sheet } from "../../sheet/Sheet";
import { makeT, type Words } from "../../words";

const BOX = "relative block aspect-[4/5] w-full overflow-hidden rounded-lg border border-line bg-surface-2";
/** A picture that failed gets one more try, with the next link the page brings. */
const TRIES = 2;

/**
 * One picture on a signed link that runs out in ten minutes. The chat is read again every 20 seconds and each read brings a NEW link: a picture that has loaded keeps the link it has (so it is not downloaded again and does not blink); only one that failed takes the
 * next. The box has its size before the picture arrives, and a picture that cannot be shown says so in the same box.
 */
function Picture({ src, alt, words, fit, onOpen }: { src: string | null; alt: string; words: Words; fit: string; onOpen?: () => void }) {
  const [kept, setKept] = React.useState<string | null>(null);
  const [bad, setBad] = React.useState<readonly string[]>([]);
  const usable = (u: string | null): u is string => u !== null && !bad.includes(u);
  const now = usable(kept) ? kept : usable(src) && bad.length < TRIES ? src : null;
  if (now === null)
    return (
      <span className={BOX} data-part="photo-missing">
        <span className="absolute inset-0 flex items-center justify-center p-1.5 text-center text-xs text-muted">{makeT(words)("catalogue.photo.error")}</span>
      </span>
    );
  const img = (
    // eslint-disable-next-line @next/next/no-img-element -- a signed, short-lived link: the framework's resizer would fetch and cache it by address
    <img src={now} alt={alt} loading="lazy" decoding="async" onLoad={() => setKept(now)} onError={() => setBad((b) => [...b, now])} className={`absolute inset-0 size-full ${fit}`} />
  );
  return onOpen ? (
    <button type="button" aria-haspopup="dialog" onClick={onOpen} className={BOX}>
      {img}
    </button>
  ) : (
    <span className={BOX}>{img}</span>
  );
}

/** The catalogue photos of a message the shop sent, small in the bubble; a tap shows one larger. */
export function ChatPhotos({ media, words, id }: { media: readonly ThreadPhoto[]; words: Words; id: string }) {
  const t = makeT(words);
  const [open, setOpen] = React.useState<{ n: number; src: string | null } | null>(null);
  const alt = (n: number) => t("catalogue.thumb.alt", { n, total: media.length });
  return (
    <>
      <ul className={`m-0 mb-1.5 grid list-none gap-1.5 p-0 ${media.length === 1 ? "w-36 max-w-full" : "w-40 max-w-full grid-cols-2"}`} data-part="chat-photos">
        {media.map((m, i) => (
          <li key={m.position}>
            <Picture src={m.thumb_url} alt={alt(i + 1)} words={words} fit="object-cover" onOpen={() => setOpen({ n: i + 1, src: m.url ?? m.thumb_url })} />
          </li>
        ))}
      </ul>
      <Sheet open={open !== null} onClose={() => setOpen(null)} title={open ? alt(open.n) : ""} closeLabel={t("palette.close")} id={`photo-${id}`}>
        {open ? (
          <div className="mx-auto w-full max-w-[calc(65dvh*0.8)]">
            <Picture src={open.src} alt={alt(open.n)} words={words} fit="object-contain" />
          </div>
        ) : null}
      </Sheet>
    </>
  );
}
