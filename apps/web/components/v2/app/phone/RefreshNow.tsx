"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { btnQuiet } from "@/components/v2/app/ui";

/**
 * "Refresh" on the Phone numbers page (owner, 17 Dec 2026: after verifying the business or buying a number, the page should show it without a full reload). It asks the server to draw the page again
 * (router.refresh: the numbers, the business check and the lines are read again; what is typed in a form stays), then says "Updated just now". Nothing is changed anywhere.
 */
export function RefreshNow({ label, working, done }: { label: string; working: string; done: string }) {
  const router = useRouter();
  const [pending, start] = useTransition();
  const [fresh, setFresh] = useState(false);
  return (
    <span className="inline-flex flex-wrap items-center gap-3" data-part="refresh-now">
      <button
        type="button"
        className={btnQuiet}
        disabled={pending}
        onClick={() => {
          setFresh(false);
          start(() => {
            router.refresh();
            setFresh(true);
          });
        }}
      >
        {pending ? working : label}
      </button>
      <span role="status" className="text-sm text-muted">
        {fresh && !pending ? done : ""}
      </span>
    </span>
  );
}
