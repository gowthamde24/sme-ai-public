"use client";

import * as React from "react";

import type { IgnoredNumber, NumberUse as Use } from "@/lib/api/whatsapp";

import { makeT, type Words } from "../words";

type Fail = { ok: false; error: string };
const b1 = "inline-flex min-h-11 items-center justify-center rounded-xl bg-brand px-3.5 text-[14px] font-bold text-on-brand disabled:opacity-60";
const b2 = "inline-flex min-h-11 items-center justify-center rounded-xl border border-line bg-surface px-3.5 text-[14px] font-semibold text-ink hover:bg-surface-2 disabled:opacity-60";
const day = (iso: string) => {
  const at = Date.parse(iso);
  return Number.isNaN(at) ? "" : new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short" }).format(new Date(at));
};

/**
 * "Do you also use this number for private chats?" (C1 #1719; owner's decision, 23 Dec 2026): asked ONCE on the WhatsApp page while it is not answered; after that one line says the answer, with Change. "Also for family and friends" makes every
 * NEW chat ask "Is this a customer?"; "Only for my business" never asks. A change affects new chats only. Owner and Admin.
 */
export function NumberUseCard({ words, initial, set }: { words: Words; initial: Use | null; set: (use: Use) => Promise<{ ok: true; use: Use } | Fail> }) {
  const t = makeT(words);
  const [use, setUse] = React.useState<Use | null>(initial);
  const [asking, setAsking] = React.useState(initial === null);
  const [busy, setBusy] = React.useState(false);
  // a lost answer may have been saved: never "nothing was changed" then (review of #1733)
  const [problem, setProblem] = React.useState<"unknown" | "refused" | "mfa" | "forbidden" | null>(null);
  async function pick(u: Use) {
    setBusy(true);
    setProblem(null);
    const r = await set(u).catch((): Fail => ({ ok: false, error: "unknown" }));
    setBusy(false);
    if (!r.ok) return setProblem(r.error === "unknown" ? "unknown" : r.error === "mfa" ? "mfa" : r.error === "forbidden" ? "forbidden" : "refused");
    setUse(r.use);
    setAsking(false);
  }
  return (
    <section aria-labelledby="nu-q" data-part="number-use" className="flex flex-col gap-2 rounded-xl border border-line bg-surface p-4">
      {asking ? (
        <>
          <h2 id="nu-q" className="m-0 text-base font-bold text-ink">
            {t("nu.q")}
          </h2>
          <p className="m-0 text-sm text-muted">{t("nu.sub")}</p>
          <div className="flex flex-wrap gap-2">
            <button type="button" disabled={busy} onClick={() => void pick("business_only")} className={use === "business_only" ? b1 : b2} data-use="business_only">
              {t("nu.business")}
            </button>
            <button type="button" disabled={busy} onClick={() => void pick("shared")} className={use === "shared" ? b1 : b2} data-use="shared">
              {t("nu.shared")}
            </button>
          </div>
          {use !== null ? <p className="m-0 text-xs text-muted">{t("nu.note")}</p> : null}
        </>
      ) : (
        <p id="nu-q" className="m-0 flex flex-wrap items-center gap-x-2 text-sm text-ink">
          {t(`nu.now.${use}`)}
          <button type="button" onClick={() => setAsking(true)} className="inline-flex min-h-11 items-center font-semibold text-brand-text underline underline-offset-4" data-act="number-use-change">
            {t("nu.change")}
          </button>
        </p>
      )}
      {problem ? (
        <p role="alert" className="m-0 text-sm font-medium text-red-text">
          {t(problem === "unknown" ? "nc.unknown" : problem === "mfa" ? "today.err.mfa" : problem === "forbidden" ? "nu.forbidden" : "nc.err")}
        </p>
      ) : null}
    </section>
  );
}

/** The numbers the Owner marked "Not a customer": the last three digits and the day only (never a name), each with Undo. Not drawn when there are none. */
export function IgnoredNumbers({ words, items, undo }: { words: Words; items: readonly IgnoredNumber[] | null; undo: (id: string) => Promise<{ ok: true; canSend: boolean } | Fail> }) {
  const t = makeT(words);
  const [left, setLeft] = React.useState(items ?? []);
  const [busy, setBusy] = React.useState<string | null>(null);
  const [asking, setAsking] = React.useState<string | null>(null); // Undo asks once more (review of #1733)
  const [said, setSaid] = React.useState<{ ok: boolean; text: string } | null>(null);
  // the list could not be read: said in one line, never missing without a word (review of #1733)
  if (items === null)
    return (
      <p role="note" data-part="ignored-unread" className="m-0 text-sm text-muted">
        {t("ig.unread")}
      </p>
    );
  if (left.length === 0 && !said) return null; // the result of the last Undo stays visible
  async function back(id: string) {
    setAsking(null);
    setBusy(id);
    setSaid(null);
    const r = await undo(id).catch((): Fail => ({ ok: false, error: "unknown" }));
    setBusy(null);
    if (!r.ok) {
      if (r.error === "gone") {
        setLeft((l) => l.filter((x) => x.id !== id)); // already not ignored any more: the row goes
        return setSaid({ ok: true, text: t("ig.gone") });
      }
      return setSaid({ ok: false, text: t(r.error === "unknown" ? "nc.unknown" : r.error === "mfa" ? "today.err.mfa" : r.error === "forbidden" ? "nc.forbidden" : "nc.err") });
    }
    setLeft((l) => l.filter((x) => x.id !== id));
    setSaid({ ok: true, text: t(r.canSend ? "ig.undone" : "ig.undone.nosend") });
  }
  return (
    <section aria-labelledby="ig-h" data-part="ignored-numbers" className="flex flex-col gap-2 rounded-xl border border-line bg-surface p-4">
      <h2 id="ig-h" className="m-0 text-base font-bold text-ink">
        {t("ig.title")}
      </h2>
      <ul className="m-0 flex list-none flex-col gap-1 p-0">
        {left.map((x) => (
          <li key={x.id} className="flex flex-wrap items-center justify-between gap-2 text-sm text-ink">
            <span>{t("ig.row", { last3: x.last3, day: day(x.createdAt) })}</span>
            {asking === x.id ? (
              <span className="flex flex-wrap gap-2">
                <button type="button" disabled={busy !== null} onClick={() => void back(x.id)} className={b1} data-act="ignored-undo-yes">
                  {busy === x.id ? t("dta.btn.working") : t("ig.undo.yes")}
                </button>
                <button type="button" disabled={busy !== null} onClick={() => setAsking(null)} className={b2}>
                  {t("nc.confirm.cancel")}
                </button>
              </span>
            ) : (
              <button type="button" disabled={busy !== null} onClick={() => setAsking(x.id)} aria-label={t("ig.undo.label", { last3: x.last3 })} className={b2} data-act="ignored-undo">
                {t("ig.undo")}
              </button>
            )}
          </li>
        ))}
      </ul>
      {said ? (
        <p role={said.ok ? "status" : "alert"} className={`m-0 text-sm font-medium ${said.ok ? "text-green-text" : "text-red-text"}`}>
          {said.text}
        </p>
      ) : null}
    </section>
  );
}
