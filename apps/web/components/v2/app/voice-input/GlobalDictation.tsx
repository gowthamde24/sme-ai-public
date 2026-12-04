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

const MIC_ROOM = 176; // px of the right edge kept free of text while a field carries the microphone (the 40 px round button, the language chip beside it and 8 px of air); the real width of the chip is measured once it is drawn and this grows or shrinks to fit
const MIN_FIELD = 40; // a field that carries the microphone is at least as tall as the 40 px buttons, so the icon and the chip sit inside it

/**
 * "A microphone on every input box" (owner, 5 Dec 2026): ONE microphone follows the focus. When a person focuses a text field that may have one, a round mic appears inside its right edge (the same VoiceMic every dictating field uses:
 * tap to start and stop, a timer while it listens, the language chip, Undo, the words go in at the caret, nothing is stored); it goes when the focus goes. No screen is edited: this is attached once, by the workspace layout,
 * and only loaded after the first focus in a text field (DictationAttach).
 */
export default function GlobalDictation() {
  // the field that carries the microphone and a counter that restarts the mic when the field changes (state, not a ref: nothing is read from a ref while drawing)
  const [picked, setPicked] = React.useState<{ el: Field | null; n: number }>({ el: null, n: 0 });
  const field = picked.el;
  const [box, setBox] = React.useState<{ of: Field; left: number; top: number; width: number; height: number } | null>(null);
  const target = React.useRef<Field | null>(null);
  const overlay = React.useRef<HTMLDivElement>(null);
  React.useEffect(() => {
    target.current = field; // what the mic and the focus handlers read; set after the draw, never during it
  }, [field]);

  const pick = React.useCallback((el: Field | null) => {
    setPicked((now) => (now.el === el ? now : { el, n: now.n + 1 }));
  }, []);

  React.useEffect(() => {
    // a field that already has the focus when this chunk loads (the first focus is what loaded it): taken on the next frame, not inside the effect
    const first = window.requestAnimationFrame(() => {
      if (eligible(document.activeElement)) pick(document.activeElement);
    });
    const onIn = (e: FocusEvent) => {
      if (eligible(e.target)) pick(e.target);
      else if (!(e.target instanceof Node && overlay.current?.contains(e.target))) pick(null);
    };
    const pending = new Set<number>(); // the blur timers still waiting: cleared when this goes away, so none fires into a page that has moved on (or a test that has ended)
    const onOut = () => {
      // the focus is on its way somewhere else: when it lands outside the field and outside the microphone, and nothing is being recorded, the microphone goes
      const id = window.setTimeout(() => {
        pending.delete(id);
        const active = document.activeElement;
        if (active === target.current || (active instanceof Node && overlay.current?.contains(active))) return;
        if (overlay.current?.querySelector('[data-state="listening"],[data-state="asking"],[data-state="finishing"]')) return;
        pick(null);
      }, 120);
      pending.add(id);
    };
    document.addEventListener("focusin", onIn);
    document.addEventListener("focusout", onOut);
    return () => {
      window.cancelAnimationFrame(first);
      pending.forEach((id) => window.clearTimeout(id));
      document.removeEventListener("focusin", onIn);
      document.removeEventListener("focusout", onOut);
    };
  }, [pick]);

  // where the field is now, and again when the page scrolls or resizes or a growing box changes its size
  React.useLayoutEffect(() => {
    if (!field) return; // (a box that belongs to another field is never drawn: see the return below)
    let frame = 0;
    const measure = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        const r = field.getBoundingClientRect();
        setBox(r.width > 0 && r.height > 0 ? { of: field, left: r.left, top: r.top, width: r.width, height: field instanceof HTMLTextAreaElement ? Math.min(r.height, 60) : r.height } : null);
      });
    };
    measure();
    // inline styles with !important: the density rules of ds.css set these on every field and would win over a plain inline value
    const restore = (prop: string) => {
      const value = field.style.getPropertyValue(prop);
      const priority = field.style.getPropertyPriority(prop);
      return () => (value ? field.style.setProperty(prop, value, priority) : field.style.removeProperty(prop));
    };
    const undo = [restore("padding-right"), restore("min-height"), restore("outline-offset"), restore("width")];
    const current = parseFloat(getComputedStyle(field).paddingRight) || 0;
    const width0 = field.getBoundingClientRect().width;
    // an inline box that is only as wide as its text (a field inside a sentence) grows by what the controls take, so its text is not cut. A field that FILLS its row (every textarea and input of a form: they are inline-block
    // too, at the full width of their column) keeps its width: the controls live inside its padding, so it never becomes wider than its card (owner bug on staging, 5 Dec 2026: the test-call box ran past its card)
    const holder = field.parentElement;
    const holderStyle = holder ? getComputedStyle(holder) : null;
    const room = holder && holderStyle ? holder.clientWidth - (parseFloat(holderStyle.paddingLeft) || 0) - (parseFloat(holderStyle.paddingRight) || 0) : 0;
    const fills = room > 0 && width0 >= room - 2;
    const inline = getComputedStyle(field).display.startsWith("inline") && !fills;
    const reserve = (pad: number) => {
      field.style.setProperty("padding-right", `${pad}px`, "important");
      if (inline && width0 > 0) field.style.setProperty("width", `${width0 + (pad - current)}px`, "important");
    };
    if (current < MIC_ROOM) reserve(MIC_ROOM);
    measure();
    if (field.getBoundingClientRect().height < MIN_FIELD) field.style.setProperty("min-height", `${MIN_FIELD}px`, "important");
    field.style.setProperty("outline-offset", "0px", "important"); // the focus ring touches the border: ONE ring, not a ring and a thin line with a gap between them
    // once the chip is drawn: the text stops 8 px before it, whatever the language's name is (a long value is cut before the chip, not under it)
    let fit = 0;
    let tries = 0;
    const settle = () => {
      const chip = document.querySelector<HTMLElement>("[data-global-mic] [data-part=hear]");
      if (!chip) {
        // the button draws a frame or two after its box: look again (a few times), never once
        if (++tries < 30) fit = window.setTimeout(settle, 100);
        else undo.forEach((u) => u()); // no mic came (the browser cannot record, or the screen is not one that has it): the room kept for it is given back, never left as a blank gap
        return;
      }
      const need = Math.ceil(48 + chip.getBoundingClientRect().width + 8); // the chip sits 48 px from the field's right edge (right-12); its own width and 8 px of air (measured by width, not by position: the field may be moving)
      if (need > 0 && Math.abs(need - (parseFloat(getComputedStyle(field).paddingRight) || 0)) > 1) reserve(Math.max(need, current));
      measure(); // the field changed its size by our own hand: the controls follow it at once
    };
    fit = window.setTimeout(settle, 80);
    window.addEventListener("scroll", measure, true);
    window.addEventListener("resize", measure);
    const watcher = typeof ResizeObserver === "function" ? new ResizeObserver(measure) : null;
    watcher?.observe(field);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("scroll", measure, true);
      window.removeEventListener("resize", measure);
      watcher?.disconnect();
      window.clearTimeout(fit);
      undo.forEach((u) => u());
    };
  }, [field]);

  if (!field || !box || box.of !== field || typeof document === "undefined") return null;
  return createPortal(
    <div ref={overlay} data-global-mic="" style={{ position: "fixed", left: box.left, top: box.top, width: box.width, height: box.height, pointerEvents: "none", zIndex: 60 }}>
      <VoiceMic key={picked.n} target={target} inline compact focused />
    </div>,
    document.body,
  );
}
