"use client";

import { useRouter } from "next/navigation";
import * as React from "react";

import { say, type TodayWords } from "../today/today-words";
import { errorLine } from "../visits/styles";

/** "Stop this message" (31 Dec 2026): for a message that is planned or going out. It asks once, in plain words, and says what cannot be undone; nothing already sent is taken back. */
export function StopMessage({ words, campaignId, stop }: { words: TodayWords; campaignId: string; stop: (campaignId: string) => Promise<{ ok: true } | { ok: false; error: string }> }) {
  const router = useRouter();
  const t = (k: string) => say(words, k);
  const [asking, setAsking] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const yes = async () => {
    setBusy(true);
    setError(null);
    const out = await stop(campaignId).catch(() => ({ ok: false as const, error: t("today.err.generic") }));
    setBusy(false);
    if (out.ok) return router.refresh();
    setError(out.error);
  };
  return (
    <section aria-labelledby="mr-stop" data-part="stop" className="flex flex-col gap-2">
      <h2 id="mr-stop" className="font-display text-lg font-bold">{t("msf.stop.title")}</h2>
      {asking ? (
        <>
          <p className="m-0 text-base">{t("msf.stop.ask")}</p>
          <div className="flex flex-wrap gap-3">
            <button type="button" data-part="stop-yes" disabled={busy} onClick={() => void yes()} className="inline-flex min-h-11 items-center rounded-md border border-line px-4 text-base font-semibold">{t("msf.stop.yes")}</button>
            <button type="button" data-part="stop-no" disabled={busy} onClick={() => setAsking(false)} className="inline-flex min-h-11 items-center rounded-md border border-line px-4 text-base">{t("msf.stop.no")}</button>
          </div>
        </>
      ) : (
        <div><button type="button" data-part="stop-ask" onClick={() => setAsking(true)} className="inline-flex min-h-11 items-center rounded-md border border-line px-4 text-base font-semibold">{t("msf.stop.button")}</button></div>
      )}
      {error ? <p role="alert" className={errorLine}>{error}</p> : null}
    </section>
  );
}
