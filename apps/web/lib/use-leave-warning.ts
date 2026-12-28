"use client";

import * as React from "react";

/**
 * A page with words or prices that are not saved yet (planner, 28 Dec 2026, point 13): while `active`, closing the tab or leaving the site asks first, and when the tab is hidden (switching away, a phone locking) `onHide` runs so
 * the change can be saved at once. It never blocks leaving when there is nothing unsaved. Moving inside the app is the page's own business (it saves on leaving the field).
 */
export function useLeaveWarning(active: boolean, onHide?: () => void): void {
  const hide = React.useRef(onHide);
  React.useEffect(() => {
    hide.current = onHide;
  });
  React.useEffect(() => {
    if (!active) return;
    const ask = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    const away = () => {
      if (document.visibilityState === "hidden") hide.current?.();
    };
    window.addEventListener("beforeunload", ask);
    document.addEventListener("visibilitychange", away);
    return () => {
      window.removeEventListener("beforeunload", ask);
      document.removeEventListener("visibilitychange", away);
    };
  }, [active]);
}
