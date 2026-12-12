"use client";

import { useEffect, useState } from "react";

/**
 * The bar at the foot of a phone screen (landing v2): "Hear a call" and "Join early access", shown after the first screen has gone by and hidden again near the page's end (where the early-access form itself is). Phones only
 * (the CSS hides it from 768 px up). A chunk of its own, on the client only.
 */
export function StickyBar({ hear, join, hearLabel, joinLabel }: { hear: string | null; join: string; hearLabel: string; joinLabel: string }) {
  const [shown, setShown] = useState(false);
  useEffect(() => {
    const on = () => {
      const y = window.scrollY;
      const end = document.documentElement.scrollHeight - window.innerHeight - 600;
      setShown(y > window.innerHeight * 0.8 && y < end);
    };
    on();
    window.addEventListener("scroll", on, { passive: true });
    return () => window.removeEventListener("scroll", on);
  }, []);
  return (
    <div className={`v2-sticky${shown ? " is-on" : ""}`} data-part="sticky-bar" aria-hidden={shown ? undefined : "true"}>
      {hear ? (
        <a href={hear} className="v2-sticky-hear" tabIndex={shown ? 0 : -1}>{hearLabel}</a>
      ) : null}
      <a href={join} className="btn-primary v2-sticky-join" tabIndex={shown ? 0 : -1}>{joinLabel}</a>
    </div>
  );
}
