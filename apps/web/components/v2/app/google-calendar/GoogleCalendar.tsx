"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import type { CalError, CalReply } from "@/app/app/tenants/[tenantId]/integrations/google-calendar/actions";
import { googleUrl, type CalendarStatus, type CalResult } from "@/lib/api/google-calendar";

import { SignInDone } from "../connect/SignInDone";
import { SignInStatus } from "../connect/SignInStatus";
import { useSignInTab } from "../connect/sign-in-tab";
import { alertBox, btnMain, btnQuiet, fieldHelp, noteBox, okBox } from "../ui";
import { makeT, type Words } from "../words";

export type CalendarActions = {
  connect: () => Promise<CalReply>;
  save: (s: { writeEvents: boolean; blockBusy: boolean }) => Promise<CalReply>;
  sync: () => Promise<CalReply>;
  disconnect: () => Promise<CalReply>;
};

/**
 * Google Calendar (C1's google-calendar.md): where it stands, the two switches (write our appointments; stop customers booking busy times), Sync now, Disconnect. Connect sends the browser to Google (a full-page navigation to an address checked to be
 * Google's own sign-in); the return says how it went in one sentence. Nothing here ever holds a token. `actions` is absent for the others and in the mock: everything is shown and nothing changes.
 */
export function GoogleCalendar({ words, status: initial, result, isOwner, actions, lang }: { words: Words; status: CalendarStatus; result: CalResult | null; isOwner: boolean; actions?: CalendarActions; lang: string }) {
  const t = makeT(words);
  const router = useRouter();
  const [status, setStatus] = useState(initial);
  const [error, setError] = useState<CalError | null>(null);
  const [said, setSaid] = useState<string | null>(null);
  const [sure, setSure] = useState(false);
  const [busy, go] = useTransition();
  const signIn = useSignInTab({ tool: "google_calendar", onChange: () => router.refresh(), connected: status.status === "connected" });
  const can = isOwner && actions !== undefined && !busy;
  const run = (fn: () => Promise<CalReply>, ok: string | null, after?: (r: Extract<CalReply, { ok: true }>) => void) =>
    go(async () => {
      setSaid(null);
      const r = await fn().catch((): CalReply => ({ ok: false, error: "down" }));
      if (!r.ok) return setError(r.error);
      setError(null);
      if (r.status) setStatus(r.status);
      if (ok) setSaid(ok);
      after?.(r);
      router.refresh();
    });
  const when = status.lastSyncedAt ? new Intl.DateTimeFormat(`${lang}-IN`, { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }).format(new Date(status.lastSyncedAt)) : null;
  const connected = status.status !== "not_connected";
  // Connect: Google's sign-in opens in a NEW TAB (a blank one is opened inside the click; see connect/sign-in-tab.ts), only ever at Google's own sign-in address; this tab waits and turns Connected by itself
  const onConnect = () => {
    if (!actions) return;
    setSaid(null);
    setError(null);
    void signIn
      .begin(async () => {
        const r = await actions.connect().catch((): CalReply => ({ ok: false, error: "down" }));
        if (!r.ok) return { ok: false as const, error: r.error };
        const url = googleUrl(r.url ?? null);
        return url ? { ok: true as const, url } : { ok: false as const, error: "down" };
      })
      .then((r) => {
        if (!r.ok) setError(r.error as CalError);
      });
  };
  return (
    <div className="flex flex-col gap-4">
      {result && result !== "invalid" ? (
        <p role="status" data-part="gcal-result" data-result={result} className={result === "connected" ? okBox : noteBox}>
          {t(`gcal.res.${result}`)}
          <SignInDone tool="google_calendar" ok={result === "connected"} word={result} words={words} />
        </p>
      ) : null}
      {!status.configured ? (
        <p data-part="gcal-not-configured" className={noteBox}>
          {t("gcal.not_configured")}
        </p>
      ) : (
        <section data-part="gcal-status" data-status={status.status} className="flex flex-col gap-3 rounded-xl border border-line bg-surface p-4">
          <h2 className="m-0 flex flex-wrap items-baseline gap-3 text-lg font-semibold">
            {t("gcal.calendar")}
            <span className="rounded-md border border-line bg-surface-2 px-2.5 py-0.5 text-sm font-semibold">{t(`gcal.status.${status.status}`)}</span>
          </h2>
          {status.googleEmail ? <p className="m-0 text-base" dir="ltr">{status.googleEmail}</p> : null}
          {status.lastError ? <p data-part="gcal-last-error" className="m-0 text-sm text-amber-text">{t(`gcal.last.${status.lastError}`)}</p> : null}
          {status.status === "needs_reconnect" ? <p className="m-0 text-base font-semibold">{t("gcal.needs_reconnect")}</p> : null}
          {connected ? <p data-part="gcal-synced" className="m-0 text-sm text-muted">{when ? t("gcal.synced", { when }) : t("gcal.synced.never")}</p> : null}

          {connected ? (
            <fieldset className="m-0 flex flex-col gap-1 border-0 p-0" disabled={!can}>
              <legend className="sr-only">{t("gcal.switches")}</legend>
              {(["writeEvents", "blockBusy"] as const).map((k) => (
                <label key={k} className="flex min-h-11 items-start gap-3 text-base">
                  <input type="checkbox" checked={status[k]} onChange={(e) => actions && run(() => actions.save({ writeEvents: k === "writeEvents" ? e.target.checked : status.writeEvents, blockBusy: k === "blockBusy" ? e.target.checked : status.blockBusy }), t("gcal.saved"))} className="mt-1 size-5" />
                  <span>
                    {t(`gcal.sw.${k}`)}
                    <span className={`${fieldHelp} block`}>{t(`gcal.sw.${k}.help`)}</span>
                  </span>
                </label>
              ))}
            </fieldset>
          ) : null}
          <p className={fieldHelp}>{t("gcal.scopes")}</p>

          {isOwner ? <SignInStatus phase={signIn.phase} tool="Google Calendar" words={words} onCancel={signIn.cancel} tabGone={signIn.tabGone} /> : null}
          {isOwner ? (
            <div className="flex flex-wrap gap-3">
              <button type="button" className={btnMain} disabled={!can || signIn.phase.kind === "waiting"} onClick={onConnect}>
                {status.status === "needs_reconnect" ? t("gcal.connect.again") : connected ? t("gcal.connect.other") : t("gcal.connect")}
              </button>
              {connected ? (
                <button type="button" className={btnQuiet} disabled={!can} onClick={() => actions && run(actions.sync, t("gcal.sync.asked"))}>
                  {t("gcal.sync")}
                </button>
              ) : null}
            </div>
          ) : connected && actions ? (
            <div>
              <button type="button" className={btnQuiet} disabled={busy} onClick={() => run(actions.sync, t("gcal.sync.asked"))}>
                {t("gcal.sync")}
              </button>
            </div>
          ) : !isOwner ? (
            <p className={fieldHelp}>{t("gcal.owner")}</p>
          ) : null}

          {isOwner && connected ? (
            <div data-part="gcal-remove" className="flex flex-col gap-2 border-t border-line pt-3">
              <p className={fieldHelp}>{t("gcal.remove.help")}</p>
              {sure ? (
                <div className="flex flex-wrap gap-3">
                  <button type="button" className={btnMain} disabled={!can} onClick={() => actions && run(actions.disconnect, t("gcal.removed"), () => setSure(false))}>
                    {t("gcal.remove.yes")}
                  </button>
                  <button type="button" className={btnQuiet} onClick={() => setSure(false)}>
                    {t("gcal.remove.no")}
                  </button>
                </div>
              ) : (
                <button type="button" className={`${btnQuiet} self-start`} disabled={!can} onClick={() => setSure(true)}>
                  {t("gcal.remove")}
                </button>
              )}
            </div>
          ) : null}
        </section>
      )}
      {said ? <p role="status" className={okBox}>{said}</p> : null}
      {error ? <p role="alert" data-part="gcal-error" className={alertBox}>{t(`gcal.err.${error}`)}</p> : null}
    </div>
  );
}
