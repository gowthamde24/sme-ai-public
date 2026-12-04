"use client";

import * as React from "react";
import { createPortal } from "react-dom";

import { VoiceMic, voiceAllowed } from "./VoiceMic";

type Field = HTMLInputElement | HTMLTextAreaElement;

/** The words a person has written in the CLOSE neighbourhood of a field that already has its own microphone (a mic button three levels up or fewer): it gets no second one. */
function hasOwnMic(el: Field): boolean {
  let p: HTMLElement | null = el.parentElement;
  for (let i = 0; i < 3 && p; i += 1, p = p.parentElement) if (Array.from(p.querySelectorAll("[data-voice-mic]")).some((b) => !b.closest("[data-global-mic]"))) return true; // (our own floating mic does not count)
  return false;
}

/**
 * Which field may get the microphone of the global dictation: the SAME rule as every other microphone (`voiceAllowed`: a password, a one-time code, a phone number, an e-mail address, a number, an address of a site, a card or bank
 * detail, a GSTIN/PAN/IFSC/UPI, anything disabled or read-only, anything marked `data-voice="never"` is refused), and a field that already has a microphone of its own is left alone. A field can also opt out with `data-voice="never"`.
 */
export function eligible(el: EventTarget | null): el is Field {
  return (el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement) && voiceAllowed(el) && !hasOwnMic(el);
}

const MIC_ROOM = 56; // px of the right edge kept free of text while a field carries the microphone (the 44 px button and its margin)

/**
 * "A microphone on every input box" (owner, 5 Dec 2026): ONE microphone follows the focus. When a person focuses a text field that may have one, a round mic appears inside its right edge (the same VoiceMic every dictating field uses:
 * tap to start and stop, a timer while it listens, the language chip, Undo, the words go in at the caret, nothing is stored); it goes when the focus goes. No screen is edited: this is attached once, by the workspace layout,
 * and only loaded after the first focus in a text field (DictationAttach).
 */
export default function GlobalDictation() {
  const [field, setField] = React.useState<Field | null>(null);
  const [box, setBox] = React.useState<{ left: number; top: number; width: number; height: number } | null>(null);
  const target = React.useRef<Field | null>(null);
  const serial = React.useRef(0);
  const overlay = React.useRef<HTMLDivElement>(null);
  target.current = field;

  const pick = React.useCallback((el: Field | null) => {
    setField((now) => {
      if (now !== el) serial.current += 1;
      return el;
    });
  }, []);

  React.useEffect(() => {
    if (eligible(document.activeElement)) pick(document.activeElement);
    const onIn = (e: FocusEvent) => {
      if (eligible(e.target)) pick(e.target);
      else if (!(e.target instanceof Node && overlay.current?.contains(e.target))) pick(null);
    };
    const onOut = () => {
      // the focus is on its way somewhere else: when it lands outside the field and outside the microphone, and nothing is being recorded, the microphone goes
      window.setTimeout(() => {
        const active = document.activeElement;
        if (active === target.current || (active instanceof Node && overlay.current?.contains(active))) return;
        if (overlay.current?.querySelector('[data-state="listening"],[data-state="asking"],[data-state="finishing"]')) return;
        pick(null);
      }, 120);
    };
    document.addEventListener("focusin", onIn);
    document.addEventListener("focusout", onOut);
    return () => {
      document.removeEventListener("focusin", onIn);
      document.removeEventListener("focusout", onOut);
    };
  }, [pick]);

  // where the field is now, and again when the page scrolls or resizes or a growing box changes its size
  React.useLayoutEffect(() => {
    if (!field) {
      setBox(null);
      return;
    }
    let frame = 0;
    const measure = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        const r = field.getBoundingClientRect();
        setBox(r.width > 0 && r.height > 0 ? { left: r.left, top: r.top, width: r.width, height: field instanceof HTMLTextAreaElement ? Math.min(r.height, 60) : r.height } : null);
      });
    };
    const r0 = field.getBoundingClientRect();
    setBox(r0.width > 0 && r0.height > 0 ? { left: r0.left, top: r0.top, width: r0.width, height: field instanceof HTMLTextAreaElement ? Math.min(r0.height, 60) : r0.height } : null);
    const previous = field.style.paddingRight;
    const current = parseFloat(getComputedStyle(field).paddingRight) || 0;
    if (current < MIC_ROOM) field.style.paddingRight = `${MIC_ROOM}px`;
    window.addEventListener("scroll", measure, true);
    window.addEventListener("resize", measure);
    const watcher = typeof ResizeObserver === "function" ? new ResizeObserver(measure) : null;
    watcher?.observe(field);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("scroll", measure, true);
      window.removeEventListener("resize", measure);
      watcher?.disconnect();
      field.style.paddingRight = previous;
    };
  }, [field]);

  if (!field || !box || typeof document === "undefined") return null;
  // what the mic has to say (the language chip, the timer, Undo, a refusal) never covers the page's text: it is a small label fixed at the edge of the screen AWAY from the field (bottom for a field in the upper half, top for the lower half)
  const toast = box.top > window.innerHeight / 2 ? "[&_[data-part=mic-panel]]:!top-16 [&_[data-part=mic-panel]]:!bottom-auto" : "[&_[data-part=mic-panel]]:!bottom-20 [&_[data-part=mic-panel]]:!top-auto";
  return createPortal(
    <div ref={overlay} data-global-mic="" data-toast={box.top > window.innerHeight / 2 ? "top" : "bottom"} className={`[&_[data-part=mic-panel]]:!fixed [&_[data-part=mic-panel]]:!left-1/2 [&_[data-part=mic-panel]]:!mt-0 [&_[data-part=mic-panel]]:!-translate-x-1/2 [&_[data-part=mic-panel]]:!items-center ${toast}`} style={{ position: "fixed", left: box.left, top: box.top, width: box.width, height: box.height, pointerEvents: "none", zIndex: 60 }}>
      <VoiceMic key={serial.current} target={target} inline focused />
    </div>,
    document.body,
  );
}
