"use client";

import * as React from "react";

const Global = React.lazy(() => import("./GlobalDictation"));

/**
 * The one small piece the workspace layout carries for the microphone on every text box: it waits for the first focus in a text box and only then loads the real thing (GlobalDictation, a chunk of its own), so the route-JS budget
 * of a page is not touched by the voice code. Where the browser cannot record, the real thing draws nothing (VoiceMic hides itself).
 */
export function DictationAttach() {
  const [on, setOn] = React.useState(false);
  React.useEffect(() => {
    if (on) return;
    const first = (e: FocusEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) setOn(true);
    };
    document.addEventListener("focusin", first);
    return () => document.removeEventListener("focusin", first);
  }, [on]);
  return on ? (
    <React.Suspense fallback={null}>
      <Global />
    </React.Suspense>
  ) : null;
}
