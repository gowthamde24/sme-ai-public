"use client";

import * as React from "react";

/**
 * What "Not a customer" really did, kept OUTSIDE the chat until the person presses OK (review of #1733): the press can erase the chat itself (and its waiting reply, which is part of the chat's key), so a line inside the chat would vanish
 * with it. One result at a time, in this tab only; nothing about the person is stored but the sentence the API's answer made.
 */
let current: string | null = null;
const listeners = new Set<() => void>();
const subscribe = (l: () => void) => {
  listeners.add(l);
  return () => void listeners.delete(l);
};
export function showNotCustomerResult(text: string | null): void {
  current = text;
  listeners.forEach((l) => l());
}

export function NotCustomerResult({ okLabel }: { okLabel: string }) {
  const text = React.useSyncExternalStore(subscribe, () => current, () => null);
  if (!text) return null;
  return (
    <div data-part="not-customer-result" className="mt-3 flex flex-wrap items-center gap-3 rounded-lg border border-line bg-surface px-3 py-2.5">
      <p role="status" className="m-0 text-sm font-medium text-green-text">
        {text}
      </p>
      <button type="button" onClick={() => showNotCustomerResult(null)} className="inline-flex min-h-11 items-center justify-center rounded-xl bg-brand px-3.5 text-[13px] font-bold text-on-brand" data-act="not-customer-ok">
        {okLabel}
      </button>
    </div>
  );
}
