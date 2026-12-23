"use client";

import { useRouter } from "next/navigation";
import * as React from "react";

import type { NotCustomerCheck, NotCustomerDone } from "@/lib/api/whatsapp";

import { dayTime } from "@/lib/chats/display";
import { makeT, type Words } from "../../words";

type Fail = { ok: false; error: "forbidden" | "has_business_records" | "no_number" | "down" };
export type CustomerActions = {
  yes: () => Promise<{ ok: true } | Fail>;
  /** null = this person may not press "Not a customer" (only the Owner may) */
  check: (() => Promise<{ ok: true; data: NotCustomerCheck } | Fail>) | null;
  mark: ((requestId: string) => Promise<{ ok: true; data: NotCustomerDone } | Fail>) | null;
};

const b1 = "inline-flex min-h-11 items-center justify-center rounded-xl bg-brand px-3.5 text-[13px] font-bold text-on-brand disabled:opacity-60";
const b2 = "inline-flex min-h-11 items-center justify-center rounded-xl border border-line bg-surface px-3.5 text-[13px] font-semibold text-ink hover:bg-surface-2 disabled:opacity-60";

/**
 * "Is this a customer?" at the top of a NEW chat on a number the shop also uses for family and friends (C1 #1719 `customer_check: "ask"`; owner's decision, 23 Dec 2026). Yes: Owner, Admin, Sales. "Not a customer": the Owner only, through a confirm
 * that says exactly what happens (read from the API first: visits it cancels, or why it cannot be done). After the press the screen says what the API says really happened, never "removed" by default.
 * `ask` false = the question was answered; only the Owner's "Not a customer" stays (the chat's own menu).
 */
export function CustomerCheck({ words, ask, actions, listHref }: { words: Words; ask: boolean; actions: CustomerActions; listHref: string }) {
  const t = makeT(words);
  const router = useRouter();
  const [busy, setBusy] = React.useState(false);
  const [said, setSaid] = React.useState<{ ok: boolean; text: string } | null>(null);
  const [confirm, setConfirm] = React.useState<{ requestId: string; check: NotCustomerCheck | null } | null>(null);
  const fail = (e: Fail["error"]) => t(e === "has_business_records" ? "nc.refused.has_business_records" : e === "no_number" ? "nc.refused.no_number" : "nc.err");

  async function yes() {
    setBusy(true);
    setSaid(null);
    const r = await actions.yes().catch((): Fail => ({ ok: false, error: "down" }));
    setBusy(false);
    if (!r.ok) return setSaid({ ok: false, text: fail(r.error) });
    router.refresh();
  }
  async function open() {
    if (!actions.check) return;
    setBusy(true);
    setSaid(null);
    const r = await actions.check().catch((): Fail => ({ ok: false, error: "down" }));
    setBusy(false);
    if (!r.ok) return setSaid({ ok: false, text: fail(r.error) });
    if (r.data.refused) return setSaid({ ok: false, text: fail(r.data.refused) });
    setConfirm({ requestId: crypto.randomUUID(), check: r.data }); // one id per confirm: a second press after a lost answer replays the same press
  }
  async function go() {
    if (!actions.mark || !confirm) return;
    setBusy(true);
    const r = await actions.mark(confirm.requestId).catch((): Fail => ({ ok: false, error: "down" }));
    setBusy(false);
    if (!r.ok) return setSaid({ ok: false, text: fail(r.error) });
    const parts = [t(r.data.removed ? "nc.done.removed" : "nc.done.ignored"), r.data.visitsCancelled.length ? t("nc.done.visits", { n: r.data.visitsCancelled.length }) : null].filter(Boolean);
    setConfirm(null);
    setSaid({ ok: true, text: parts.join(" ") });
    router.push(listHref); // the chat is gone from the list
  }

  if (!ask && !actions.check) return null;
  return (
    <div data-part="customer-check" className="flex flex-col gap-2">
      {ask ? (
        <section aria-labelledby="nc-q" className="m-0 mx-4 mt-3 flex flex-col gap-2 rounded-lg border border-line bg-surface px-3 py-2.5">
          <h3 id="nc-q" className="m-0 text-[15px] font-bold text-ink">
            {t("nc.q")}
          </h3>
          <p className="m-0 text-sm text-muted">{t("nc.q.sub")}</p>
          <div className="flex flex-wrap gap-2">
            <button type="button" disabled={busy} onClick={() => void yes()} className={b1} data-act="customer-yes">
              {t("nc.yes")}
            </button>
            {actions.check ? (
              <button type="button" disabled={busy} onClick={() => void open()} className={b2} data-act="customer-no">
                {t("nc.no")}
              </button>
            ) : null}
          </div>
        </section>
      ) : actions.check && !confirm ? (
        <p className="m-0 mx-4 mt-2 text-right">
          <button type="button" disabled={busy} onClick={() => void open()} className="inline-flex min-h-11 items-center text-[13px] font-semibold text-brand-text underline underline-offset-4" data-act="customer-no-later">
            {t("nc.no")}
          </button>
        </p>
      ) : null}
      {confirm ? (
        <section role="group" aria-labelledby="nc-c" data-part="not-customer-confirm" className="m-0 mx-4 flex flex-col gap-2 rounded-lg border border-red-text bg-surface px-3 py-2.5">
          <h3 id="nc-c" className="m-0 text-[15px] font-bold text-ink">
            {t("nc.confirm.title")}
          </h3>
          <p className="m-0 text-sm text-ink">{t("nc.confirm.body")}</p>
          {confirm.check && confirm.check.visits.length > 0 ? <p className="m-0 text-sm text-ink">{t("nc.confirm.visits", { list: confirm.check.visits.map(dayTime).join(", ") })}</p> : null}
          <p className="m-0 text-sm text-muted">{t("nc.confirm.undo")}</p>
          <div className="flex flex-wrap gap-2">
            <button type="button" disabled={busy} onClick={() => void go()} className={b1} data-act="not-customer-go">
              {t("nc.confirm.go")}
            </button>
            <button type="button" disabled={busy} onClick={() => setConfirm(null)} className={b2}>
              {t("nc.confirm.cancel")}
            </button>
          </div>
        </section>
      ) : null}
      {said ? (
        <p role={said.ok ? "status" : "alert"} className={`m-0 mx-4 text-sm font-medium ${said.ok ? "text-green-text" : "text-red-text"}`}>
          {said.text}
        </p>
      ) : null}
    </div>
  );
}
