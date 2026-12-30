"use client";

import { useEffect, useSyncExternalStore } from "react";

/**
 * The menu row a person has just tapped (30 Dec 2026, job fast-taps): the row turns current AT ONCE on the tap, not after the page's data has come (on a phone that was 1-2 s of "nothing happened").
 * One small store for the whole window, so the side menu, the phone's tab bar and the More sheet all agree. It holds the address tapped and the page the window was on, and nothing else: no data, nothing from a person.
 * It is cleared when the window's page CHANGES (the page arrived, a redirect took it elsewhere, Back or Forward was pressed) or after eight seconds (a move that never came).
 */
type Tapped = { href: string; from: string };
let tapped: Tapped | null = null;
let timer: ReturnType<typeof setTimeout> | undefined;
let listening = false;
const listeners = new Set<() => void>();

const pathOf = (href: string) => href.split(/[?#]/)[0] ?? href;
const emit = () => {
  for (const l of listeners) l();
};

function set(next: Tapped | null): void {
  if (next === tapped) return;
  tapped = next;
  if (timer) clearTimeout(timer);
  timer = next ? setTimeout(() => set(null), 8000) : undefined;
  if (next && !listening && typeof window !== "undefined") {
    listening = true;
    window.addEventListener("popstate", () => set(null)); // Back and Forward: whatever was tapped is no longer where the person is going
  }
  emit();
}

/** A menu address was tapped (`from`: the page the window is on, by default the browser's own). `null` clears it. */
export function tapNav(href: unknown, from?: string): void {
  const h = typeof href === "string" ? href : href && typeof href === "object" && "pathname" in href && typeof href.pathname === "string" ? href.pathname : null;
  if (h === null) return set(null);
  if (tapped?.href === h) return;
  set({ href: h, from: from ?? (typeof window !== "undefined" ? window.location.pathname : "") });
}

const subscribe = (l: () => void) => {
  listeners.add(l);
  return () => void listeners.delete(l);
};

/** The address tapped and not yet arrived at (null otherwise). `pathname` is where the window is now: any change from where it was at the tap ends it, and so does being on the very page tapped. */
export function useTappedNav(pathname: string): string | null {
  const t = useSyncExternalStore(subscribe, () => tapped, () => null);
  const done = t !== null && (pathname !== t.from || pathOf(t.href) === pathname);
  useEffect(() => {
    if (done && tapped === t) set(null); // (only the tap this render saw: a newer tap is not ended by an old render)
  }, [done, t]);
  return t !== null && !done ? t.href : null;
}
