"use client";

import Link from "next/link";
import * as React from "react";

import { LAUNCH_LANGS } from "@/lib/launch-langs";
import { batchCaption, batchesOf, PER_MESSAGE, tryKey, withoutPrice, type Picked } from "@/lib/catalogue/select-send";

import { useKeepRecord } from "../contact/use-keep-record";
import { say, type TodayWords } from "../today/today-words";
import { errorLine, field, label, okLine, primary, secondary } from "../visits/styles";
import type { LeadChoice, ManyActions, SendOutcome } from "./catalogue-types";

type Lead = { leadId: string; label: string };
type WindowState = "open" | "closed" | "unknown" | null;
type Row = { outcome: SendOutcome } | null;

const MIN_QUERY = 2;
const leadLabel = (h: LeadChoice) => [h.customer ?? h.contactName ?? "", h.customer && h.contactName ? h.contactName : ""].filter(Boolean).join(" · ");

/**
 * "Send to a customer" for the items ticked under "Select" (planner, 28 Dec 2026, point 9): choose ONE customer (by name or the end of the number; people with an open WhatsApp chat first), see at once whether their chat is
 * still open (the 24 hours), tick "Add the price" (off; items with no price say so), see the messages, and send. More than four photos go as several messages in order. Each message has its own id, kept for this exact choice, so
 * pressing Send again after a failure sends only what did not go and nothing twice. It stops at the first message that fails and says which items did not go. The shop's rules decide each message as for any send.
 */
