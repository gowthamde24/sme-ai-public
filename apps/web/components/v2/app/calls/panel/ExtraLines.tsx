"use client";

import { ChevronDown } from "lucide-react";
import { useRouter } from "next/navigation";
import * as React from "react";

import type { ExtraLine, ExtraLines as Overview, LineActions, LineMove } from "@/lib/extra-lines/types";

import { btnMain, btnQuiet, inlineLink } from "../../ui";
import { makeT, type Say, type Words } from "../../words";
import { quietButton } from "@/components/v2/quiet-button";

/**
 * "Add a line" on the Calls at once card (owner, 26 Nov 2026; EXTRA_LINES; docs/contracts/extra-lines.md). Owner only. The price is plain text first ("₹199 a month for each extra line. Taken from your credits."), then
 * one confirm button; no sentence with blanks, no card around it (a hairline and a little room). A refusal is one plain sentence under the button; with too few credits it has a link to add credits. The lines the Owner
 * already bought are open rows (hairlines) with what happens next ("Renews on 12 Dec", "Ends on 12 Dec. Works until then.", "Not paid yet…") and one quiet button: Cancel this line, or Keep this line. Nothing is
 * charged by the screen: the server decides, the screen explains.
 */
const ERR: Record<string, string> = { invalid: "ln.err.down", forbidden: "ln.err.forbidden", step_up: "ln.err.stepup", down: "ln.err.down", unavailable: "ln.err.unavailable", not_enough_credits: "ln.err.not_enough_credits", at_limit: "ln.err.at_limit", server_full: "ln.err.server_full", lines_coming: "ln.err.lines_coming", lines_later: "ln.err.lines_later", no_number: "ln.err.no_number", paused: "ln.err.paused", not_found: "ln.err.not_found", not_added: "ln.err.not_added" };

/** One press = one key (the server keeps it: the same key twice is the same line). */
const newKey = (): string => (typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : `k${Date.now()}${Math.random().toString(36).slice(2, 10)}`).replace(/[^A-Za-z0-9_-]/g, "").slice(0, 64).padEnd(8, "0");

function day(iso: string, locale: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "" : new Intl.DateTimeFormat(locale, { day: "numeric", month: "short", timeZone: "Asia/Kolkata" }).format(d);
}

function Row({ n, line, price, locale, t, busy, onCancel, onKeep }: { n: number; line: ExtraLine; price: number; locale: string; t: Say; busy: boolean; onCancel: () => void; onKeep: () => void }) {
  const until = day(line.paidUntil, locale);
  const keeps = line.cancelAtEnd && line.status !== "paused";
  const grace = line.graceUntil ? day(line.graceUntil, locale) : until;
  const note = line.status === "paused" ? t("ln.row.paused", { price }) : line.status === "grace" ? t("ln.row.grace", { date: grace }) : !line.working ? t("ln.row.getting") : line.cancelAtEnd ? t("ln.row.ends", { date: until }) : t("ln.row.renews", { date: until });
  return (
    <li data-line-row={line.id} data-status={line.status} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 border-b border-line py-2.5 first:border-t">
      <span className="min-w-0 text-[15px] text-ink">
        <b className="font-semibold">{t("ln.row.name", { n })}</b>
        <small className="block text-sm text-muted">{note}</small>
      </span>
      {/* a paused line can be cancelled too: it would start again, and be paid, with the next credits; the server ends it at once (money review, 24 Dec 2026) */}
      {line.status === "ended" ? null : (
        <button type="button" disabled={busy} onClick={keeps ? onKeep : onCancel} className={`${quietButton} disabled:opacity-60`}>
          {keeps ? t("ln.row.keep") : t("ln.row.cancel")}
        </button>
      )}
    </li>
  );
}

/** How often and how long a line that is being added is read again (planner, 24 Dec 2026). */
export const ADDING_EVERY_MS = 20_000;
export const ADDING_WATCH_MS = 5 * 60_000;

