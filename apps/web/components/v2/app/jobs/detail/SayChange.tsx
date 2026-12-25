"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { WORK_DONE_EVENT } from "@/lib/assistant-work/done-event";

import { ASK_EVENT } from "../../today/ask/ask-event";
import { useStoredAsk } from "../../today/ask/ask-store";
import type { Say } from "../../words";
import { jobBtnQuiet } from "./types";

/**
 * "Change by saying it" (owner, 25 Dec 2026): opens the assistant (the round button) on this page with "Change what it says on calls: " already written; the person adds the sentence and the assistant shows the old and the new one before it saves.
 * Not drawn where there is no assistant to ask (it is off, or its code has not arrived yet). What somebody was already typing there stays. The words of `jobs.page.say_prefill` are known to the API (app/assistant_work/router.py `_CALL_GREETING`): change both together.
 */
export function SayChange({ t }: { t: Say }) {
  const ask = useStoredAsk();
  const router = useRouter();
  useEffect(() => {
    const again = () => router.refresh(); // the assistant saved or undid something: the page shows the sentence that is saved now
    window.addEventListener(WORK_DONE_EVENT, again);
    return () => window.removeEventListener(WORK_DONE_EVENT, again);
  }, [router]);
  if (!ask?.live) return null;
  return (
    <button
      type="button"
      data-part="says-say"
      onClick={() => {
        if (!ask.text.trim()) ask.setText(`${t("jobs.page.say_prefill")} `);
        window.dispatchEvent(new Event(ASK_EVENT));
      }}
      className={jobBtnQuiet}
    >
      {t("jobs.page.says_change")}
    </button>
  );
}
