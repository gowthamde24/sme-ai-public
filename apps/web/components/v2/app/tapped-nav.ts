"use client";

import { useEffect, useSyncExternalStore } from "react";

/**
 * The menu row a person has just tapped (30 Dec 2026, job fast-taps): the row turns current AT ONCE on the tap, not after the page's data has come (on a phone that was 1-2 s of "nothing happened").
 * One small store for the whole window, so the side menu, the phone's tab bar and the More sheet all agree. It is cleared when the page has arrived, or after eight seconds (a move that never came), and it is only ever the address of a link
 * of the menu that was tapped: it holds no data and nothing from a person.
 */
let tapped: string | null = null;
let timer: ReturnType<typeof setTimeout> | undefined;
const listeners = new Set<() => void>();

const pathOf = (href: string) => href.split(/[?#]/)[0] ?? href;

export function tapNav(href: unknown): void {
  const h = typeof href === "string" ? href : href && typeof href === "object" && "pathname" in href && typeof href.pathname === "string" ? href.pathname : null;
  if (h === tapped) return;
  tapped = h;
  if (timer) clearTimeout(timer);
  timer = h ? setTimeout(() => tapNav(null), 8000) : undefined;
  for (const l of listeners) l();
}

const subscribe = (l: () => void) => {
  listeners.add(l);
  return () => void listeners.delete(l);
};

/** The address tapped and not yet arrived at (null otherwise). `pathname` is where the window is now. */
export function useTappedNav(pathname: string): string | null {
  const t = useSyncExternalStore(subscribe, () => tapped, () => null);
  const arrived = t !== null && pathOf(t) === pathname;
  useEffect(() => {
    if (arrived) tapNav(null);
  }, [arrived]);
  return arrived ? null : t;
}
