"use client";

import dynamic from "next/dynamic";
import { useCallback, useState } from "react";

const RefundDialog = dynamic(() => import("./refund-dialog").then((m) => m.RefundDialog), { ssr: false });

/** "Refund" on a top-up row of the Money panel (owner, finance); its dialog is a chunk of its own, loaded on the press. */
export function RefundButton({ tenantId, orderId, amountText, invoice, name }: { tenantId: string; orderId: string; amountText: string; invoice: string | null; name: string }) {
  const [open, setOpen] = useState(false);
  const close = useCallback(() => setOpen(false), []);
  return (
    <>
      <button type="button" className="sc-btn sc-danger" aria-haspopup="dialog" data-part="refund" onClick={() => setOpen(true)}>
        Refund {amountText}
      </button>
      {open ? <RefundDialog tenantId={tenantId} orderId={orderId} amountText={amountText} invoice={invoice} name={name} onClose={close} /> : null}
    </>
  );
}