export function SendMany({ words, actions, picked, sendNow, outboxHref, onClose, onFinished }: { words: TodayWords; actions: ManyActions; picked: readonly Picked[]; sendNow: boolean; outboxHref: string; onClose: () => void; onFinished: () => void }) {
  const [lead, setLead] = React.useState<Lead | null>(null);
  const [win, setWin] = React.useState<WindowState>(null);
  const [query, setQuery] = React.useState("");
  const [hits, setHits] = React.useState<LeadChoice[] | null>(null);
  const [open, setOpen] = React.useState<ReadonlySet<string>>(new Set());
  const [problem, setProblem] = React.useState<string | null>(null);
  const [withPrice, setWithPrice] = React.useState(false);
  const [language, setLanguage] = React.useState("en");
  const [keep, setKeep] = useKeepRecord();
  const [busy, setBusy] = React.useState(false);
  const [rows, setRows] = React.useState<Row[]>([]);
  const [stoppedAt, setStoppedAt] = React.useState<number | null>(null);
  const asked = React.useRef(0);
  // the ids of the messages of THIS exact choice: a retry reuses them (the outbox replays a message it has), a changed choice starts new ones
  const attempt = React.useRef<{ key: string; ids: string[]; done: Row[] } | null>(null);

  const enough = query.trim().length >= MIN_QUERY;
  const hitsNow = enough ? hits : null;
  const problemNow = enough ? problem : null;
  const batches = batchesOf(picked);
  const lacking = withPrice ? withoutPrice(picked) : [];

  React.useEffect(() => {
    void actions.openChats().then((r) => setOpen(new Set(r.ids))).catch(() => null);
  }, [actions]);

  React.useEffect(() => {
    if (lead) return;
    const term = query.trim();
    const ticket = ++asked.current;
    if (term.length < MIN_QUERY) return; // (what is shown for a short search is worked out below, not set here)
    const timer = setTimeout(() => {
      actions
        .search(term)
        .catch(() => ({ ok: false as const, error: say(words, "catalogue.send.lead.error") }))
        .then((out) => {
          if (ticket !== asked.current) return;
          if (out.ok) {
            setHits([...out.items].sort((a, b) => Number(open.has(b.leadId)) - Number(open.has(a.leadId))));
            setProblem(null);
          } else {
            setHits(null);
            setProblem(out.error);
          }
        });
    }, 350);
    return () => clearTimeout(timer);
  }, [query, lead, actions, words, open]);

  function choose(h: LeadChoice) {
    setLead({ leadId: h.leadId, label: leadLabel(h) || h.city || "—" });
    setWin(null);
    setRows([]);
    setStoppedAt(null);
    // the 24 hours are said BEFORE anything else is chosen, not after the send
    void actions.windowOf(h.leadId).then((r) => setWin(r.state)).catch(() => setWin("unknown"));
  }

  const ready = lead !== null && win !== "closed" && !busy;

  async function send() {
    if (!ready || !lead) return;
    const key = tryKey(lead.leadId, language, withPrice, keep, picked);
    if (attempt.current?.key !== key) attempt.current = { key, ids: batches.map(() => crypto.randomUUID()), done: batches.map(() => null) };
    const run = attempt.current;
    setBusy(true);
    setStoppedAt(null);
    for (let i = 0; i < batches.length; i++) {
      if (run.done[i]?.outcome.ok) continue; // went before: never sent again
      let outcome: SendOutcome;
      try {
        outcome = await actions.send({ messageId: run.ids[i], itemId: batches[i][0].id, leadId: lead.leadId, photoIds: batches[i].map((p) => p.coverId), text: batchCaption(batches[i], withPrice), language, keepRecord: keep, ...(sendNow ? { sendNow: true } : {}) });
      } catch {
        outcome = { ok: false, error: say(words, "today.err.generic") };
      }
      run.done[i] = { outcome };
      setRows([...run.done]);
      if (!outcome.ok || outcome.state === "blocked") {
        setStoppedAt(i); // the next messages wait: the order of the items is kept
        break;
      }
    }
    setBusy(false);
  }

  const finished = rows.length === batches.length && rows.every((r) => r?.outcome.ok && r.outcome.state !== "blocked");
  const sentCount = rows.filter((r) => r?.outcome.ok && r.outcome.state !== "blocked").length;
  const notGone = stoppedAt === null ? [] : batches.slice(stoppedAt).flat();

  return (
    <div role="dialog" aria-modal="true" aria-labelledby="sendmany-h" data-part="send-many" className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-0 md:items-center md:p-6">
      <div className="flex max-h-dvh w-full max-w-2xl flex-col gap-4 overflow-y-auto rounded-t-2xl bg-surface p-4 md:max-h-[90dvh] md:rounded-2xl md:p-6">
        <div>
          <h2 id="sendmany-h" className="font-display text-2xl font-bold leading-tight">
            {say(words, "catalogue.sel.title")}
          </h2>
          <p className="mt-1 text-sm text-muted">{say(words, batches.length === 1 ? "catalogue.sel.plan.one" : "catalogue.sel.plan.many", { n: picked.length, m: batches.length, per: PER_MESSAGE })}</p>
        </div>

        <div data-part="lead">
          <p className={label}>{say(words, "catalogue.send.lead")}</p>
          {lead ? (
            <div className="flex flex-wrap items-center gap-3 rounded-xl bg-surface-2 p-3">
              <p className="min-w-0 flex-1 text-base font-semibold [overflow-wrap:anywhere]">{say(words, "catalogue.send.lead.chosen", { who: lead.label })}</p>
              <button type="button" disabled={busy} onClick={() => (setLead(null), setWin(null), setRows([]), setStoppedAt(null))} className={secondary}>
                {say(words, "catalogue.send.lead.change")}
              </button>
            </div>
          ) : (
            <>
              <label htmlFor="sendmany-find" className="sr-only">
                {say(words, "catalogue.send.lead.search")}
              </label>
              <input id="sendmany-find" type="search" value={query} maxLength={60} autoComplete="off" placeholder={say(words, "catalogue.send.lead.placeholder")} onChange={(e) => setQuery(e.target.value)} className={field} />
              <div aria-live="polite" className="mt-2">
                {problemNow ? <p className="text-sm text-muted">{problemNow}</p> : null}
                {hitsNow && hitsNow.length === 0 ? <p className="text-sm text-muted">{say(words, "catalogue.send.lead.none")}</p> : null}
              </div>
              {hitsNow && hitsNow.length > 0 ? (
                <ul className="mt-1 flex max-h-56 flex-col gap-1 overflow-y-auto" data-part="hits">
                  {hitsNow.map((h) => (
                    <li key={h.leadId}>
                      <button type="button" onClick={() => choose(h)} className="flex min-h-11 w-full flex-col items-start rounded-xl border border-line px-3 py-2 text-left hover:bg-surface-2">
                        <span className="text-base font-semibold [overflow-wrap:anywhere]">{leadLabel(h) || "—"}</span>
                        <span className="text-sm text-muted">
                          {[open.has(h.leadId) ? say(words, "catalogue.sel.chat.badge") : null, h.city, h.phoneLast4 ? say(words, "catalogue.send.lead.ends", { digits: h.phoneLast4 }) : null].filter(Boolean).join(" · ")}
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              ) : null}
            </>
          )}
          {lead && win ? (
            <p role={win === "closed" ? "alert" : "status"} data-part="window" data-window={win} className={`mt-2 text-sm ${win === "closed" ? "font-semibold text-red-text" : "text-muted"}`}>
              {say(words, `catalogue.sel.chat.${win}`)}
            </p>
          ) : null}
        </div>

        <div className="flex items-start gap-3 text-base">
          <input id="sendmany-price" type="checkbox" checked={withPrice} disabled={busy} onChange={(e) => setWithPrice(e.target.checked)} className="mt-2.5 size-6 shrink-0 accent-brand-text" />
          <div className="pt-2">
            <label htmlFor="sendmany-price" className="font-semibold">
              {say(words, "catalogue.sel.price")}
            </label>
            {lacking.length > 0 ? (
              <p data-part="no-price" className="mt-0.5 text-sm text-muted">
                {say(words, "catalogue.sel.price.missing", { names: lacking.map((p) => p.name).join(", ") })}
              </p>
            ) : null}
          </div>
        </div>

        <div className="max-w-xs">
          <label htmlFor="sendmany-lang" className={label}>
            {say(words, "contact.language")}
          </label>
          <select id="sendmany-lang" value={language} disabled={busy} onChange={(e) => setLanguage(e.target.value)} className={field}>
            {LAUNCH_LANGS.map((l) => (
              <option key={l} value={l}>
                {say(words, `today.lang.${l}`)}
              </option>
            ))}
          </select>
        </div>

        <div data-part="batches">
          <p className={label}>{say(words, "catalogue.send.preview")}</p>
          <ol className="m-0 flex list-none flex-col gap-2 p-0">
            {batches.map((b, i) => {
              const row = rows[i];
              return (
                <li key={i} data-batch={i + 1} data-state={row ? (row.outcome.ok ? row.outcome.state : "failed") : "waiting"} className="flex flex-col gap-1 rounded-xl border border-green-text bg-green-bg p-2">
                  <p className="m-0 text-sm font-semibold">{say(words, "catalogue.sel.batch", { n: i + 1, total: batches.length })}</p>
                  <div className="flex gap-1">
                    {b.map((p) => (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img key={p.id} src={p.thumb ?? ""} alt="" className="size-12 rounded-lg bg-surface-2 object-cover" />
                    ))}
                  </div>
                  <p className="m-0 whitespace-pre-wrap text-base [overflow-wrap:anywhere]">{batchCaption(b, withPrice)}</p>
                  {row ? (
                    row.outcome.ok ? (
                      <p className="m-0 text-sm text-ink">
                        {row.outcome.text}
                        {row.outcome.why ? ` ${row.outcome.why}` : ""}
                      </p>
                    ) : (
                      <p role="alert" className="m-0 text-sm font-semibold text-red-text">
                        {row.outcome.error}
                      </p>
                    )
                  ) : null}
                </li>
              );
            })}
          </ol>
        </div>

        {busy ? (
          <p role="status" className="m-0 text-sm text-muted" data-part="progress">
            {say(words, "catalogue.sel.progress", { done: sentCount, total: batches.length })}
          </p>
        ) : null}
        {notGone.length > 0 && !busy ? (
          <div role="alert" data-part="not-gone" className={`${errorLine} flex flex-col gap-1`}>
            <p>{say(words, "catalogue.sel.failed", { done: sentCount, total: batches.length })}</p>
            <p className="font-normal">{say(words, "catalogue.sel.failed.names", { names: notGone.map((p) => p.name).join(", ") })}</p>
          </div>
        ) : null}
        {finished && !busy ? (
          <div role="status" className={`${okLine} flex flex-col gap-1`} data-part="all-done">
            <p>{say(words, "catalogue.sel.done", { total: batches.length })}</p>
          </div>
        ) : null}

        <div className="flex flex-wrap gap-2">
          {finished ? (
            <>
              <Link href={outboxHref} className={secondary}>
                {say(words, "catalogue.send.outbox")}
              </Link>
              <button type="button" onClick={onFinished} className={primary}>
                {say(words, "catalogue.sel.finish")}
              </button>
            </>
          ) : (
            <>
              <button type="button" onClick={() => void send()} disabled={!ready} className={primary} data-part="sendmany-go">
                {busy ? say(words, "today.act.working") : stoppedAt !== null ? say(words, "catalogue.sel.retry") : say(words, "catalogue.sel.go")}
              </button>
              <button type="button" onClick={onClose} disabled={busy} className={secondary}>
                {say(words, "catalogue.sel.back")}
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
