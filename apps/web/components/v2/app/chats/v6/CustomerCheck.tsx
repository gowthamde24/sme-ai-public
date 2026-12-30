"use client";

import { useRouter } from "next/navigation";
import * as React from "react";
import { createPortal } from "react-dom";

import type { CustomerFail } from "@/app/app/tenants/[tenantId]/chats/customer-actions";
import type { NotCustomerCheck, NotCustomerDone } from "@/lib/api/whatsapp";

import { dayTime } from "@/lib/chats/display";
import { forgetPickedChat } from "@/lib/chats/picked-store";
import { forgetTypedChat } from "@/lib/chats/typed-store";
import { showNotCustomerResult } from "./NotCustomerResult";
import { makeT, type Words } from "../../words";

export type CustomerActions = {
  yes: () => Promise<{ ok: true } | CustomerFail>;
  /** null = this person may not press "Not a customer" (only the Owner may) */
  check: (() => Promise<{ ok: true; data: NotCustomerCheck } | CustomerFail>) | null;
  mark: ((requestId: string) => Promise<{ ok: true; data: NotCustomerDone } | CustomerFail>) | null;
};

const b1 = "inline-flex min-h-11 items-center justify-center rounded-xl bg-brand px-3.5 text-[13px] font-bold text-on-brand disabled:opacity-60";
const b2 = "inline-flex min-h-11 items-center justify-center rounded-xl border border-line bg-surface px-3.5 text-[13px] font-semibold text-ink hover:bg-surface-2 disabled:opacity-60";
const bDanger = "inline-flex min-h-11 items-center justify-center rounded-xl bg-red-text px-3.5 text-[13px] font-bold text-bg disabled:opacity-60"; // text-bg: readable on the red in light and dark

/**
 * The request id of an open "Not a customer" press, per chat, kept in this tab (review of #1733): it survives Cancel, the chat being drawn again (the 20-second refresh, a remount), and a lost answer, so pressing again checks the SAME press
 * (the API replays a done one) instead of making a second. It is dropped once the API answered the press.
 */
const pressIds = new Map<string, string>();
const pressIdFor = (leadId: string): string => {
  const had = pressIds.get(leadId);
  if (had) return had;
  const id = crypto.randomUUID();
  pressIds.set(leadId, id);
  return id;
};

/**
 * "Is this a customer?" at the top of a NEW chat on a number the shop also uses for family and friends (C1 #1719 `customer_check: "ask"`; owner's decision, 23 Dec 2026). Yes: Owner, Admin, Sales. "Not a customer": the Owner only, through a confirm
 * that names the person and says exactly what is removed (read from the API first: the other contacts with the same number, the visits it cancels, or why it cannot be done). After the press the screen says what the API says
 * really happened (never "removed" by default) and stays until OK. `ask` false = answered; only the Owner's "Not a customer" stays. Nothing of this is drawn for an API from before #1719 (the page passes no actions then).
 */
