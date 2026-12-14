"use client";

import dynamic from "next/dynamic";
import { useCallback, useState } from "react";

const MoneyDialog = dynamic(() => import("./money-dialog").then((m) => m.MoneyDialog), { ssr: false });

/** A Money panel button (Take back credits, Resend invoice); its dialog is a chunk of its own, loaded on the press. */
export function MoneyButton({ kind, tenantId, number, name, label }: { kind: "debit" | "resend"; tenantId: string; number?: string; name: string; label: string }) {
  const [open, setOpen] = useState(false);
  const close = useCallback(() => setOpen(false), []);
  return (
    <>
      <button type="button" className={`sc-btn${kind === "debit" ? " sc-danger" : ""}`} aria-haspopup="dialog" data-part={kind === "debit" ? "take-back" : "resend"} onClick={() => setOpen(true)}>
        {label}
      </button>
      {open ? <MoneyDialog kind={kind} tenantId={tenantId} number={number} name={name} onClose={close} /> : null}
    </>
  );
}
