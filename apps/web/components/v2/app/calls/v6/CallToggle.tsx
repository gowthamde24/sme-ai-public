"use client";

import { IntentLink as Link } from "../../NavGroups"; // (no automatic prefetch: this screen refreshes itself while a call is live, and every refresh would ask for every Link in sight again)
import { useRouter } from "next/navigation";
import * as React from "react";

import { btnQuiet } from "../../ui";
import { quietButton } from "@/components/v2/quiet-button";

/** The call whose row gets the focus after the next draw (opening and closing change the address, so the page is drawn again). Set only by a press in this browser, used once. */
let pressed: string | null = null;

/** Brings an opened call's row to the top when it (or most of what opened under it) is out of sight: a link from Today, a notification or a chat, or a row low on the screen. */
function bring(el: HTMLElement | null) {
  const row = el?.closest<HTMLElement>("[data-call]");
  if (!row) return;
  const { top } = row.getBoundingClientRect();
  if (top < 47 || top > window.innerHeight * 0.4) row.scrollIntoView?.({ block: "start" });
}

/**
 * The button of one call's row (owner, 27 Dec 2026): a press opens the call under its row, a second press closes it. Its stretched area covers the whole row. The open call is in the address (`/calls/<id>`), so a link, a reload and Back work as before.
 */
export function CallToggle({ id, open, href, className, children }: { id: string; open: boolean; href: string; className: string; children: React.ReactNode }) {
  const router = useRouter();
  const [busy, start] = React.useTransition();
  const ref = React.useRef<HTMLButtonElement>(null);
  React.useEffect(() => {
    if (pressed === id) {
      pressed = null;
      ref.current?.focus({ preventScroll: true });
    }
    if (open) bring(ref.current);
  }, [id, open]);
  return (
    <button
      ref={ref}
      type="button"
      data-part="call-toggle"
      aria-expanded={open}
      aria-controls={open ? `call-open-${id}` : undefined}
      aria-busy={busy || undefined}
      onClick={() => {
        pressed = id;
        start(() => router.push(href, { scroll: false }));
      }}
      className={`${className} aria-busy:opacity-60`}
    >
      {children}
    </button>
  );
}

/** "Close" inside the opened call: back to the list, the focus on the row it was opened from. */
export function CallClose({ id, href, children }: { id: string; href: string; children: React.ReactNode }) {
  const router = useRouter();
  const [busy, start] = React.useTransition();
  return (
    <button
      type="button"
      data-part="call-close"
      disabled={busy}
      onClick={() => {
        pressed = id;
        start(() => router.push(href, { scroll: false }));
      }}
      className={quietButton}
    >
      {children}
    </button>
  );
}

/** A link to another call of the same person: it opens there, with the focus on its row. */
export function CallJump({ id, href, children }: { id: string; href: string; children: React.ReactNode }) {
  return (
    <Link href={href} scroll={false} prefetch={false} onClick={() => (pressed = id)} className={quietButton}>
      {children}
    </Link>
  );
}

/** The rows after the first ones, behind "Show more". They start shown when the open call, or the one just closed, is among them (`ids`): its row must not vanish. */
export function MoreRows({ ids, openId, more, less, children }: { ids: readonly string[]; openId: string | null; more: string; less: string; children: React.ReactNode }) {
  const [all, setAll] = React.useState(() => ids.includes(openId ?? "") || ids.includes(pressed ?? ""));
  return (
    <>
      {all ? <ul className="m-0 flex list-none flex-col p-0">{children}</ul> : null}
      <button type="button" data-part="calls-show-more" aria-expanded={all} onClick={() => setAll((v) => !v)} className={`${quietButton} mt-3`}>
        {all ? less : more}
      </button>
    </>
  );
}

/** Wraps the Calls table so a long page (50 rows) shows the first batch (20 rows) and reveals the next ones in place on "Show more"; the rows stay drawn by the server. The batch of the open (or just closed) call starts shown. */
export function CallsTablePager({ caption, head, first, batches, ids, openId, moreLabel }: { caption: string; head: React.ReactNode; first: React.ReactNode; batches: readonly React.ReactNode[]; ids: readonly (readonly string[])[]; openId: string | null; moreLabel: string }) {
  const [open, setOpen] = React.useState(() => ids.findIndex((b) => b.includes(openId ?? "") || b.includes(pressed ?? "")) + 1);
  const remaining = ids.slice(open).reduce((sum, b) => sum + b.length, 0);
  return (
    <div className="overflow-clip rounded-xl border border-line bg-surface shadow-[var(--v2-shadow)]" data-part="calls-table">
      <table className="block w-full border-collapse text-[13.5px] md:table">
        <caption className="sr-only">{caption}</caption>
        {head}
        {first}
        {batches.slice(0, open)}
      </table>
      {remaining > 0 ? (
        <div className="flex justify-center border-t border-line p-3">
          <button type="button" onClick={() => setOpen((n) => n + 1)} className={btnQuiet} data-part="calls-show-more">
            {moreLabel} ({remaining})
          </button>
        </div>
      ) : null}
    </div>
  );
}
