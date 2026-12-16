"use client";

import * as React from "react";

export type NoticeView = { id: string; kind: "incident" | "maintenance" | "info"; text: string; canHide: boolean };
export type NoticeWords = { kind: Record<NoticeView["kind"], string>; hide: string };

const TONE: Record<NoticeView["kind"], string> = {
  incident: "border-red-text bg-red-bg text-red-text",
  maintenance: "border-amber-text bg-amber-bg text-amber-text",
  info: "border-line bg-info-bg text-info-text",
};

/**
 * The notice board's slim bar (owner, 15 Dec 2026): drawn on the server with the page (no jump when it loads), one line per live notice, `role="status"`. Info and maintenance have
 * "Hide" (for this page only: nothing is stored, so no new cookie); an incident cannot be hidden. The words are already in the person's language.
 */
export function NoticeBar({ notices, words }: { notices: NoticeView[]; words: NoticeWords }) {
  const [hidden, setHidden] = React.useState<string[]>([]);
  const shown = notices.filter((n) => !hidden.includes(n.id));
  if (shown.length === 0) return null;
  return (
    <div data-part="notices" className="flex flex-col">
      {shown.map((n) => (
        <div key={n.id} role="status" data-kind={n.kind} className={`flex items-start gap-3 border-b px-4 py-2 text-sm ${TONE[n.kind]}`}>
          <p className="m-0 min-w-0 flex-1">
            <b className="font-semibold">{words.kind[n.kind]}:</b> {n.text}
          </p>
          {n.canHide ? (
            <button type="button" onClick={() => setHidden((h) => [...h, n.id])} aria-label={`${words.hide}: ${words.kind[n.kind]}`} className="min-h-11 shrink-0 font-semibold underline underline-offset-4">
              {words.hide}
            </button>
          ) : null}
        </div>
      ))}
    </div>
  );
}
