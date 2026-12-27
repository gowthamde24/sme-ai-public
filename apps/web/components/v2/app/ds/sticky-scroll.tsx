"use client";

import * as React from "react";

/**
 * A transcript that follows the newest line (owner, 14 Nov): while the reader is at the bottom it stays at the bottom as lines arrive or grow; if they scrolled up on purpose it is left alone and a "↓ New" pill says there is more below.
 * `resetKey` is the thing being shown (a chat, a conversation): a new one always opens at the bottom. `signature` changes whenever the content changes (the number of lines plus the length of the last one); `near` is how many pixels from the bottom still counts as "at the bottom".
 */
export function useStickyScroll<E extends HTMLElement>(signature: string | number, resetKey: string | number = "", near = 48) {
  const ref = React.useRef<E | null>(null);
  const stuck = React.useRef(true);
  const [unseen, setUnseen] = React.useState(false);
  // where WE last put it. The scroll event of our own move arrives later, when a tall new line may already have made "the bottom" lower: it is not the reader scrolling up
  const ours = React.useRef<number | null>(null);
  // whether the READER has moved it (wheel, touch, keys, a press on it) since this chat opened: a scroll event they did not cause (the tab was hidden while it opened, the box got its height late) is not "reading upwards"
  const moved = React.useRef(false);
  const jump = React.useCallback((el: E) => {
    el.scrollTop = el.scrollHeight;
    ours.current = el.scrollTop;
  }, []);
  const onScroll = React.useCallback(() => {
    const el = ref.current;
    if (!el) return;
    if (stuck.current && ours.current !== null && Math.abs(el.scrollTop - ours.current) <= 1) return;
    ours.current = null;
    if (!moved.current && stuck.current) return; // not the reader: a late layout moved it; the next draw, resize or visible tab puts it back at the newest line
    const atBottom = el.scrollHeight - el.scrollTop - el.clientHeight <= near;
    stuck.current = atBottom;
    if (atBottom) setUnseen(false);
  }, [near]);
  const shown = React.useRef(resetKey);
  React.useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (shown.current !== resetKey) {
      shown.current = resetKey;
      stuck.current = true;
      moved.current = false;
    }
    if (stuck.current) jump(el);
    else setUnseen(true);
  }, [signature]);
  // what is under a line can grow without a new line (a "Teach this" button, a picture): someone at the bottom is kept there after every draw
  React.useLayoutEffect(() => {
    const el = ref.current;
    if (el && stuck.current && el.scrollHeight - el.scrollTop - el.clientHeight > 1) jump(el);
  });
  // opened in a tab nobody was looking at (no layout yet: height 0), or the box was given its height late: when the tab becomes visible or the box changes size, someone who has not scrolled yet is taken to the newest line (owner's report, 27 Dec 2026: a chat opened at its OLDEST message)
  React.useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const mark = () => {
      moved.current = true;
    };
    const follow = () => {
      if (stuck.current && el.scrollHeight - el.scrollTop - el.clientHeight > 1) jump(el);
    };
    const onVisible = () => {
      if (document.visibilityState === "visible") follow();
    };
    const events = ["wheel", "touchstart", "pointerdown", "keydown"] as const;
    for (const e of events) el.addEventListener(e, mark, { passive: true });
    document.addEventListener("visibilitychange", onVisible);
    const ro = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(follow);
    ro?.observe(el);
    return () => {
      for (const e of events) el.removeEventListener(e, mark);
      document.removeEventListener("visibilitychange", onVisible);
      ro?.disconnect();
    };
  }, [jump]);
  const toBottom = React.useCallback(() => {
    const el = ref.current;
    stuck.current = true;
    setUnseen(false);
    if (el) jump(el);
  }, [jump]);
  return { ref, onScroll, unseen, toBottom };
}

/** The "↓ New" pill: sits at the bottom edge of the transcript's own box (the box needs `relative`); shown only when there is something unseen below. */
export function NewPill({ unseen, onClick, label, inside = false, below = false }: { unseen: boolean; onClick: () => void; label: string; /** the pill is a row of its own UNDER the box, so that it covers no line */ below?: boolean; /** the pill is the last child INSIDE the scrolling box (it sticks to its bottom edge): for a box whose own layout cannot take a wrapper */ inside?: boolean }) {
  if (!unseen) return null;
  const pill = (
    <button
      type="button"
      data-part="new-pill"
      onClick={onClick}
      className={`${below ? "mx-auto mt-2 block" : "absolute bottom-2 left-1/2 z-10 -translate-x-1/2"} min-h-9 rounded-md border border-brand-edge bg-brand px-3.5 text-xs font-bold text-on-brand shadow-[var(--v2-shadow-pop)]`}
    >
      {label}
    </button>
  );
  return inside ? <div className="sticky bottom-0 h-0">{pill}</div> : pill;
}