export function CustomerCheck({ words, ask, actions, listHref, leadId, userId, name, slot }: { /** where the one quiet "Not a customer" button is drawn (the chat header): undefined = here; null = the header is not ready yet, nothing yet */ slot?: HTMLElement | null; words: Words; ask: boolean; actions: CustomerActions; listHref: string; leadId: string; /** the signed-in person: the result is shown to them alone */ userId: string; name: string }) {
  const t = makeT(words);
  const router = useRouter();
  const [busy, setBusy] = React.useState(false);
  const [said, setSaid] = React.useState<{ ok: boolean; text: string } | null>(null);
  const [confirm, setConfirm] = React.useState<{ leadId: string; check: NotCustomerCheck } | null>(null);
  const confirmRef = React.useRef<HTMLElement>(null);
  const pressing = React.useRef(false); // two quick presses send ONE request
  const fail = (e: CustomerFail["error"]): string =>
    t(
      {
        has_business_records: "nc.refused.has_business_records",
        no_number: "nc.refused.no_number",
        erasure_key_missing: "nc.erasure",
        mfa: "today.err.mfa",
        forbidden: "nc.forbidden",
        gone: "nc.gone",
        refused: "nc.refused.other",
        unknown: "nc.unknown",
      }[e],
    );
  // a lost answer on the FIRST step (the check, or Yes) did nothing irreversible: it never says "whether it was done"
  const failFirst = (e: CustomerFail["error"]): string => (e === "unknown" ? t("nc.lost") : fail(e));
  const open = confirm && confirm.leadId === leadId ? confirm : null; // a refresh never swaps the person under an open question
  React.useEffect(() => {
    if (open) confirmRef.current?.focus();
  }, [open]);

  async function yes() {
    setBusy(true);
    setSaid(null);
    const r = await actions.yes().catch((): CustomerFail => ({ ok: false, error: "unknown" }));
    setBusy(false);
    if (!r.ok) return setSaid({ ok: false, text: failFirst(r.error) });
    router.refresh();
  }
  async function ask0() {
    if (!actions.check) return;
    setBusy(true);
    setSaid(null);
    const r = await actions.check().catch((): CustomerFail => ({ ok: false, error: "unknown" }));
    setBusy(false);
    if (!r.ok) return setSaid({ ok: false, text: failFirst(r.error) });
    // only can_press true opens the confirm; an incomplete answer fails closed
    if (r.data.refused === "incomplete") return setSaid({ ok: false, text: t("nc.check.incomplete") });
    if (r.data.refused !== null || r.data.canPress !== true) return setSaid({ ok: false, text: fail(r.data.refused === "has_business_records" || r.data.refused === "no_number" ? r.data.refused : "refused") });
    setConfirm({ leadId, check: r.data });
  }
  async function go() {
    if (!actions.mark || !open || pressing.current) return;
    pressing.current = true;
    setBusy(true);
    setSaid(null);
    const r = await actions.mark(pressIdFor(leadId)).catch((): CustomerFail => ({ ok: false, error: "unknown" }));
    pressing.current = false;
    setBusy(false);
    if (!r.ok) {
      if (r.error !== "unknown") pressIds.delete(leadId); // a real refusal: nothing happened; a lost answer keeps the id, so "press again" checks the same press
      return setSaid({ ok: false, text: fail(r.error) });
    }
    pressIds.delete(leadId);
    const parts = [t(r.data.removed ? "nc.done.removed" : "nc.done.ignored"), r.data.visitsCancelled.length ? t("nc.done.visits", { n: r.data.visitsCancelled.length }) : null].filter(Boolean);
    setConfirm(null);
    forgetTypedChat(leadId); // what was typed for this person goes with the chat
    forgetPickedChat(leadId); // and the photos chosen for the next reply
    // the result lives OUTSIDE the chat (the erase can remove the chat and change its key), for THIS shop, naming the person: the page shows it until OK; the list opens only while the person is still on this chat
    showNotCustomerResult({ userId, tenantId: listHref.split("/")[3] ?? "", text: t("nc.done.named", { name, what: parts.join(" ") }) });
    if (typeof window === "undefined" || window.location.pathname.includes(leadId)) router.push(listHref);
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
              <button type="button" disabled={busy || open !== null} onClick={() => void ask0()} className={b2} data-act="customer-no">
                {t("nc.no")}
              </button>
            ) : null}
          </div>
          {!actions.check ? <p className="m-0 text-xs text-muted">{t("nc.owner_only")}</p> : null}
        </section>
      ) : actions.check && !open && slot !== null ? (
        slot ? (
          createPortal(
            <button type="button" disabled={busy} onClick={() => void ask0()} className={b2} data-act="customer-no-later">
              {t("nc.no")}
            </button>,
            slot,
          )
        ) : (
          <p className="m-0 mx-4 mt-2 text-right">
            <button type="button" disabled={busy} onClick={() => void ask0()} className={b2} data-act="customer-no-later">
              {t("nc.no")}
            </button>
          </p>
        )
      ) : null}
      {open ? (
        <section ref={confirmRef} tabIndex={-1} role="group" aria-labelledby="nc-c" data-part="not-customer-confirm" className="m-0 mx-4 flex flex-col gap-2 rounded-lg border border-red-text bg-surface px-3 py-2.5 outline-none">
          <h3 id="nc-c" className="m-0 text-[15px] font-bold text-ink">
            {t("nc.confirm.title.named", { name })}
          </h3>
          <p className="m-0 text-sm text-ink" data-part="nc-person">
            {t("nc.confirm.person", { name })}
            {open.check.otherContacts > 0 ? ` ${t(open.check.otherContacts === 1 ? "nc.confirm.others.one" : "nc.confirm.others", { n: open.check.otherContacts })}` : ""}
          </p>
          <p className="m-0 text-sm text-ink">{t("nc.confirm.body")}</p>
          {open.check.visits.length > 0 ? <p className="m-0 text-sm text-ink">{t("nc.confirm.visits", { list: open.check.visits.map(dayTime).join(", ") })}</p> : null}
          <p className="m-0 text-sm text-muted">{t("nc.confirm.undo")}</p>
          <div className="flex flex-wrap gap-2">
            <button type="button" disabled={busy} onClick={() => void go()} className={bDanger} data-act="not-customer-go">
              {busy ? t("dta.btn.working") : t("nc.confirm.go")}
            </button>
            <button type="button" disabled={busy} onClick={() => setConfirm(null)} className={b2}>
              {t("nc.confirm.cancel")}
            </button>
          </div>
        </section>
      ) : null}
      {said ? (
        <p role="alert" className="m-0 mx-4 text-sm font-medium text-red-text">
          {said.text}
        </p>
      ) : null}
    </div>
  );
}
