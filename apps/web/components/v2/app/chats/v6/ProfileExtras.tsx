"use client";

import { ChevronLeft, ChevronRight, X } from "lucide-react";
import { useRouter } from "next/navigation";
import * as React from "react";

import { quietButton } from "@/components/v2/quiet-button";

export type ProfilePhoto = { id: string; thumb: string | null; large: string | null; at: string; from: "in" | "out" };
export type PhotoWords = { open: string; of: string; prev: string; next: string; close: string; empty: string };

/**
 * "Photos and files" of the profile (owner, 27 Dec 2026): every picture of this chat that was read, as a grid of small pictures; a tap opens it large with Previous and Next (the arrow keys too) and Close (Esc). The
 * links are signed and short-lived (the chat page reads them again every 20 seconds), so a picture that cannot be shown says so in its own box instead of a broken image.
 */
export function ProfilePhotos({ photos, words }: { photos: readonly ProfilePhoto[]; words: PhotoWords }) {
  const [at, setAt] = React.useState<number | null>(null);
  const closeRef = React.useRef<HTMLButtonElement>(null);
  const last = React.useRef<HTMLElement | null>(null);
  const shut = React.useCallback(() => {
    setAt(null);
    last.current?.focus();
  }, []);
  React.useEffect(() => {
    if (at === null) return;
    closeRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") (e.stopPropagation(), shut());
      else if (e.key === "ArrowRight") setAt((i) => (i === null ? i : Math.min(photos.length - 1, i + 1)));
      else if (e.key === "ArrowLeft") setAt((i) => (i === null ? i : Math.max(0, i - 1)));
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [at, photos.length, shut]);
  if (photos.length === 0) return <p className="m-0 text-sm text-muted">{words.empty}</p>;
  const cur = at === null ? null : photos[at];
  return (
    <>
      <ul className="m-0 grid list-none grid-cols-3 gap-1.5 p-0" data-part="profile-photos">
        {photos.map((p, i) => (
          <li key={p.id}>
            <button
              type="button"
              aria-haspopup="dialog"
              aria-label={words.of.replace("{n}", String(i + 1)).replace("{total}", String(photos.length))}
              onClick={(e) => ((last.current = e.currentTarget), setAt(i))}
              className="relative block aspect-square w-full overflow-hidden rounded-lg border border-line bg-surface-2"
            >
              {p.thumb ? (
                // eslint-disable-next-line @next/next/no-img-element -- a signed, short-lived link
                <img src={p.thumb} alt="" loading="lazy" decoding="async" className="absolute inset-0 size-full object-cover" />
              ) : null}
            </button>
          </li>
        ))}
      </ul>
      {cur ? (
        <div role="dialog" aria-modal="true" aria-label={words.open} className="fixed inset-0 z-50 flex flex-col items-center justify-center gap-3 bg-black/80 p-4" data-part="photo-viewer">
          <button ref={closeRef} type="button" onClick={shut} className={`${quietButton} absolute right-3 top-3`}>
            <X aria-hidden="true" className="size-4" />
            {words.close}
          </button>
          {cur.large || cur.thumb ? (
            // eslint-disable-next-line @next/next/no-img-element -- a signed, short-lived link
            <img src={(cur.large ?? cur.thumb) as string} alt="" className="max-h-[78vh] max-w-full rounded-lg object-contain" />
          ) : null}
          <div className="flex items-center gap-3">
            <button type="button" disabled={at === 0} onClick={() => setAt((i) => Math.max(0, (i ?? 0) - 1))} className={quietButton}>
              <ChevronLeft aria-hidden="true" className="size-4" />
              {words.prev}
            </button>
            <span className="text-sm text-white" aria-live="polite">
              {words.of.replace("{n}", String((at ?? 0) + 1)).replace("{total}", String(photos.length))}
            </span>
            <button type="button" disabled={at === photos.length - 1} onClick={() => setAt((i) => Math.min(photos.length - 1, (i ?? 0) + 1))} className={quietButton}>
              {words.next}
              <ChevronRight aria-hidden="true" className="size-4" />
            </button>
          </div>
        </div>
      ) : null}
    </>
  );
}

/** "This could not be loaded" with a Try again that reads the page again (never "none": a part that failed is not an empty one). */
export function LoadFailed({ text, retry }: { text: string; retry: string }) {
  const router = useRouter();
  return (
    <div className="flex flex-col items-start gap-2" data-part="load-failed" role="status">
      <p className="m-0 text-sm text-muted">{text}</p>
      <button type="button" onClick={() => router.refresh()} className={quietButton}>
        {retry}
      </button>
    </div>
  );
}
