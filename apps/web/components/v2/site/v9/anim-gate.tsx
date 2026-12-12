"use client";

import { useEffect } from "react";

/**
 * Keeps the home page's CSS animations still while their section is off screen (owner, 12 Dec 2026: the page lagged on a real Android phone). One IntersectionObserver marks
 * each section that is out of view with `data-rest` (design/v9.css pauses every CSS animation inside it) and pauses the SVG animation clocks in it. Nothing is drawn; without the observer everything simply runs.
 */
export function AnimGate() {
  useEffect(() => {
    if (typeof IntersectionObserver === "undefined") return;
    const io = new IntersectionObserver((es) => {
      for (const e of es) {
        e.target.toggleAttribute("data-rest", !e.isIntersecting);
        // SVG animations (the light on the connection curves) have their own clock, which CSS does not pause
        for (const svg of e.target.querySelectorAll("svg")) {
          if (!(svg instanceof SVGSVGElement) || !svg.querySelector("animate, animateMotion")) continue;
          if (e.isIntersecting) svg.unpauseAnimations();
          else svg.pauseAnimations();
        }
      }
    }, { rootMargin: "120px 0px" });
    for (const s of document.querySelectorAll(".v9 section")) io.observe(s);
    return () => io.disconnect();
  }, []);
  return null;
}
