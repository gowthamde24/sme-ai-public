"use client";

import { useRouter } from "next/navigation";
import * as React from "react";

import type { CreditsFail, Order, StartFail, TopupOptions } from "@/lib/api/credits";
import { openPayment } from "@/lib/credits/pay";
import { payerPhone } from "@/lib/credits/payer-phone";
import { unconfirmed } from "@/lib/credits/unconfirmed";

import { NoRefundLine } from "../NoRefundLine";
import { btnMain, btnQuiet, fieldInput, fieldLabel } from "../ui";
import { makeT, type Words } from "../words";

type Actions = {
  /** `phone`: the optional mobile for the payment page (10 digits, or "" for none) */
  create: (amountRupees: number, phone?: string) => Promise<{ ok: true; order: Order } | CreditsFail>;
  confirm: (orderId: string, paymentId: string, signature: string) => Promise<{ ok: true; addedText: string } | StartFail>;
  fail: (orderId: string, reason: "failed" | "dismissed" | "cancelled") => Promise<void>;
};

/** What the person sees for a whole-rupee amount: credits added, GST on top (rounded half up to the paisa) and the total, as three lines (the server prices the order; this is the preview). */
const preview = (rupees: number, pct: number): { added: number; gst: number; total: number } => {
  const paise = rupees * 100;
  const gst = Math.floor((paise * pct + 50) / 100);
  return { added: paise, gst, total: paise + gst };
};
const inr = (paise: number): string => {
  const r = Math.floor(paise / 100);
  const s = String(r);
  const last3 = s.slice(-3);
  const rest = s.slice(0, -3);
  return `₹${rest ? `${rest.replace(/\B(?=(\d{2})+(?!\d))/g, ",")},` : ""}${last3}${paise % 100 ? `.${String(paise % 100).padStart(2, "0")}` : ""}`;
};

/**
 * Add credits (mock "Add credits"; C1's docs/contracts/credits-topup.md): four amounts or another whole-rupee amount, credits + GST + total as three lines, then Razorpay's Checkout (or the faked payment on staging); after payment the top-up is confirmed (the server checks the
 * payment) and the page is read again. A payment the server has not confirmed keeps "Check the payment" (lib/credits/unconfirmed.ts), and while the money may have gone no second payment can be started. A test or fake mode says so in one line. Every refusal is one plain sentence (`cr.err.*`). Owner only: the button is not drawn for anyone else.
 */
