"use client";

import { useLayoutEffect, useRef, type ReactNode } from "react";

/**
 * The list of chats keeps its place when a chat is opened or another is chosen (job fast-taps, 30 Dec 2026). Opening a chat moves to its own address, so the page below the menu is drawn again and a list that had been scrolled went back to its top, with the
 * focus lost: with thirty chats, every switch was a search for where you were. A press on a row writes down the list's place and the row; the list drawn next (within five seconds) takes the place back and gives the focus to that row without moving the page.
 */
let kept: { top: number; href: string; at: number } | null = null;

export function KeepListPlace({ children, className }: { children: ReactNode; className?: string }) {
  const ref = useRef<HTMLUListElement>(null);
  useLayoutEffect(() => {
    const ul = ref.current;
    const k = kept;
    kept = null;
    if (!ul || !k || Date.now() - k.at > 5000) return;
    ul.scrollTop = k.top;
    const row = [...ul.querySelectorAll<HTMLAnchorElement>("a[href]")].find((a) => a.getAttribute("href") === k.href);
    if (document.activeElement === document.body) row?.focus({ preventScroll: true }); // (only when nothing else has the focus: never taken from a field the person is in)
  }, []);
  return (
    <ul
      ref={ref}
      className={className}
      data-part="chat-list"
      onClickCapture={(e) => {
        const a = (e.target as HTMLElement).closest("a[href]");
        if (a && ref.current && !e.metaKey && !e.ctrlKey && !e.shiftKey) kept = { top: ref.current.scrollTop, href: a.getAttribute("href") ?? "", at: Date.now() };
      }}
    >
      {children}
    </ul>
  );
}
