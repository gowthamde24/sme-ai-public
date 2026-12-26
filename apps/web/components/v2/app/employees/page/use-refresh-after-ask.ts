"use client";

import { useRouter } from "next/navigation";
import * as React from "react";

import { WORK_DONE_EVENT } from "@/lib/assistant-work/done-event";

import { useStoredAsk } from "../../today/ask/ask-store";

/**
 * A page that shows what the assistant can change reads itself again when the assistant has changed something: after the card's button or Undo (WORK_DONE_EVENT), and after every finished answer, because a yes that was typed or SPOKEN
 * is carried out by the API itself and presses no button (25 Dec 2026: the page then went on showing the old value).
 */
export function useRefreshAfterAsk(): void {
  const router = useRouter();
  const ask = useStoredAsk();
  React.useEffect(() => {
    const again = () => router.refresh();
    window.addEventListener(WORK_DONE_EVENT, again);
    return () => window.removeEventListener(WORK_DONE_EVENT, again);
  }, [router]);
  // typed answers count in `finished`, spoken ones join `earlier`; a plan's state changes when a spoken yes went through
  const mark = ask ? `${ask.finished}:${ask.earlier.length}:${ask.plan?.status ?? ""}` : null;
  const last = React.useRef<string | null>(null);
  React.useEffect(() => {
    if (mark === null) return;
    if (last.current !== null && last.current !== mark) router.refresh();
    last.current = mark;
  }, [mark, router]);
}
