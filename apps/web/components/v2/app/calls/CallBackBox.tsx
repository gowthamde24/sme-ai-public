"use client";

import { Phone } from "lucide-react";
import * as React from "react";

import { copyToClipboard } from "@/components/v2/app/lead-desk/CopyBox";
import { say, type TodayWords } from "@/components/v2/app/today/today-words";
import { phoneForReading, telHref, type CallBackField } from "@/lib/calls/call-back";

/**
 * The number of someone who asked to be called back (C1's caller-number.md, 1 Dec 2026), on Today's person items and on the call page. Drawn only for the Owner, Admin and Sales (the API sends the field to nobody else).
 * - `value` undefined: the API did not send the field: nothing is drawn.
 * - a number: the tap-to-call link, Copy, and one line saying why it is kept and when it goes; a warning when the number is on the do-not-contact list.
 * - null: where the call raised a to-do (`todo`), one line saying there is no number; elsewhere nothing.
 * The number is only ever in the link and the text; it is not logged, put in a title or kept anywhere by this part. Marking the call done (the existing button) makes the API send null, so the number leaves with the next draw.
 */
export function CallBackBox({ words, value, todo, lang }: { words: TodayWords; value: CallBackField; todo: boolean; lang: string }) {
  const [state, setState] = React.useState<"idle" | "copied" | "failed">("idle");
  if (value === undefined) return null;
  if (value === null) {
    return todo ? (
      <p data-part="callback-none" className="text-sm text-muted">
        {say(words, "cb.none")}
      </p>
    ) : null;
  }
  const until = new Intl.DateTimeFormat(`${lang}-IN`, { timeZone: "Asia/Kolkata", day: "numeric", month: "short" }).format(new Date(value.expiresAt));
  const shown = phoneForReading(value.phone);
  return (
    <div data-part="callback" className="flex flex-col gap-2 rounded-lg border border-line bg-surface-2 px-3 py-2.5">
      <div className="flex flex-wrap items-center gap-2">
        <a href={telHref(value.phone)} aria-label={say(words, "cb.call", { number: shown })} className="inline-flex min-h-11 items-center gap-2 text-base font-semibold text-brand-text [overflow-wrap:anywhere]">
          <Phone aria-hidden="true" className="size-4" />
          <span lang="en" dir="ltr">
            {shown}
          </span>
        </a>
        <button
          type="button"
          className="inline-flex min-h-11 items-center rounded-md border border-line px-3 text-sm font-semibold"
          onClick={() => void copyToClipboard(value.phone).then((ok) => setState(ok ? "copied" : "failed"))}
        >
          {say(words, state === "copied" ? "lsrc.copied" : "lsrc.copy")}
        </button>
      </div>
      {state === "failed" ? (
        <p role="alert" className="text-sm text-red-text">
          {say(words, "cb.copyfail")}
        </p>
      ) : null}
      <p className="text-sm text-muted">{say(words, value.hungUp ? "cb.kept.hungup" : "cb.kept", { date: until })}</p>
      {value.onDoNotCall ? (
        <p role="note" data-part="callback-dnc" className="rounded-md bg-amber-bg px-3 py-2 text-sm font-semibold text-amber-text">
          {say(words, "cb.dnc")}
        </p>
      ) : null}
    </div>
  );
}
