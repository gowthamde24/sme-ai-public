"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import * as React from "react";

import type { Card } from "@/lib/api/crm-push";

import { ConnectorCard } from "../connectors/ConnectorCard";
import type { ConnectorActions } from "../connectors/actions";
import { btnQuiet } from "../ui";
import { makeT, type Words } from "../words";
import type { SetupBox } from "./SetUpForMe";

/**
 * ONE tool's card in place, over the "Connect your tools" list (owner, 6 Dec 2026: Change must not jump to another page): a panel from the right on a laptop, the whole screen on a phone. It holds exactly the card of that tool
 * (state, connect again, the pull switch, Advanced, Test, the delivery log, Disconnect, Have us set it up) and a Close that returns to the list. The address carries `?tool=<tool>` so a reload and the back button work.
 * A dialog: the focus goes in, Escape closes, the page behind does not scroll. Only data and server actions arrive as props.
 */
export function ToolDrawer({ words, card, events, actions, readOnly, setup, closeHref }: { words: Words; card: Card; events: readonly string[]; actions: ConnectorActions; readOnly: boolean; setup: SetupBox | null; closeHref: string }) {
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
    <div className="fixed inset-0 z-50 flex justify-end" data-part="tool-drawer" data-tool={card.type}>
      <Link href={closeHref} aria-hidden="true" tabIndex={-1} className="hidden flex-1 bg-ink/40 sm:block" data-part="tool-drawer-backdrop" />
      <section role="dialog" aria-modal="true" aria-label={card.label} className="flex h-dvh w-full flex-col overflow-y-auto bg-bg shadow-xl sm:max-w-[560px] sm:border-l sm:border-line">
        <div className="sticky top-0 z-10 flex items-center justify-between gap-3 border-b border-line bg-bg px-4 py-2.5">
          <span lang="en" className="truncate text-[15px] font-semibold text-ink">
            {card.label}
          </span>
          <Link ref={closeRef} href={closeHref} className={`${btnQuiet} shrink-0`}>
            {t("cx.drawer.close")}
          </Link>
        </div>
        <ul className="m-0 flex list-none flex-col gap-3 p-4">
          <ConnectorCard card={card} words={words} events={events} actions={actions} readOnly={readOnly} open onToggle={() => undefined} setup={setup} inPanel />
        </ul>
      </section>
    </div>
  );
}
