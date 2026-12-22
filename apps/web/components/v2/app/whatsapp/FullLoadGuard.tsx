"use client";

import { useEffect } from "react";

import { isMetaPopupPage } from "@/lib/security/meta-popup-pages";

/**
 * Meta's "Connect with Facebook" popup can answer back only if the DOCUMENT was loaded on a connect page (next.config.ts gives those pages COOP same-origin-allow-popups; an in-app move from another page keeps that
 * page's same-origin). This small part, drawn on both connect pages (and used by the card itself), reloads such a page once for real. Kept apart from the card so the page does not load the card's code for it.
 */
export const noSubscription = () => () => {};
const RELOAD_KEY = "fb.coop.reloaded";
type Store = Pick<Storage, "getItem" | "setItem" | "removeItem">;

/** The reload rule without doing anything: would this page reload now? (pathnames only; once per page per tab). Pure, so `ready` can be read from it. */
export function reloadDue(here: string, loadedUrl: string | null = loadedDocumentUrl(), storage: Pick<Storage, "getItem"> | null = safeSession()): boolean {
  const loaded = loadedPath(loadedUrl);
  if (!isMetaPopupPage(here) || loaded === null || loaded === here || isMetaPopupPage(loaded) || !storage) return false;
  try {
    return storage.getItem(RELOAD_KEY) !== here;
  } catch {
    return false;
  }
}

/**
 * True when this document was NOT loaded on the page it shows (an in-app move: the opener policy is still the one of the page it was loaded on) and this tab has not already reloaded for this page; it marks the
 * reload before it happens, so it is done at most once per page per tab (also when session storage cannot be read: then never, rather than in a loop). A page that WAS loaded for real clears the mark, so a later
 * in-app move to it in the same tab reloads again.
 */
export function needsFullLoad(here: string, loadedUrl: string | null = loadedDocumentUrl(), storage: Store | null = safeSession()): boolean {
  const loaded = loadedPath(loadedUrl);
  if (!isMetaPopupPage(here) || loaded === null || !storage) return false;
  try {
    if (loaded === here || isMetaPopupPage(loaded)) {
      storage.removeItem(RELOAD_KEY); // a good load: the next in-app move here may reload again
      return false;
    }
    if (storage.getItem(RELOAD_KEY) === here) return false;
    storage.setItem(RELOAD_KEY, here);
    return true;
  } catch {
    return false;
  }
}

/** Set once this document has started its reload: the old page may still render for a moment, and its button must stay off (the session mark alone would turn it on). Per document, never stored. */
let reloading = false;
export const reloadStarted = (): boolean => reloading;
/** Starts the reload of this document (the flag first, so a render in between keeps the button off). */
export function startReload(reload: () => void = () => window.location.reload()): void {
  reloading = true;
  reload();
}
/** For tests only: a fresh document. */
export function resetReloadState(): void {
  reloading = false;
}

/** Reload once if this page was reached by an in-app move (see needsFullLoad). Used by the card and by FullLoadGuard on the connect pages; the mark makes a second caller a no-op. */
export function useFullLoadGuard(): void {
  useEffect(() => {
    if (needsFullLoad(window.location.pathname)) startReload();
  }, []);
}

/** The guard as its own small part, drawn on both connect pages whether or not the card shows (so the reload does not depend on the card). Draws nothing. */
export function FullLoadGuard(): null {
  useFullLoadGuard();
  return null;
}

function loadedPath(url: string | null): string | null {
  if (url === null) return null;
  try {
    return new URL(url).pathname;
  } catch {
    return null;
  }
}
function loadedDocumentUrl(): string | null {
  const nav = typeof performance !== "undefined" && typeof performance.getEntriesByType === "function" ? (performance.getEntriesByType("navigation")[0] as PerformanceNavigationTiming | undefined) : undefined;
  return nav?.name ?? null;
}
function safeSession(): Storage | null {
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

