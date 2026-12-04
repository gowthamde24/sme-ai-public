"use client";

import { useState, useTransition } from "react";

import type { InvoiceMailReply } from "@/lib/api/credits";

import { btnQuiet } from "../ui";
import { makeT, type Words } from "../words";

/** "E-mail me this invoice": one button; the answer is one line (sent with how many resends are left, the limit, mail not available, or could not). The address is the signed-in person's own: it is never typed or shown here. */
export function EmailInvoiceButton({ words, send }: { words: Words; send: () => Promise<InvoiceMailReply> }) {
  const t = makeT(words);
  const [busy, go] = useTransition();
  const [said, setSaid] = useState<InvoiceMailReply | null>(null);
  return (
    <>
      <button type="button" data-part="invoice-email" className={btnQuiet} disabled={busy} onClick={() => go(async () => setSaid(await send().catch((): InvoiceMailReply => ({ ok: false, error: "down" }))))}>
        {t("cr.inv.email")}
      </button>
      {said ? (
        <span role={said.ok ? "status" : "alert"} data-part="invoice-email-said" className="basis-full text-sm font-semibold text-ink print:hidden">
          {said.ok ? (said.resendsLeft !== null ? t("cr.inv.email.sent.left", { n: said.resendsLeft }) : t("cr.inv.email.sent")) : t(`cr.inv.email.${said.error}`)}
        </span>
      ) : null}
    </>
  );
}
