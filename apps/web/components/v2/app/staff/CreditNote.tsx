"use client";

import dynamic from "next/dynamic";
import { useCallback, useState } from "react";

import { MONEY } from "@/lib/staff/words";

// the box is its own chunk, loaded on the first press (credit-note-box.tsx)
const Box = dynamic(() => import("./credit-note-box").then((m) => m.Box), { ssr: false });

/**
 * "Credit note" on one invoice of the register (owner, finance; C1's contract): the amount with GST (never more than can still be credited), a reason and words, and ONE key per opened box, kept for every retry so a
 * note is never raised twice (a refund already made at Cashfree is keyed by its refund id). When the API asks for a fresh authenticator code, the box takes the 6 digits and sends the SAME note with the SAME key.
 */
export function CreditNote({ tenantId, number, business, creditablePaise }: { tenantId: string; number: string; business: string; creditablePaise: number }) {
  const [open, setOpen] = useState(false);
  const close = useCallback(() => setOpen(false), []);
  return (
    <>
      <button type="button" className="sc-btn" aria-haspopup="dialog" data-part="credit-note" aria-label={`${MONEY.raise}: ${number}`} onClick={() => setOpen(true)}>
        {MONEY.raise}
      </button>
      {open ? <Box tenantId={tenantId} number={number} business={business} creditablePaise={creditablePaise} onClose={close} /> : null}
    </>
  );
}
