"use client";

import { useRouter } from "next/navigation";
import * as React from "react";

import { applyLines, mergeServerLines, nextDelayMs, parseLinesAnswer, type LiveLine } from "@/lib/calls/live-lines";

/**
 * The live panel's transcript, kept fresh between the page's own 5 s reads (owner, 2 Dec 2026: "faster live updates"). While the call is live and the tab is in view it asks the web's own route
 * (`.../calls/{id}/lines?after=n`, ONE cheap API read answered from memory) every 2 seconds and puts the answer in by line number, so a line shows within about 2 s and a late English gloss replaces its line.
 * It does not stop at hang-up: the API says `live:false, state:"ending"` first and `ended:true` a moment later with the final lines; only then it asks the page to read itself once (the summary and the buttons of a
 * finished call) and stops. A failure waits twice as long each time (up to 20 s); a 401/403/404 stops it (the page's own 5 s read stays). The page's full read still happens every 5 s and its lines are merged in.
 */
export function useLiveLines({ base, callId, live, initial, enabled }: { base: string; callId: string; live: boolean; initial: readonly LiveLine[] | null; enabled: boolean }): LiveLine[] | null {
  const router = useRouter();
  const reread = React.useRef(router.refresh); // read through a ref: the asking loop must not restart when the router object is a new one
  React.useEffect(() => {
    reread.current = router.refresh;
  });
  const [lines, setLines] = React.useState<LiveLine[] | null>(initial ? initial.slice() : null);
  const held = React.useRef<LiveLine[]>(initial ? initial.slice() : []);
  const done = React.useRef(false); // the record was seen closed: nothing more to ask
  const armed = React.useRef(live); // it saw the call live in this panel: it keeps asking after the page says "not live" until the record is closed
  React.useEffect(() => {
    if (!initial) return;
    held.current = mergeServerLines(held.current, initial);
    setLines(held.current.slice());
  }, [initial]);
  const url = `${base}/calls/${callId}/lines`;
  React.useEffect(() => {
    if (live) armed.current = true;
    if (!enabled || !armed.current || done.current) return;
    let stopped = false;
    let failures = 0;
    let giveUp = 0; // asks made after the page said "not live" and the record has still not closed: at most 15 (about 30 s), then the page reads itself and that is the end
    let timer: ReturnType<typeof setTimeout> | undefined;
    const later = (ms: number) => {
      timer = setTimeout(() => void ask(), ms);
    };
    const ask = async (): Promise<void> => {
      if (stopped) return;
      if (document.visibilityState !== "visible") return later(2000);
      try {
        const r = await fetch(`${url}?after=${held.current.length}`, { cache: "no-store", credentials: "same-origin", headers: { Accept: "application/json" } });
        if (stopped) return;
        if (r.status === 401 || r.status === 403 || r.status === 404) return; // not for this person, or not here: the page's own read goes on
        if (!r.ok) throw new Error("status");
        const a = parseLinesAnswer(await r.json());
        if (!a) throw new Error("shape");
        if (stopped) return;
        failures = 0;
        held.current = applyLines(held.current, a);
        setLines(held.current.slice());
        if (a.ended) {
          done.current = true;
          reread.current();
          return;
        }
        if (!a.live && !live && ++giveUp > 15) {
          reread.current();
          return;
        }
        later(nextDelayMs(0));
      } catch {
        if (stopped) return;
        failures += 1;
        later(nextDelayMs(failures));
      }
    };
    later(2000);
    return () => {
      stopped = true;
      if (timer) clearTimeout(timer);
    };
  }, [enabled, url, live]);
  return lines;
}