export function AddCredits({ options, words, actions, label, detailsHref }: { options: TopupOptions; words: Words; actions: Actions; label?: string; /** Billing details, offered when the API asks for the state first */ detailsHref?: string }) {
  const t = makeT(words);
  const router = useRouter();
  const [open, setOpen] = React.useState(false);
  const [rupees, setRupees] = React.useState(() => Math.round((options.presets[1]?.addedPaise ?? options.presets[0]?.addedPaise ?? 100000) / 100));
  const [custom, setCustom] = React.useState("");
  /** "Mobile for the payment page": optional, only in this open dialog, never saved by us (the API passes it on and keeps nothing) */
  const [phone, setPhone] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [line, setLine] = React.useState<{ text: string; tone: "ok" | "info" | "bad"; details?: boolean } | null>(null);
  /** A payment the server has not confirmed yet: what "Check the payment" asks with. It stays while the sheet is closed. */
  const [waiting, setWaiting] = React.useState<{ orderId: string; paymentId: string; signature: string; added: string; paid: boolean; hold: boolean } | null>(null);
  // Escape closes the sheet (owner, 5 Dec: no trapped dialogs), except while a payment is being made
  React.useEffect(() => {
    if (!open) return;
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !busy) setOpen(false);
    };
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  }, [open, busy]);
  const sum = preview(rupees, options.gstPercent);
  const valid = Number.isInteger(rupees) && rupees >= options.customMin && rupees <= options.customMax;
  const pick = (r: number) => {
    setRupees(r);
    setCustom("");
    if (!waiting) setLine(null);
  };
  const say = (e: CreditsFail["error"]) => t(`cr.err.${e === "mfa" ? "forbidden" : e}` as "cr.err.unavailable");
  const added = (text: string) => {
    setWaiting(null);
    setLine({ text: t("cr.paid", { added: text }), tone: "ok" });
    router.refresh();
  };
  /** The server did not confirm: say what is known, keep the way to ask again. */
  const keep = (w: { orderId: string; paymentId: string; signature: string; added: string; paid: boolean }, error: StartFail["error"]) => {
    const u = unconfirmed(error, w.paid);
    setWaiting({ ...w, hold: u.hold });
    setLine({ text: t(u.line), tone: "bad" });
  };
  /** Ask the server about the payment. A thrown call (no connection) is "could not check", never "failed". */
  const ask = async (w: { orderId: string; paymentId: string; signature: string }): Promise<{ ok: true; addedText: string } | StartFail> => actions.confirm(w.orderId, w.paymentId, w.signature).catch(() => ({ ok: false as const, error: "unavailable" as const }));
  const check = async () => {
    if (!waiting) return;
    setBusy(true);
    setLine({ text: t("cr.waiting"), tone: "info" });
    const out = await ask(waiting);
    setBusy(false);
    if (out.ok) return added(out.addedText || waiting.added);
    keep(waiting, out.error);
  };
  const pay = async () => {
    if (!valid) return setLine({ text: t("cr.err.amount"), tone: "bad" });
    const mobile = payerPhone(phone);
    if (mobile === null) return setLine({ text: t("cr.err.phone"), tone: "bad" });
    setBusy(true);
    setLine(null);
    const made = await actions.create(rupees, mobile);
    if (!made.ok) {
      setBusy(false);
      return setLine({ text: say(made.error), tone: "bad", details: made.error === "billing_state" });
    }
    setWaiting(null);
    const paid = await openPayment(made.order);
    const base = { orderId: made.order.orderId, added: made.order.addedText || inr(sum.added) };
    if (!paid.ok && made.order.provider === "cashfree") {
      // Cashfree's popup can close with an error text although the payment went through (a failed try, then a success on the same order): the server asks Cashfree, and only an order it shows NO payment for is reported as failed
      const w = { ...base, paymentId: `cf_${made.order.orderId}`, signature: "cashfree_no_signature", paid: false };
      const settled = await ask(w);
      setBusy(false);
      if (settled.ok) return added(settled.addedText || w.added);
      if (settled.error === "not_verified") void actions.fail(made.order.orderId, paid.reason === "closed" ? "dismissed" : "failed");
      return keep(w, settled.error);
    }
    if (!paid.ok) {
      void actions.fail(made.order.orderId, paid.reason === "closed" ? "dismissed" : "failed");
      setBusy(false);
      return setLine({ text: t(paid.reason === "closed" ? "cr.err.closed" : "cr.err.failed"), tone: paid.reason === "closed" ? "info" : "bad" });
    }
    setLine({ text: t("cr.waiting"), tone: "info" });
    const w = { ...base, paymentId: paid.paymentId, signature: paid.signature, paid: true };
    const done = await ask(w);
    setBusy(false);
    if (done.ok) return added(done.addedText || w.added);
    keep(w, done.error);
  };
  return (
    <>
      <button type="button" onClick={() => setOpen(true)} className={btnMain} data-part="add-credits">
        {label ?? t("cr.add")}
      </button>
      {open ? (
        <div role="dialog" aria-modal="true" aria-label={t("cr.sheet.title")} className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 md:items-center">
          <div className="max-h-[92vh] w-full max-w-lg overflow-y-auto rounded-t-xl bg-surface p-5 md:rounded-xl">
            <div className="flex items-center justify-between gap-3">
              <h2 className="m-0 font-display text-[22px] font-semibold">{t("cr.sheet.title")}</h2>
              <button type="button" onClick={() => setOpen(false)} className={btnQuiet}>
                {t("cr.sheet.close")}
              </button>
            </div>
            <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4" role="radiogroup" aria-label={t("cr.sheet.title")}>
              {options.presets.map((p) => {
                const r = Math.round(p.addedPaise / 100);
                return (
                  <button key={p.addedPaise} type="button" role="radio" aria-checked={custom === "" && rupees === r} onClick={() => pick(r)} className={`min-h-14 rounded-xl border px-2 py-2 text-[17px] font-bold text-ink ${custom === "" && rupees === r ? "border-ink shadow-[inset_0_0_0_1px_var(--v2-ink,currentColor)]" : "border-edge"}`}>
                    {p.addedText}
                  </button>
                );
              })}
            </div>
            <div className="mt-3 flex flex-col">
              <label htmlFor="cr-custom" className={fieldLabel}>
                {t("cr.sheet.custom", { min: options.customMin, max: options.customMax.toLocaleString("en-IN") })}
              </label>
              <input
                id="cr-custom"
                inputMode="numeric"
                value={custom}
                maxLength={7}
                onChange={(e) => {
                  const v = e.target.value.replace(/\D/g, "");
                  setCustom(v);
                  if (!waiting) setLine(null);
                  if (v !== "") setRupees(Number(v));
                }}
                className={fieldInput}
              />
            </div>
            <dl className="m-0 mt-4 flex flex-col border-t border-ink" data-part="topup-sum">
              <div className="flex justify-between gap-4 border-b border-line py-3 text-[15px]">
                <dt className="font-semibold text-ink">{t("cr.sheet.you_get")}</dt>
                <dd className="m-0 text-muted">{valid ? inr(sum.added) : "—"}</dd>
              </div>
              <div className="flex justify-between gap-4 border-b border-line py-3 text-[15px]">
                <dt className="font-semibold text-ink">{t("cr.sheet.gst", { p: options.gstPercent })}</dt>
                <dd className="m-0 text-muted">{valid ? inr(sum.gst) : "—"}</dd>
              </div>
              <div className="flex justify-between gap-4 border-b border-line py-3 text-[15px]">
                <dt className="font-semibold text-ink">{t("cr.sheet.total")}</dt>
                <dd className="m-0 font-bold text-ink">{valid ? inr(sum.total) : "—"}</dd>
              </div>
            </dl>
            <div className="mt-4 flex flex-col" data-part="payer-phone">
              <label htmlFor="cr-phone" className={fieldLabel}>
                {t("cr.sheet.phone")}
              </label>
              <input
                id="cr-phone"
                type="tel"
                inputMode="tel"
                autoComplete="tel-national"
                aria-describedby="cr-phone-why"
                value={phone}
                maxLength={16}
                onChange={(e) => {
                  setPhone(e.target.value);
                  if (!waiting) setLine(null);
                }}
                className={fieldInput}
              />
              <p id="cr-phone-why" className="m-0 mt-1 text-[14px] text-muted">
                {t("cr.sheet.phone.why")}
              </p>
            </div>
            {options.mode !== "live" ? (
              <p className="m-0 mt-3 border-b border-line pb-3 text-[15px] text-muted" data-part="test-mode">
                {t("cr.sheet.test")}
              </p>
            ) : null}
            {line ? (
              <p role={line.tone === "bad" ? "alert" : "status"} className={`m-0 mt-3 text-[15px] ${line.tone === "bad" ? "font-semibold text-ink" : "text-muted"}`}>
                {line.text}
                {line.details && detailsHref ? (
                  <>
                    {" "}
                    <a href={detailsHref} data-part="billing-details-go" className="font-semibold underline underline-offset-4">
                      {t("cr.err.billing_state.go")}
                    </a>
                  </>
                ) : null}
              </p>
            ) : null}
            <div className="mt-4 flex flex-wrap items-center gap-3">
              {waiting ? (
                <button type="button" disabled={busy} onClick={() => void check()} data-part="check-payment" className={waiting.hold ? btnMain : btnQuiet}>
                  {t("cr.plan.check")}
                </button>
              ) : null}
              <button type="button" disabled={busy || !valid || Boolean(waiting?.hold)} onClick={() => void pay()} className={btnMain}>
                {t("cr.sheet.pay", { total: valid ? inr(sum.total) : "" })}
              </button>
              <button type="button" onClick={() => setOpen(false)} className={btnQuiet}>
                {t("cr.sheet.close")}
              </button>
            </div>
            <NoRefundLine words={words} className="mt-3" />
            <p className="m-0 mt-3 text-[14px] text-muted">{t("cr.sheet.never")}</p>
          </div>
        </div>
      ) : null}
    </>
  );
}
