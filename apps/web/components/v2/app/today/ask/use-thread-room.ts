"use client";

import * as React from "react";

const GAP = 12;
const FLOOR = 160;

/**
 * Today's conversation box on a desktop (owner, 8 Dec 2026): it grows with the chat until it, with the typing line and its buttons, fills the screen, and only then scrolls inside. The limit is written as `--thread-max` on the box: the screen less the app's
 * top bar and everything else in the command bar. While the person is at the typing line the page follows the growth, so the line and the buttons stay in view; someone who scrolled elsewhere is left alone.
 */
export function useThreadRoom(box: React.RefObject<HTMLElement | null>, on: boolean): void {
  React.useLayoutEffect(() => {
    const el = box.current;
    if (!on || !el || typeof ResizeObserver !== "function") return;
    const host = el.closest<HTMLElement>("#ask");
    if (!host) return;
    const top = () => document.querySelector("header.sticky")?.getBoundingClientRect().height ?? 0;
    const end = () => host.getBoundingClientRect().bottom;
    let height = 0;
    let wasInView = end() <= window.innerHeight;
    const fit = () => {
      if (el.getClientRects().length === 0) return; // not drawn (a phone's hidden command bar)
      el.style.setProperty("--thread-max", `${Math.max(FLOOR, Math.floor(window.innerHeight - top() - (host.offsetHeight - el.offsetHeight) - 2 * GAP))}px`);
      const grew = el.offsetHeight > height;
      height = el.offsetHeight;
      const below = end() - (window.innerHeight - GAP);
      if (grew && below > 0 && (wasInView || host.contains(document.activeElement))) window.scrollBy(0, below);
      wasInView = end() <= window.innerHeight;
    };
    const scrolled = () => {
      wasInView = end() <= window.innerHeight;
    };
    const watch = new ResizeObserver(fit);
    watch.observe(el);
    watch.observe(host);
    window.addEventListener("resize", fit);
    window.addEventListener("scroll", scrolled, { passive: true });
    fit();
    return () => {
      watch.disconnect();
      window.removeEventListener("resize", fit);
      window.removeEventListener("scroll", scrolled);
    };
  }, [box, on]);
}
