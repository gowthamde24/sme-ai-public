"use client";

import { useState, useTransition } from "react";

import { searchStaffAction } from "@/app/staff/actions";
import type { BusinessRow } from "@/lib/staff/types";

/** "Make a ticket": find the business (the console's own search: name, id, the business's own number or GSTIN), then make the ticket for it. A chunk of its own, loaded when opened. */
export function TicketPicker({ onPick, pending }: { keep: string; onPick: (tenantId: string) => void; pending: boolean }) {
  const [q, setQ] = useState("");
  const [rows, setRows] = useState<BusinessRow[] | null>(null);
  const [searching, start] = useTransition();
  return (
    <div className="sc-form" data-part="ticket-picker">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          start(async () => {
            const got = await searchStaffAction(q);
            setRows(got.ok ? got.results.businesses : []);
          });
        }}
        className="sc-toolrow"
      >
        <input className="sc-input" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Business name, id or number" placeholder="Business name, id or number" autoFocus />
        <button type="submit" className="sc-btn" disabled={searching || q.trim().length < 2}>Find</button>
      </form>
      {rows === null ? null : rows.length === 0 ? (
        <p className="sc-mut sc-quiet">No business found.</p>
      ) : (
        <ul className="sc-rows">
          {rows.map((b) => (
            <li key={b.tenantId}>
              <div>
                <b>{b.name}</b>
                <small className="sc-mut">{[b.town, b.planName].filter(Boolean).join(" · ")}</small>
              </div>
              <div className="sc-rowtags">
                <button type="button" className="sc-btn sc-primary" disabled={pending} onClick={() => onPick(b.tenantId)} data-part="pick">Make the ticket</button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