export function ExtraLines({ words, overview, actions, creditsHref, locale = "en-IN", test = false }: { words: Words; overview: Overview; actions: LineActions; creditsHref: string; locale?: string; test?: boolean }) {
  const t = makeT(words);
  const router = useRouter();
  const [open, setOpen] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [fail, setFail] = React.useState<string | null>(null);
  const [done, setDone] = React.useState(false);
  const key = React.useRef<string | null>(null);
  // "Being added" turns into a working line by itself (planner, 24 Dec 2026): while a line is being added the page is read again every 20 s, for at most 5 minutes; nothing else polls
  const adding = overview.extra.some((l) => !l.working && l.status !== "paused" && l.status !== "ended" && l.status !== "grace");
  React.useEffect(() => {
    if (!adding) return;
    const started = Date.now();
    const id = setInterval(() => {
      if (Date.now() - started > ADDING_WATCH_MS) return clearInterval(id);
      router.refresh();
    }, ADDING_EVERY_MS);
    return () => clearInterval(id);
  }, [adding, router]);

  const run = async (move: LineMove, added: boolean) => {
    setBusy(true);
    setFail(null);
    setDone(false);
    const r = await move();
    setBusy(false);
    if (!r.ok) {
      setFail(r.error === "unavailable" && r.reason ? r.reason : r.error);
      // the key is KEPT until a 201 (C1, review M3): a refused press stores nothing and a slow first press may still go through, so a retry must be the same press.
      // Only `not_added` (that press's line failed and was refunded) drops it: the next press is a fresh purchase (planner + C1 #1736)
      // a clear answer that nothing was bought may start fresh: not_added (refunded) or not_enough_credits; a slow or unclear one ("down", "unavailable") keeps the key, also across closing and reopening the card
      if (added && (r.reason === "not_added" || r.reason === "not_enough_credits")) key.current = null;
      return;
    }
    if (added) {
      setOpen(false);
      setDone(true);
      key.current = null;
    }
    router.refresh();
  };
  const confirm = () => {
    key.current ??= newKey();   // the same press retried (a slow answer, a second tap) keeps its key: one line, one charge
    void run(() => actions.add(key.current as string), true);
  };

  return (
    <div data-part="extra-lines" className="mt-2">
      {overview.extra.length > 0 ? (
        <>
          {/* closed while every line simply renews; open by itself when one needs a look (being added, ending, not paid, paused) */}
          <details open={overview.extra.some((l) => l.status !== "active" || !l.working || l.cancelAtEnd) || undefined} className="group mt-3 border-t border-line pt-1">
          <summary className="flex min-h-11 cursor-pointer list-none items-center justify-between gap-3 text-[15px] font-semibold text-ink [&::-webkit-details-marker]:hidden">
            <h3 className="m-0 text-[15px] font-semibold">
              {t("ln.list.title")} ({overview.extra.length})
            </h3>
            <ChevronDown aria-hidden="true" className="size-4 shrink-0 text-muted transition-transform group-open:rotate-180 motion-reduce:transition-none" />
          </summary>
          <ul role="list" data-part="extra-list" className="m-0 list-none p-0">
            {overview.extra.map((line, i) => (
              <Row key={line.id} n={i + 1} line={line} price={overview.priceRupees} locale={locale} t={t} busy={busy} onCancel={() => void run(() => actions.cancel(line.id), false)} onKeep={() => void run(() => actions.keep(line.id), false)} />
            ))}
          </ul>
          </details>
        </>
      ) : null}
      {overview.canAdd && !open ? (
        // the one button for a line, the price in it before anyone presses it (owner, 27 Dec 2026)
        <button type="button" data-part="add-line" onClick={() => setOpen(true)} className={`${btnQuiet} mt-3 w-full text-center`}>
          {t("ln.add.button", { price: overview.priceRupees })}
        </button>
      ) : null}
      {/* one divider only (planner, 24 Dec 2026): a line under the list of extra lines already separates it; without a list the confirm draws its own */}
      {open ? (
        <div role="group" aria-labelledby="ln-add-h" data-part="add-line-confirm" className={overview.extra.length > 0 ? "mt-2 pt-1" : "mt-2 border-t border-line pt-3"}>
          <h3 id="ln-add-h" className="m-0 text-base font-semibold text-ink">
            {t("ln.add.title")}
          </h3>
          <p data-part="line-price" className="m-0 mt-1 text-[15px] text-ink">
            {t("ln.price", { price: overview.priceRupees })}
          </p>
          <p className="m-0 mt-1 text-[15px] text-muted">{t("ln.taken")}</p>
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <button type="button" disabled={busy} onClick={confirm} className={btnMain}>
              {t("ln.confirm")}
            </button>
            <button type="button" disabled={busy} onClick={() => setOpen(false)} className={btnQuiet}>
              {t("ln.later")}
            </button>
          </div>
        </div>
      ) : null}
      {!overview.canAdd && overview.total >= overview.cap && overview.cap > 0 ? (
        <p data-part="lines-limit" className="m-0 mt-2 text-[15px] text-muted">
          {t("ln.err.at_limit")}
        </p>
      ) : null}
      {overview.lastNotAdded && !fail && !busy ? (
        <p role="status" data-part="line-refunded" className="m-0 mt-2 text-[15px] font-medium text-ink">
          {t("ln.err.not_added")}
        </p>
      ) : null}
      {done && !overview.lastNotAdded ? (
        <p role="status" data-part="line-added" className="m-0 mt-2 text-[15px] font-medium text-ink">
          {t("ln.done")}
        </p>
      ) : null}
      {fail ? (
        <p role="alert" data-part="line-error" className="m-0 mt-2 text-[15px] font-medium text-red-text">
          {t((ERR[fail] ?? "ln.err.down") as "ln.err.down")}{" "}
          {fail === "not_enough_credits" ? (
            <a href={creditsHref} className={inlineLink}>
              {t("ln.credits")}
            </a>
          ) : null}
        </p>
      ) : null}
      {test ? <p className="m-0 mt-2 text-sm text-muted">{t("ln.test")}</p> : null}
    </div>
  );
}
