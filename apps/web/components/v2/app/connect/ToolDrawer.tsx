"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import * as React from "react";
import type { ReactNode } from "react";

import type { Card } from "@/lib/api/crm-push";

import { ConnectorCard } from "../connectors/ConnectorCard";
import type { ConnectorActions } from "../connectors/actions";
import { btnQuiet } from "../ui";
import { makeT, type Words } from "../words";
import type { SetupBox } from "./SetUpForMe";

/**
 * ONE TOOL in place, with its whole job, over the "Connect your tools" list (owner, 6 Dec 2026: Change must not jump to another page): a panel from the right on a laptop, the whole screen on a phone. It holds exactly the card of that tool
 * (state, connect again, the pull switch, Advanced, Test, the delivery log, Disconnect, Have us set it up) and a Close that returns to the list. The address carries `?tool=<tool>` so a reload and the back button work.
 * A dialog: the focus goes in, Escape closes, the page behind does not scroll. Only data and server actions arrive as props.
 */
export function ToolDrawer({ words, title, card, events, actions, readOnly, setup, inSlot = null, closeHref }: { words: Words; /** the tool's name */ title: string; /** the tool's connector card (the job of sending results), when it has one */ card: Card | null; events: readonly string[]; actions: ConnectorActions; readOnly: boolean; setup: SetupBox | null; /** the job of bringing leads in, drawn on the server (a step screen or a lead-source card), when the tool has one that is not the card's own pull */ inSlot?: ReactNode; closeHref: string }) {
  const t = makeT(words);
  const router = useRouter();
  const closeRef = React.useRef<HTMLAnchorElement>(null);
  React.useEffect(() => {
    closeRef.current?.focus();
    const before = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") router.push(closeHref);
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = before;
      document.removeEventListener("keydown", onKey);
    };
  }, [router, closeHref]);
  return (
    <div className="fixed inset-0 z-50 flex justify-end" data-part="tool-drawer" data-tool={card?.type ?? "lead"}>
      <Link href={closeHref} aria-hidden="true" tabIndex={-1} className="hidden flex-1 bg-ink/40 sm:block" data-part="tool-drawer-backdrop" />
      <section role="dialog" aria-modal="true" aria-label={title} className="flex h-dvh w-full flex-col overflow-y-auto bg-bg shadow-xl sm:max-w-[560px] sm:border-l sm:border-line">
        <div className="sticky top-0 z-10 flex items-center justify-between gap-3 border-b border-line bg-bg px-4 py-2.5">
          <span lang="en" className="truncate text-[15px] font-semibold text-ink">
            {title}
          </span>
          <Link ref={closeRef} href={closeHref} className={`${btnQuiet} shrink-0`}>
            {t("cx.drawer.close")}
          </Link>
        </div>
        <div className="flex flex-col gap-6 p-4">
          {inSlot ? (
            <section aria-labelledby="cx-sec-in" data-part="panel-in">
              {card ? (
                <h2 id="cx-sec-in" className="m-0 mb-3 text-[17px] font-semibold text-ink">
                  {t("cx.sec.in")}
                </h2>
              ) : null}
              {inSlot}
            </section>
          ) : null}
          {card ? (
            <section aria-labelledby={inSlot ? "cx-sec-out" : undefined} data-part="panel-out">
              {inSlot ? (
                <h2 id="cx-sec-out" className="m-0 mb-3 text-[17px] font-semibold text-ink">
                  {t("cx.sec.out")}
                </h2>
              ) : null}
              <ul className="m-0 flex list-none flex-col gap-3 p-0">
                <ConnectorCard card={card} words={words} events={events} actions={actions} readOnly={readOnly} open onToggle={() => undefined} setup={setup} inPanel />
              </ul>
            </section>
          ) : null}
        </div>
      </section>
    </div>
  );
}
