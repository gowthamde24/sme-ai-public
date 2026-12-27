"use client";

import { useRouter } from "next/navigation";
import * as React from "react";

import type { OwnNumber } from "@/lib/phone-picker/types";

/**
 * A number that is being set up shows its new state by itself: it is asked again every 3 seconds, every 10 while it waits for the verification (the worker marks it within minutes), and every 30 while the phone network
 * switches it on or our team looks at it, which can take hours (C1, 18 Dec 2026). The page is read again only when something changed. Draws nothing.
 */
export function SetupWatch({ own, poll }: { own: OwnNumber; poll: (number?: string) => Promise<OwnNumber | null> }) {
  const router = useRouter();
  const { number, state } = own;
  const hint = own.readyHint ?? null;
  const takes = own.takesRealCalls;
  React.useEffect(() => {
    if (state !== "getting_ready" && state !== "kyc_pending") return;
    const every = state === "kyc_pending" ? 10_000 : hint === "activation_pending" || hint === "we_are_on_it" ? 30_000 : 3000;
    const id = setInterval(
      () =>
        void poll(number).then(
          (n) => {
            if (n && n.number === number && (n.state !== state || (n.readyHint ?? null) !== hint || n.takesRealCalls !== takes)) router.refresh();
          },
          () => undefined, // a lost connection: asked again at the next turn
        ),
      every,
    );
    return () => clearInterval(id);
  }, [number, state, hint, takes, poll, router]);
  return null;
}
