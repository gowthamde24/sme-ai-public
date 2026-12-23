"use client";

import * as React from "react";

/**
 * What "Not a customer" really did, kept OUTSIDE the chat until the person presses OK (review of #1733): the press can erase the chat itself (and its waiting reply, which is part of the chat's key), so a line inside the chat would vanish
 * with it. One result at a time, in this tab only, FOR ITS SHOP: after switching to another shop it is not drawn there. It names the person, from the sentence the API's answer made; nothing else about them is kept.
 */
type Result = { tenantId: string; text: string };
let current: Result | null = null;
const listeners = new Set<() => void>();
const subscribe = (l: () => void) => {
  listeners.add(l);
  return () => void listeners.delete(l);
};
export function showNotCustomerResult(r: Result | null): void {
  current = r;
  listeners.forEach((l) => l());
}

export function NotCustomerResult({ okLabel, tenantId }: { okLabel: string; tenantId: string }) {
  const r = React.useSyncExternalStore(subscribe, () => current, () => null);
  const ref = React.useRef<HTMLDivElement>(null);
  const mine = r && r.tenantId === tenantId ? r : null;
  React.useEffect(() => {
    if (mine) ref.current?.focus(); // the person's eyes go to what happened
  }, [mine]);
  if (!mine) return null;
  return (
    <div ref={ref} tabIndex={-1} data-part="not-customer-result" className="mt-3 flex flex-wrap items-center gap-3 rounded-lg border border-line bg-surface px-3 py-2.5 outline-none">
      <p role="status" className="m-0 text-sm font-medium text-green-text">
        {mine.text}
      </p>
      <button type="button" onClick={() => showNotCustomerResult(null)} className="inline-flex min-h-11 items-center justify-center rounded-xl bg-brand px-3.5 text-[13px] font-bold text-on-brand" data-act="not-customer-ok">
        {okLabel}
      </button>
    </div>
  );
}
