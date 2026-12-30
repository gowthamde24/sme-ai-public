/**
 * The menu row a person has just tapped is current AT ONCE (30 Dec 2026, job fast-taps): on a phone the page's data takes a second or two, and the old row stayed marked all that time. This module is its own chunk (IntentLink asks for it once the page is up),
 * so it adds nothing to the page's first load. It listens for clicks on the menu's links itself, and works on the page, not on React: it puts `data-tapped` on the row and `data-tapping` on <html>, and design/tap.css draws the mark. It takes both
 * away when the window's page changes (arrived, a redirect), on Back or Forward, or after eight seconds. It holds no data and nothing from a person.
 */
let off: (() => void) | null = null;

export function tapMark(row: HTMLElement): void {
  off?.();
  const root = document.documentElement;
  const from = location.pathname;
  const t0 = Date.now();
  row.setAttribute("data-tapped", "");
  root.setAttribute("data-tapping", "");
  if (row.closest("[data-more-sheet]")) root.setAttribute("data-tap-more", ""); // a row of the More sheet: More is the tab lit
  const timer = setInterval(() => {
    if (location.pathname !== from || Date.now() - t0 > 8000) off?.();
  }, 50);
  const clear = () => off?.();
  addEventListener("popstate", clear);
  off = () => {
    off = null;
    clearInterval(timer);
    removeEventListener("popstate", clear);
    row.removeAttribute("data-tapped");
    root.removeAttribute("data-tapping");
    root.removeAttribute("data-tap-more");
  };
}

/** A plain click (no modifier key, the main button) on a link of the menu or of the phone's bottom bar to another page of this site. */
export function onMenuClick(e: MouseEvent): void {
  const a = e.target instanceof Element ? e.target.closest<HTMLAnchorElement>("a[data-nav-row],a[data-bar-tab]") : null;
  if (!a || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || a.origin !== location.origin) return;
  if (a.pathname !== location.pathname) tapMark(a);
  else off?.(); // the page's own row: nothing moves, so a mark still running (a tap on another row, then back to this one) goes
}
if (typeof document !== "undefined") document.addEventListener("click", onMenuClick, true);
