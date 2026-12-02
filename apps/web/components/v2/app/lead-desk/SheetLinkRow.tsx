"use client";

import * as React from "react";

import type { Failure, Out, SheetLink } from "@/lib/lead-desk/imports/types";

import { Pill } from "../parts";
import { btnMain, btnQuiet, mutedText } from "../ui";
import { makeT, type Words } from "../words";
import { FailureNote } from "./FailureNote";

const COOL_MS = 30_000; // C1: Sync now asked twice within 30 s for the same sheet is refused (429 sync_too_soon), so the button waits as long
const POLL_MS = 10_000;
const POLL_FOR_MS = 90_000; // the worker ticks every 60 s: the new report is on the link within about a minute

export type SheetLinkActions = {
  linkAct: (linkId: string, what: "sync" | "pause" | "resume") => Promise<Out<SheetLink>>;
  /** the linked sheets again (read after Sync now); absent = no polling, the report shows on the next load of the page */
  listLinks?: () => Promise<Out<SheetLink[]>>;
};

/**
 * One linked Google Sheet (owner, 2 Dec 2026): how often it is read ("every N minutes" as the server says, "every few minutes" when it does not), a PROMINENT Sync now that waits 30 s after a press and then asks for
 * the sheet again every 10 s for up to 90 s until it was read again, and what the last pass did in one line ("Checked just now: 3 added, 2 already in, 1 skipped") with "See why" for the rows that were not added
 * (the row number and the reason; never a cell). Pause / Resume are the quiet buttons. An error of a step is said here; a failure that may have saved something is the "could not confirm" sentence with Reload.
 */
