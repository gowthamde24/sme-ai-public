"use client";

import { ChevronDown, X } from "lucide-react";
import * as React from "react";

/**
 * One compact field for a few choices out of a short list (owner, 25 Dec 2026: the 17 colour tick boxes looked bad): the picked ones as small removable tags in the field, and a button that opens the list below it. The list is plain
 * checkboxes (a screen reader and the keyboard use them as they are: Tab, Space, Escape closes), each row at least 44 px high, an optional colour dot beside the name; past `max` the others are off. Works at 390 px: the list
 * wraps under the field, never as a floating layer that leaves the screen. The values and their order are the caller's; nothing is saved here.
 */
export function MultiPick<T extends string>({ id, label, help, options, value, max, text, dot, disabled = false, onChange, words }: {
  id: string;
  label: string;
  help?: string;
  options: readonly T[];
  value: readonly T[];
  max: number;
  text: (v: T) => string;
  /** a CSS colour for the small dot beside a name (colours only) */
  dot?: (v: T) => string | null;
  disabled?: boolean;
  onChange: (next: T[]) => void;
  words: { choose: string; done: string; remove: (name: string) => string; none: string; count: (n: number, max: number) => string };
}) {
  const [open, setOpen] = React.useState(false);
  const box = React.useRef<HTMLDivElement>(null);
  const button = React.useRef<HTMLButtonElement>(null);
  // a click outside or Escape closes the list; the focus goes back to the button
  React.useEffect(() => {
    if (!open) return;
    const away = (e: MouseEvent) => (box.current && !box.current.contains(e.target as Node) ? setOpen(false) : undefined);
    const esc = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setOpen(false);
      button.current?.focus();
    };
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", away);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);
  const toggle = (v: T, on: boolean) => onChange(on ? (value.includes(v) || value.length >= max ? [...value] : [...value, v]) : value.filter((x) => x !== v));
  const Dot = ({ v }: { v: T }) => {
    const c = dot?.(v);
    // the frame carries the classes, the swatch inside only its colour (a style and classes never share one element: the source check)
    return c ? (
      <span aria-hidden="true" className="size-3.5 shrink-0 overflow-hidden rounded-full border border-edge">
        <span style={{ display: "block", width: "100%", height: "100%", background: c }} />
      </span>
    ) : null;
  };
  return (
    <div ref={box} data-part={`pick-${id}`} className="flex min-w-0 flex-col gap-1.5">
      <span id={`${id}-label`} className="text-sm font-semibold text-ink">
        {label}
      </span>
      <div className="flex min-h-12 min-w-0 flex-wrap items-center gap-1.5 rounded-lg border border-edge bg-surface px-2 py-1.5">
        {value.length === 0 ? <span className="px-1 text-[15px] text-muted">{words.none}</span> : null}
        {value.map((v) => (
          <span key={v} data-tag={v} className="inline-flex min-h-9 items-center gap-1.5 rounded-md bg-surface-2 py-1 pl-2.5 pr-1 text-[15px] text-ink">
            <Dot v={v} />
            {text(v)}
            <button type="button" disabled={disabled} aria-label={words.remove(text(v))} onClick={() => toggle(v, false)} className="grid size-11 place-items-center rounded-md text-muted hover:text-ink disabled:opacity-50 md:size-8">
              <X aria-hidden="true" className="size-4" />
            </button>
          </span>
        ))}
        <button
          ref={button}
          type="button"
          id={`${id}-open`}
          disabled={disabled}
          aria-expanded={open}
          aria-controls={`${id}-list`}
          aria-labelledby={`${id}-label ${id}-open`}
          onClick={() => setOpen((o) => !o)}
          className="ml-auto inline-flex min-h-11 items-center gap-1 rounded-md px-2.5 text-[15px] font-semibold text-ink hover:bg-surface-2 disabled:opacity-50"
        >
          {open ? words.done : words.choose}
          <ChevronDown aria-hidden="true" className={`size-4 transition-transform ${open ? "rotate-180" : ""}`} />
        </button>
      </div>
      {open ? (
        <fieldset id={`${id}-list`} className="m-0 min-w-0 rounded-lg border border-line bg-surface p-1">
          <legend className="sr-only">{label}</legend>
          <p className="m-0 px-2 pt-1 text-[13px] text-muted" aria-live="polite">
            {words.count(value.length, max)}
          </p>
          <div className="grid grid-cols-1 min-[380px]:grid-cols-2 md:grid-cols-3">
            {options.map((v) => {
              const on = value.includes(v);
              return (
                <label key={v} className={`flex min-h-11 items-center gap-2.5 rounded-md px-2 text-[15px] ${!on && value.length >= max ? "text-muted" : "text-ink"} hover:bg-surface-2`}>
                  <input type="checkbox" checked={on} disabled={disabled || (!on && value.length >= max)} onChange={(e) => toggle(v, e.target.checked)} className="size-5 shrink-0 accent-ink" />
                  <Dot v={v} />
                  <span className="min-w-0">{text(v)}</span>
                </label>
              );
            })}
          </div>
        </fieldset>
      ) : null}
      {help ? <p className="m-0 text-sm text-muted">{help}</p> : null}
    </div>
  );
}

/** The dot of each colour of the catalogue (a plain swatch; "multi" is a small rainbow). */
export const COLOUR_DOT: Readonly<Record<string, string>> = {
  red: "#c62828",
  maroon: "#7b1f2e",
  pink: "#e86a9b",
  orange: "#ef7d22",
  yellow: "#f2c230",
  green: "#2e7d32",
  blue: "#1e6fd9",
  navy: "#1f2f5c",
  purple: "#6a3d9a",
  black: "#1a1a1a",
  white: "#ffffff",
  cream: "#f3e8cf",
  gold: "#c9a23a",
  silver: "#b8bcc2",
  brown: "#7a4b2a",
  grey: "#8a8f96",
  multi: "conic-gradient(#c62828, #f2c230, #2e7d32, #1e6fd9, #6a3d9a, #c62828)",
};
