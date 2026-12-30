"use client";

import { usePathname } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { word } from "../labels";
import { pageMain } from "../ui";
import { useLabels } from "./labels-context";

/** After this long a skeleton adds a sentence: slow is not the same as stuck. */
export const SLOW_AFTER_MS = 8000;

/**
 * What a page shows while its data is on the way (job BW; app/app/loading.tsx): the shape of a page in the page's own colours, so the frame never jumps. It is announced once ("Loading…"), pulses only for people who have not asked for reduced motion, and after
 * eight seconds says that it is taking longer than usual and that it is still trying. The shapes are drawn on the server (SkeletonShapes, job fast-taps); this frame only says which one is shown: `cards` the general one, `list` a title, filters and rows, `split` a
 * list with the open item beside it (from a laptop up), `form` stacked sections, taken from the address (shapeOf) unless one is given. It is the frame of the workspace's ONE boundary (opening a call or a chat inside Calls or Conversations stays inside the page).
 */
export type SkeletonShape = "cards" | "list" | "split" | "form";

export function shapeOf(pathname: string | null): SkeletonShape {
  // "", "app", "tenants", <workspace>, <page>, <what is under the page>: Calls and Conversations keep their shape under them (an open call or chat); the others only for the page itself
  const [, , , , page = "", under = ""] = (pathname ?? "").split("/");
  const only = page + under; // (a page with something under it, such as settings/all, is none of the named pages)
  return page === "calls" || page === "chats" ? "split" : /^(review|lead-desk|visits|outbox)$/.test(only) ? "list" : /^(settings|my-assistant|phone-number|billing)$/.test(only) ? "form" : "cards";
}

export function PageSkeleton({ shape, children }: { shape?: SkeletonShape; /** The shapes (SkeletonShapes). */ children?: ReactNode }) {
  const labels = useLabels();
  const path = usePathname();
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setSlow(true), SLOW_AFTER_MS);
    return () => clearTimeout(t);
  }, []);
  const longer = word(labels, "robust.slow", "This is taking longer than usual. Still trying.");
  return (
    <main className={pageMain} aria-busy="true" data-skeleton="">
      <p role="status" className="sr-only">
        {slow ? longer : word(labels, "robust.loading", "Loading…")}
      </p>
      <div aria-hidden="true" className="group" data-shape={shape ?? shapeOf(path)}>
        {children}
      </div>
      {slow ? (
        <p aria-hidden="true" className="mt-6 text-base text-muted">
          {longer}
        </p>
      ) : null}
    </main>
  );
}