export function SheetLinkRow({ words, link, actions, whenOf, onLink, watch = false, now = () => Date.now() }: { words: Words; link: SheetLink; actions: SheetLinkActions; whenOf: (iso: string) => string; onLink: (l: SheetLink) => void; /** a sheet just made: ask for it every 10 s (up to 90 s) until its first pass shows */ watch?: boolean; now?: () => number }) {
  const t = makeT(words);
  const [reading, setReading] = React.useState(watch && !link.report && !link.last_synced_at); // a sheet just made: reading until its first pass shows
  const [cool, setCool] = React.useState(false);
  const [note, setNote] = React.useState<string | null>(null);
  const [failure, setFailure] = React.useState<Failure | null>(null);
  const timers = React.useRef<{ poll?: ReturnType<typeof setInterval>; stop?: ReturnType<typeof setTimeout>; cool?: ReturnType<typeof setTimeout> }>({});
  const live = React.useRef(true);
  React.useEffect(() => {
    live.current = true;
    const mine = timers.current;
    return () => {
      live.current = false;
      clearInterval(mine.poll);
      clearTimeout(mine.stop);
      clearTimeout(mine.cool);
    };
  }, []);
  const stopPolling = () => {
    clearInterval(timers.current.poll);
    clearTimeout(timers.current.stop);
  };

  const syncNow = async () => {
    setFailure(null);
    setNote(null);
    setReading(true);
    const since = link.last_synced_at;
    let out: Out<SheetLink>;
    try {
      out = await actions.linkAct(link.id, "sync");
    } catch {
      out = { ok: false, error: "unconfirmed" };
    }
    if (!live.current) return;
    if (!out.ok) {
      setReading(false);
      if (out.error === "sync_too_soon") return setNote(t("li.err.sync_too_soon"));
      return setFailure(out);
    }
    onLink(out.data);
    setCool(true);
    timers.current.cool = setTimeout(() => live.current && setCool(false), COOL_MS);
    if (!actions.listLinks) {
      setReading(false);
      return setNote(t("li.link.queued"));
    }
    watchFor(since);
  };
  /** Ask for the sheets again every 10 s, for up to 90 s, until this one was read again (its last_synced_at is not what it was). */
  const watchFor = (since: string | null) => {
    const list = actions.listLinks;
    if (!list) return;
    stopPolling();
    timers.current.poll = setInterval(async () => {
      const got = await list().catch(() => null);
      if (!live.current || !got || !got.ok) return;
      const fresh = got.data.find((x) => x.id === link.id);
      if (fresh && fresh.last_synced_at !== since) {
        stopPolling();
        setReading(false);
        onLink(fresh);
      }
    }, POLL_MS);
    timers.current.stop = setTimeout(() => {
      if (!live.current) return;
      stopPolling();
      setReading(false);
      setNote(t("li.link.pending"));
    }, POLL_FOR_MS);
  };
  React.useEffect(() => {
    if (!watch || link.report || link.last_synced_at) return;
    watchFor(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [watch]);

  const act = async (what: "pause" | "resume") => {
    setFailure(null);
    setNote(null);
    let out: Out<SheetLink>;
    try {
      out = await actions.linkAct(link.id, what);
    } catch {
      out = { ok: false, error: "unconfirmed" };
    }
    if (!live.current) return;
    if (!out.ok) return setFailure(out);
    onLink(out.data);
  };

  const r = link.report ?? null;
  const justNow = link.last_synced_at !== null && now() - new Date(link.last_synced_at).getTime() < 120_000;
  const when = link.last_synced_at ? (justNow ? t("li.link.when.now") : whenOf(link.last_synced_at)) : "";
  const young = now() - new Date(link.created_at).getTime() < 5 * 60_000;
  return (
    <li className="rounded-xl border border-line p-3" data-link={link.id}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="m-0 font-semibold">{t("li.link.name", { when: whenOf(link.created_at) })}</p>
        <Pill tone={link.status === "active" ? "green" : link.status === "paused" ? "neutral" : "amber"}>{t(`li.link.status.${link.status}`)}</Pill>
      </div>
      <p className="mb-0 mt-1 text-sm text-muted" data-part="link-every">
        {typeof link.sync_every_min === "number" ? t("li.link.every", { n: link.sync_every_min }) : t("li.link.every.few")}
      </p>
      {reading ? (
        <p role="status" className="mb-0 mt-1 text-sm font-medium text-ink" data-part="link-reading">
          {t("li.link.reading")}
        </p>
      ) : r && link.last_synced_at ? (
        <div className="mt-1 text-sm" data-part="link-report">
          <p className="m-0 font-medium text-ink">{t("li.link.report", { when, added: r.added, already: r.merged + r.already_imported, skipped: r.skipped_total })}</p>
          {r.other_not_added > 0 ? <p className="m-0 text-muted">{t("li.link.report.other", { n: r.other_not_added })}</p> : null}
          {r.skipped_total > 0 || r.skipped.length > 0 ? (
            <details data-part="link-why" className="mt-1">
              <summary className="flex min-h-11 cursor-pointer items-center font-semibold text-brand-text">{t("li.link.why")}</summary>
              <ul className="m-0 flex list-none flex-col gap-0.5 p-0 text-muted">
                {r.skipped.map((s) => (
                  <li key={`${s.row}-${s.reason}`}>
                    {t(`li.skip.${s.reason}`, { row: s.row })}
                    {s.kept_by_email ? ` ${t("li.skip.kept")}` : ""}
                  </li>
                ))}
                {r.skipped_total > r.skipped.length ? <li>{t("li.skip.more", { n: r.skipped_total - r.skipped.length })}</li> : null}
              </ul>
            </details>
          ) : null}
        </div>
      ) : (
        <p className={`${mutedText} mb-0 mt-1 text-sm`}>{link.last_synced_at ? t("li.link.last", { when: whenOf(link.last_synced_at), n: link.last_row_count ?? 0 }) : young && link.status === "active" ? t("li.link.reading") : t("li.link.never")}</p>
      )}
      {link.last_error ? (
        <p role="alert" className="mb-0 mt-1 text-sm font-semibold text-amber-text">
          {t(`li.link.err.${link.last_error}`)}
        </p>
      ) : null}
      {note ? (
        <p role="status" className="mb-0 mt-1 text-sm" data-part="link-note">
          {note}
        </p>
      ) : null}
      {failure ? <FailureNote words={words} failure={failure} /> : null}
      <div className="mt-2 flex flex-wrap gap-2">
        <button type="button" data-part="sync-now" className={btnMain} disabled={reading || cool} onClick={() => void syncNow()}>
          {t("li.link.sync")}
        </button>
        {link.status === "paused" ? (
          <button type="button" className={btnQuiet} onClick={() => void act("resume")}>
            {t("li.link.resume")}
          </button>
        ) : (
          <button type="button" className={btnQuiet} onClick={() => void act("pause")}>
            {t("li.link.pause")}
          </button>
        )}
      </div>
    </li>
  );
}
