"use client";

import * as React from "react";

import type { SearchDirection, SearchHit, SearchPage, SearchWho } from "@/lib/api/call-search";
import { markWords } from "@/lib/calls/search-marks";

import { alertBox, btnMain, btnQuiet, fieldHelp, fieldInput, fieldLabel, link, surface } from "../ui";
import { makeT, type Words } from "../words";

export type SearchAction = (input: { q: string; who: SearchWho; direction: SearchDirection; offset: number }) => Promise<{ ok: true; page: SearchPage } | { ok: false; error: string }>;

const WHO: readonly SearchWho[] = ["any", "caller"];
const DIRECTION: readonly SearchDirection[] = ["any", "inbound", "outbound"];

const Marked = ({ text, q }: { text: string; q: string }) => (
  <>
    {markWords(text, q).map((p, i) => (p.hit ? <mark key={i} className="rounded bg-brand-soft px-0.5 font-semibold text-ink">{p.text}</mark> : <React.Fragment key={i}>{p.text}</React.Fragment>))}
  </>
);

/**
 * "Search inside calls" (Owner and Admin; C1's POST /calls/search): the words a person said on calls. The words live only in this component's state and travel only in the action's body: never an address, a cookie or storage, and they are gone when the
 * page is left. The honest line comes first. Results: one card per call, newest first, up to three matching lines with the searched words marked and the English under a non-English line, "and N more lines", a link that opens the call. Paging by
 * `hasMore`; `limited` says the search stopped at the newest calls. A read: every failure says nothing was changed.
 */
