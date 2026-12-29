"use client";

import * as React from "react";

import { piecesOf, type Blank, type BlankWords } from "@/lib/templates/blanks";
import { blankAt, keepWhole, outsideBlank, toShown, toStored, wholeBlank } from "@/lib/templates/message-blanks";

import { fieldInput } from "../ui";

export type MessageBoxHandle = { /** puts a blank where the caret is (at the end when the box was never touched) */ insert: (b: Blank) => void };

// the layer behind must break its lines exactly where the box does: the same box, the same letters
const SAME = ["font-family", "font-size", "font-weight", "line-height", "letter-spacing", "padding-top", "padding-right", "padding-bottom", "padding-left", "border-top-width", "border-left-width", "border-right-width", "border-bottom-width"] as const;
const layer = "col-start-1 row-start-1 box-border min-h-36 w-full min-w-0 whitespace-pre-wrap break-words px-3 py-2";

/**
 * The message box of "New template": an ordinary text box, so undo, paste, screen readers and Indian-language keyboards work as everywhere. A blank is a readable word, [Customer's name]; its colour is drawn by a layer BEHIND the box
 * (the same text, invisible, with a coloured ground under each blank). The layer also gives the box its height, so nothing ever scrolls inside it. `value` and `onChange` speak the stored form ({{1}}), which the person never sees.
 */
export function MessageBox({ ref, id, value, onChange, words, lang, invalid, describedBy }: { ref: React.Ref<MessageBoxHandle>; id: string; value: string; onChange: (stored: string) => void; words: BlankWords; lang: string; invalid: boolean; describedBy: string }) {
  const box = React.useRef<HTMLTextAreaElement>(null);
  const back = React.useRef<HTMLDivElement>(null);
  const caret = React.useRef<number | null>(null); // where it stood last; null = the box was never touched
  const next = React.useRef<number | null>(null); // where it must stand after this change is drawn
  const text = toShown(value, words);

  React.useLayoutEffect(() => {
    const copy = () => {
      if (!box.current || !back.current) return;
      const from = getComputedStyle(box.current);
      for (const p of SAME) back.current.style.setProperty(p, from.getPropertyValue(p), "important");
    };
    copy();
    window.addEventListener("resize", copy);
    return () => window.removeEventListener("resize", copy);
  }, []);
  React.useLayoutEffect(() => {
    if (next.current === null) return;
    box.current?.setSelectionRange(next.current, next.current);
    caret.current = next.current;
    next.current = null;
  });

  const put = (shown: string, at: number) => {
    next.current = at;
    onChange(toStored(shown, words));
  };
  React.useImperativeHandle(ref, () => ({
    insert(b) {
      const el = box.current;
      if (!el) return;
      const untouched = caret.current === null;
      const from = untouched ? text.length : el.selectionStart;
      const to = untouched ? text.length : el.selectionEnd;
      const piece = blankAt(text, from, to, b, words);
      el.focus();
      el.setSelectionRange(from, to);
      // the browser's own insert keeps Undo working; where it is not there the text is set by hand
      if (typeof document.execCommand === "function" && document.execCommand("insertText", false, piece)) return;
      put(text.slice(0, from) + piece + text.slice(to), from + piece.length);
    },
  }));

  function change(e: React.ChangeEvent<HTMLTextAreaElement>) {
    const typed = e.target.value;
    const at = e.target.selectionStart;
    const how = e.nativeEvent as InputEvent;
    caret.current = at;
    // an undo puts back what was there: never corrected. A letter that is still being composed is left to the keyboard.
    const undo = how.inputType === "historyUndo" || how.inputType === "historyRedo";
    const composing = how.isComposing === true && !how.inputType?.startsWith("delete");
    const kept = undo || composing ? { text: typed, caret: at } : keepWhole(text, typed, at, words);
    const shown = toShown(kept.text, words); // a pasted {{1}} becomes its word
    if (shown === typed) return onChange(toStored(typed, words));
    put(shown, toShown(kept.text.slice(0, kept.caret), words).length);
  }
  function keyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    const el = e.currentTarget;
    if ((e.key !== "Backspace" && e.key !== "Delete") || e.nativeEvent.isComposing || el.selectionStart !== el.selectionEnd) return;
    // the whole blank is selected and the browser deletes it itself, so Undo brings it back in one step
    const whole = wholeBlank(text, el.selectionStart, e.key, words);
    if (whole) el.setSelectionRange(whole.from, whole.to);
  }
  function select(e: React.SyntheticEvent<HTMLTextAreaElement>) {
    const el = e.currentTarget;
    if (document.activeElement !== el) return;
    if (el.selectionStart === el.selectionEnd) {
      const at = outsideBlank(text, el.selectionStart, caret.current ?? 0, words);
      if (at !== el.selectionStart) el.setSelectionRange(at, at);
    }
    caret.current = el.selectionEnd;
  }

  return (
    <div className="grid min-w-0 grid-cols-[minmax(0,1fr)] rounded-lg bg-surface">
      <div ref={back} aria-hidden="true" data-part="blank-colours" className={`${layer} pointer-events-none select-none border border-transparent text-transparent`}>
        {piecesOf(value).map((p, i) =>
          p.blank ? (
            <span key={i} data-blank={p.blank} className="box-decoration-clone rounded bg-[color-mix(in_srgb,var(--v2-brand)_18%,transparent)] shadow-[0_0_0_1px_var(--v2-brand)]">
              {`[${words[p.blank]}]`}
            </span>
          ) : (
            p.text
          ),
        )}
        {/* a last empty line needs something on it to have a height */}
        {"\u200b"}
      </div>
      <textarea
        ref={box}
        id={id}
        lang={lang}
        rows={5}
        value={text}
        aria-invalid={invalid || undefined}
        aria-describedby={describedBy}
        onChange={change}
        onKeyDown={keyDown}
        onSelect={select}
        onFocus={() => (caret.current ??= text.length)}
        className={`${fieldInput.replace("bg-surface", "bg-transparent")} ${layer} relative resize-none overflow-hidden`}
      />
    </div>
  );
}
