"use client";

import { Info, Phone } from "lucide-react";
import * as React from "react";

import { quietButton } from "@/components/v2/quiet-button";
import { copyToClipboard } from "@/components/v2/app/lead-desk/CopyBox";
import { say, type TodayWords } from "@/components/v2/app/today/today-words";
import { phoneForReading, telHref, type CallBackField } from "@/lib/calls/call-back";

/**
 * The number of someone who asked to be called back (C1's caller-number.md, 1 Dec 2026), on Today's person items and on the call page. Drawn only for the Owner, Admin and Sales (the API sends the field to nobody else).
 * - `value` undefined: the API did not send the field: nothing is drawn.
 * - a number: the tap-to-call link, Copy, and one line saying why it is kept and when it goes; a warning when the number is on the do-not-contact list.
 * - `compact` (the opened call on the Calls page, 27 Dec 2026): the number as text, Call and Copy as buttons, and the line on how long it is kept behind a small "i" button. The do-not-contact warning is never hidden.
 * - null: where the call raised a to-do (`todo`), one line saying there is no number; elsewhere nothing.
 * The number is only ever in the link and the text; it is not logged, put in a title or kept anywhere by this part. Marking the call done (the existing button) makes the API send null, so the number leaves with the next draw.
 */
export function CallBackBox({ words, value, todo, lang, compact = false, held = false }: { compact?: boolean; /** "Did they ask not to be called?" is still open on this call (C1 refusal_check, 28 Dec 2026): the number is shown without a Call button or link, and the note says it is kept until the question is answered */ held?: boolean; words: TodayWords; value: CallBackField; todo: boolean; lang: string }) {
  const [state, setState] = React.useState<"idle" | "copied" | "failed">("idle");
  const [why, setWhy] = React.useState(false);
  const noteId = React.useId();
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
  const kept = say(words, held ? "cb.kept.held" : value.hungUp ? "cb.kept.hungup" : "cb.kept", { date: until });
  const copy = (
    <button type="button" className={compact ? quietButton : "inline-flex min-h-11 items-center rounded-md border border-line px-3 text-sm font-semibold"} onClick={() => void copyToClipboard(value.phone).then((ok) => setState(ok ? "copied" : "failed"))}>
      {say(words, state === "copied" ? "lsrc.copied" : "lsrc.copy")}
    </button>
  );
  return (
    <div data-part="callback" className="flex flex-col gap-2 rounded-lg border border-line bg-surface-2 px-3 py-2.5">
      {compact ? (
        <>
          <div className="flex items-center justify-between gap-2">
            <span lang="en" dir="ltr" className="text-base font-semibold text-ink">
              {shown}
            </span>
            <button type="button" aria-label={say(words, "calls6.num.why")} aria-expanded={why} aria-controls={why ? noteId : undefined} onClick={() => setWhy((v) => !v)} className="inline-flex size-11 shrink-0 items-center justify-center rounded-xl text-muted hover:bg-surface">
              <Info aria-hidden="true" className="size-4" />
            </button>
          </div>
          <div className="flex flex-wrap gap-2">
            {held ? null : (
              <a href={telHref(value.phone)} aria-label={say(words, "cb.call", { number: shown })} className={quietButton}>
                <Phone aria-hidden="true" className="size-4" />
                {say(words, "calls6.num.call")}
              </a>
            )}
            {copy}
          </div>
        </>
      ) : (
      <div className="flex flex-wrap items-center gap-2">
        {held ? (
          <span lang="en" dir="ltr" className="text-base font-semibold text-ink">
            {shown}
          </span>
        ) : (
          <a href={telHref(value.phone)} aria-label={say(words, "cb.call", { number: shown })} className="inline-flex min-h-11 items-center gap-2 text-base font-semibold text-brand-text [overflow-wrap:anywhere]">
            <Phone aria-hidden="true" className="size-4" />
            <span lang="en" dir="ltr">
              {shown}
            </span>
          </a>
        )}
        {copy}
      </div>
      )}
      {state === "failed" ? (
        <p role="alert" className="text-sm text-red-text">
          {say(words, "cb.copyfail")}
        </p>
      ) : null}
      {compact && !why ? null : <p id={noteId} className="m-0 text-sm text-muted">{kept}</p>}
      {value.onDoNotCall ? (
        <p role="note" data-part="callback-dnc" className="rounded-md bg-amber-bg px-3 py-2 text-sm font-semibold text-amber-text">
          {say(words, "cb.dnc")}
        </p>
      ) : null}
    </div>
  );
}
