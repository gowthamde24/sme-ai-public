"use client";

import dynamic from "next/dynamic";
import { useState } from "react";

import type { GalleryWords } from "./gallery";

/** One button. The gallery itself (its code, its list, its player) is fetched only when it is first pressed. */
const Gallery = dynamic(() => import("./gallery").then((m) => m.Gallery), { ssr: false });

export function GalleryOpener({ words, first }: { words: GalleryWords; first: string }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="vg">
      <button type="button" className="smp-more" aria-expanded={open} aria-controls="vg-body" onClick={() => setOpen((o) => !o)}>
        {open ? words.close : words.open}
      </button>
      <div id="vg-body">{open ? <Gallery words={words} first={first} /> : null}</div>
    </div>
  );
}
