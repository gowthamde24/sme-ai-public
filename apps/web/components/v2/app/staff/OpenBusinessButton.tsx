"use client";

import dynamic from "next/dynamic";
import { useCallback, useState } from "react";

// the reason box loads on the press (the ticket page is near its JavaScript ceiling)
const ReasonDialog = dynamic(() => import("./ReasonDialog").then((m) => m.ReasonDialog), { ssr: false });

/** "Open the business" on a ticket (C1's business views): the reason box starts with the ticket's reason (staff may change the words), then the business page with its access. */
export function OpenBusinessButton({ tenantId, name, label, prefill }: { tenantId: string; name: string; label: string; prefill: { code: string; text: string } | null }) {
  const [open, setOpen] = useState(false);
  const close = useCallback(() => setOpen(false), []);
  return (
    <>
      <button type="button" className="sc-btn sc-primary" aria-haspopup="dialog" data-part="open-business" onClick={() => setOpen(true)}>
        {label}
      </button>
      {open ? <ReasonDialog tenantId={tenantId} name={name} onClose={close} prefill={prefill} /> : null}
    </>
  );
}
