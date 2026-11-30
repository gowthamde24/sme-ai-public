"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { paymentsCheckAction } from "@/app/staff/actions";
import { MONEY } from "@/lib/staff/words";

import { leaveIfSignedOut } from "./outcome";

/** "Check open payments" (owner, finance): the API asks the payment provider about payments still open and settles the paid ones. */
export function PaymentsCheck() {
  const router = useRouter();
  const [line, setLine] = useState<string | null>(null);
  const [pending, start] = useTransition();
  const run = () =>
    start(async () => {
      const out = await paymentsCheckAction().catch(() => ({ ok: false as const, failure: "unavailable" as const }));
      if (!out.ok) {
        if (!leaveIfSignedOut(out.failure)) setLine(MONEY.checkFailed);
        return;
      }
      setLine(MONEY.checked(out.data.checked, out.data.settled, out.data.failed));
      if (out.data.settled > 0) router.refresh();
    });
  return (
    <div className="sc-money-check">
      <button type="button" className="sc-btn" disabled={pending} onClick={run} data-part="payments-check">
        {MONEY.checkGo}
      </button>
      {line ? <p role="status">{line}</p> : null}
    </div>
  );
}
