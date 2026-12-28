"use client";

import * as React from "react";

import { isTouchScreen, sendsOnEnter } from "../../today/composer-keys";

// NOTE: no `overflow-y-hidden` class on the box: in this app that utility is `!important` and would beat the scroll setting below (the owner could not scroll a long text, 28 Dec 2026)
const MAX_SHARE = 0.4; // the box grows with the text up to 40 % of the window's height (owner, 28 Dec 2026), then scrolls inside

/**
 * The reply field of a chat: ONE text box across the full width of the composer (the toolbar with attach, mic, language and Send sits on its own row under it, owner 16 Nov: the mic used to sit inside the box and overlap the text and the scrollbar). It is one line that grows with the text up to 40 % of the window's height; a visible scrollbar shows only when the text is longer than that (the wheel scrolls the box, not the chat behind it), never on an empty or short box. Enter sends and Shift+Enter is a new line on a computer, Enter is a new line on a phone (the Send button sends).
 */
export function ReplyBox({ id, value, onChange, onSend, placeholder, maxLength, inputRef, disabled = false, lang }: { /** the language of the reply: what the microphone listens for (one control, the language menu next to the box) */ lang?: string; id: string; value: string; onChange: (v: string) => void; onSend: () => void; placeholder: string; maxLength: number; inputRef: React.RefObject<HTMLTextAreaElement | null>; disabled?: boolean }) {
  React.useLayoutEffect(() => {
    const el = inputRef.current;
    if (!el) return;
    el.style.height = "auto";
    const h = el.scrollHeight;
    const max = Math.max(96, Math.round(window.innerHeight * MAX_SHARE));
    el.style.height = `${Math.min(h, max)}px`;
    el.style.overflowY = h > max + 1 ? "scroll" : "hidden";
  }, [value, inputRef]);
  return (
    <textarea
      ref={inputRef}
      id={id}
      rows={1}
      lang={lang}
      value={value}
      maxLength={maxLength}
      placeholder={placeholder}
      disabled={disabled}
      onChange={(e) => onChange(e.target.value)}
      onKeyDown={(e) => {
        if (sendsOnEnter(e, isTouchScreen())) {
          e.preventDefault();
          onSend();
        }
      }}
      className="block min-h-12 w-full resize-none overscroll-contain rounded-xl border border-line bg-surface px-3.5 py-3 text-[14px] leading-6 text-ink outline-none placeholder:text-muted focus:border-brand-edge focus-visible:outline-none disabled:opacity-60 [&::-webkit-scrollbar]:w-2.5 [&::-webkit-scrollbar-thumb]:rounded-full [&::-webkit-scrollbar-thumb]:bg-[var(--v2-border)] [&::-webkit-scrollbar-track]:bg-transparent"
    />
  );
}