export function CallSearch({ words, lang, base, search, keptHref }: { words: Words; lang: string; base: string; search: SearchAction; keptHref: string }) {
  const t = makeT(words);
  const [q, setQ] = React.useState("");
  const [who, setWho] = React.useState<SearchWho>("any");
  const [direction, setDirection] = React.useState<SearchDirection>("any");
  // what was asked for the results on screen (the next page asks the same, whatever was typed since)
  const [asked, setAsked] = React.useState<{ q: string; who: SearchWho; direction: SearchDirection } | null>(null);
  const [items, setItems] = React.useState<SearchHit[]>([]);
  const [more, setMore] = React.useState<{ next: number } | null>(null);
  const [limited, setLimited] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [busy, startBusy] = React.useTransition();
  const run = (criteria: { q: string; who: SearchWho; direction: SearchDirection }, offset: number) => {
    setError(null);
    startBusy(async () => {
      const out = await search({ ...criteria, offset }).catch(() => ({ ok: false as const, error: "net" }));
      if (!out.ok) {
        setError(out.error);
        return;
      }
      setAsked(criteria);
      setItems((old) => (offset === 0 ? out.page.items : [...old, ...out.page.items]));
      setMore(out.page.hasMore && out.page.nextOffset !== null ? { next: out.page.nextOffset } : null);
      setLimited(out.page.limited);
    });
  };
  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (busy) return;
    const clean = q.trim().replace(/\s+/g, " ");
    if ([...clean].length < 2) return setError("short");
    if ([...clean].length > 80 || clean.split(" ").length > 6) return setError("long");
    run({ q: clean, who, direction }, 0);
  };
  const when = (iso: string) => new Intl.DateTimeFormat(`${lang}-IN`, { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }).format(new Date(iso));
  const lengthOf = (s: number) => (s < 60 ? t("cs.len.s", { n: String(s) }) : t("cs.len.m", { m: String(Math.floor(s / 60)), s: String(s % 60) }));
  const langName = (code: string) => {
    try {
      return new Intl.DisplayNames([lang], { type: "language" }).of(code) ?? code;
    } catch {
      return code;
    }
  };
  return (
    <div className="flex flex-col gap-4" data-part="call-search">
      <section className={`${surface} flex flex-col gap-3`}>
        <p className="m-0 text-[15px] font-medium text-ink" data-part="cs-honest">{t("cs.honest")}</p>
        <p className={`${fieldHelp} m-0`}>
          {t("cs.note")}{" "}
          <a href={keptHref} className={`${link} !min-h-0`}>{t("cs.kept")}</a>
        </p>
        <form onSubmit={submit} className="flex flex-col gap-3" role="search" noValidate>
          <label htmlFor="cs-q" className={fieldLabel}>{t("cs.q")}</label>
          <input id="cs-q" type="search" value={q} maxLength={80} autoComplete="off" onChange={(e) => (setQ(e.target.value), setError(null))} placeholder={t("cs.q.hint")} className={fieldInput} />
          <fieldset className="m-0 flex min-w-0 flex-wrap items-center gap-x-4 gap-y-1 border-0 p-0">
            <legend className="mb-1 p-0 text-sm font-semibold text-ink">{t("cs.who")}</legend>
            {WHO.map((w) => (
              <label key={w} className="inline-flex min-h-11 items-center gap-2 text-[15px]">
                <input type="radio" name="cs-who" value={w} checked={who === w} onChange={() => setWho(w)} className="size-4" />
                {t(`cs.who.${w}`)}
              </label>
            ))}
          </fieldset>
          <fieldset className="m-0 flex min-w-0 flex-wrap items-center gap-x-4 gap-y-1 border-0 p-0">
            <legend className="mb-1 p-0 text-sm font-semibold text-ink">{t("cs.dir")}</legend>
            {DIRECTION.map((d) => (
              <label key={d} className="inline-flex min-h-11 items-center gap-2 text-[15px]">
                <input type="radio" name="cs-dir" value={d} checked={direction === d} onChange={() => setDirection(d)} className="size-4" />
                {t(`cs.dir.${d}`)}
              </label>
            ))}
          </fieldset>
          <div>
            <button type="submit" disabled={busy} className={btnMain}>
              {busy ? t("cs.busy") : t("cs.go")}
            </button>
          </div>
        </form>
        {error ? (
          <p role="alert" data-part="cs-error" className={`${alertBox} m-0`}>
            {t(words[`cs.err.${error}`] ? `cs.err.${error}` : "cs.err.net")}
          </p>
        ) : null}
      </section>
      {asked && !error && items.length === 0 && !busy ? (
        <p role="status" data-part="cs-empty" className="m-0 text-[15px] text-muted">{t("cs.empty")}</p>
      ) : null}
      {items.length > 0 ? (
        <ul className="m-0 flex list-none flex-col gap-3 p-0" aria-label={t("cs.results")} data-part="cs-results">
          {items.map((hit) => (
            <li key={hit.callId} className={`${surface} flex flex-col gap-2`}>
              <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                <p className="m-0 text-[16px] font-semibold text-ink">{hit.contactName ?? t("cs.caller")}</p>
                <p className="m-0 text-sm text-muted">
                  {[when(hit.createdAt), hit.direction ? t(`cs.dir.${hit.direction}`) : null, hit.durationS !== null ? lengthOf(hit.durationS) : null, hit.language ? langName(hit.language) : null].filter(Boolean).join(" · ")}
                </p>
              </div>
              <ul className="m-0 flex list-none flex-col gap-2 p-0">
                {hit.matches.map((m) => (
                  <li key={m.i} className="text-[15px] text-ink">
                    <span className="font-semibold">{t(`cs.line.${m.who}`)}: </span>
                    <Marked text={m.text} q={asked?.q ?? ""} />
                    {m.textEn && m.textEn !== m.text ? (
                      <span className="mt-0.5 block text-sm text-muted">
                        <Marked text={m.textEn} q={asked?.q ?? ""} />
                      </span>
                    ) : null}
                  </li>
                ))}
              </ul>
              {hit.moreMatches > 0 ? <p className="m-0 text-sm text-muted">{hit.moreMatches === 1 ? t("cs.more_line") : t("cs.more_lines", { n: String(hit.moreMatches) })}</p> : null}
              <a href={`${base}/calls/${hit.callId}`} className={`${link} !min-h-11`}>{t("cs.open_call")}</a>
            </li>
          ))}
        </ul>
      ) : null}
      {limited && items.length > 0 ? <p data-part="cs-limited" className={`${fieldHelp} m-0`}>{t("cs.limited")}</p> : null}
      {more && asked ? (
        <div>
          <button type="button" disabled={busy} onClick={() => run(asked, more.next)} className={btnQuiet} data-part="cs-more">
            {busy ? t("cs.busy") : t("cs.more")}
          </button>
        </div>
      ) : null}
    </div>
  );
}
