"use client";

import * as React from "react";

/** "Expand" on the live conversation is the person's own choice and stays on this device. A browser that will not keep it (private window) still works: the choice lasts while the page does. */
export const EXPANDED_KEY = "talk.expanded.v1";
const CHANGED = "talk-expanded";
let fallback = false;

const read = (): boolean => {
  try {
    const kept = window.localStorage.getItem(EXPANDED_KEY);
    return kept === null ? fallback : kept === "1";
  } catch {
    return fallback;
  }
};

export function useExpanded(): [boolean, (next: boolean) => void] {
  const on = React.useSyncExternalStore(
    (changed) => {
      window.addEventListener(CHANGED, changed);
      window.addEventListener("storage", changed);
      return () => {
        window.removeEventListener(CHANGED, changed);
        window.removeEventListener("storage", changed);
      };
    },
    read,
    () => false,
  );
  const set = React.useCallback((next: boolean) => {
    fallback = next;
    try {
      window.localStorage.setItem(EXPANDED_KEY, next ? "1" : "0");
    } catch {
      /* kept for this page only */
    }
    window.dispatchEvent(new Event(CHANGED));
  }, []);
  return [on, set];
}
