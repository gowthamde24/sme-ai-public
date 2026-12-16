"use client";

import { useId, useRef, useState, useTransition } from "react";

import { askOwnerAction } from "@/app/staff/actions";
import { dateTime } from "@/lib/staff/format";
import { NOTE_MAX, NOTE_MIN } from "@/lib/staff/reasons";
import { ASK } from "@/lib/staff/words";

/**
 * "Ask the owner" (docs/contracts/support-visit-requests.md): a business that turned "Require my OK before support views my account" on answers 409 owner_ok_required; this asks its Owner instead, with a short reason the Owner reads
 * (`POST /v1/admin/businesses/{tenant_id}/access-request`, 3 to 300 characters). The Owner sees it on Today and in Settings > Privacy and allows it for 30 minutes; at most one request is open per business, so asking again answers the
 * same one (and this says so). `reason` = the words to send, taken from the reason box; null = this draws its own box for them.
 */
export function AskOwner({ tenantId, reason }: { tenantId: string; reason: string | null }) {
  const id = useId();
  const [own, setOwn] = useState("");
  const [said, setSaid] = useState<{ text: string; bad: boolean } | null>(null);
  const [pending, start] = useTransition();
  const asked = useRef<string | null>(null);
  const text = (reason ?? own).trim().slice(0, NOTE_MAX);

  function ask() {
    if (text.length < NOTE_MIN) return void setSaid({ text: ASK.sayWhat, bad: true });
    setSaid(null);
    start(async () => {
      const out = await askOwnerAction(tenantId, text);
      if (!out.ok) return void setSaid({ text: ASK.fail[out.failure] ?? ASK.fail.unavailable, bad: true });
      if (!out.data.requested) return void setSaid({ text: ASK.notRequired, bad: false });
      // the same open request comes back when it was asked before: from this box, or earlier (a request a minute old or more)
      const again = asked.current === out.data.id || Date.now() - Date.parse(out.data.createdAt) > 60_000;
      asked.current = out.data.id;
      setSaid({ text: `${again ? `${ASK.again(dateTime(out.data.createdAt))} ` : ""}${ASK.asked(dateTime(out.data.expiresAt))}`, bad: false });
    });
  }

  return (
    <div className="sc-ask" data-part="ask-owner">
      <p className="sc-hint">{ASK.intro}</p>
      {reason === null ? (
        <label className="sc-field">
          {ASK.note}
          <textarea value={own} maxLength={NOTE_MAX} aria-describedby={said ? `${id}-s` : undefined} onChange={(e) => { setOwn(e.target.value); setSaid(null); }} />
        </label>
      ) : null}
      {said ? <p id={`${id}-s`} role={said.bad ? "alert" : "status"} className={said.bad ? "sc-err" : "sc-ok"}>{said.text}</p> : null}
      <div className="sc-actions">
        <button type="button" className="sc-btn sc-primary" disabled={pending} onClick={ask}>{ASK.button}</button>
      </div>
    </div>
  );
}
