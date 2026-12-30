"use client";

import { usePathname } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { word, type Labels } from "../labels";
import { pageMain } from "../ui";
import { useLabels } from "./labels-context";

/** After this long a skeleton adds a sentence: slow is not the same as stuck. */
export const SLOW_AFTER_MS = 8000;

/**
 * What a page shows while its data is on the way (job BW; app/app/loading.tsx): the shape of a page (a title, a line, three cards) in the page's own colours, so the frame never jumps. It is announced once
 * ("Loading…"), pulses only for people who have not asked for reduced motion, and after eight seconds says that it is taking longer than usual and that it is still trying.
 */
/** The shape a page has (job fast-taps): `cards` is the general one; `list` a title, a row of filters and rows; `split` a list with the open item beside it (from a laptop up); `form` stacked sections. */
export type SkeletonShape = "cards" | "list" | "split" | "form";

export function PageSkeleton({ labels: given, shape = "cards", children }: { labels?: Labels; shape?: SkeletonShape; /** The shapes, drawn on the server (SkeletonShapes): this frame only says which one is shown. */ children?: ReactNode }) {
  const inFrame = useLabels();
  const labels = given ?? inFrame;
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setSlow(true), SLOW_AFTER_MS);
    return () => clearTimeout(t);
  }, []);
  return (
    <main className={`group ${pageMain}`} aria-busy="true" data-skeleton="" data-shape={shape}>
      <p role="status" className="sr-only">
        {slow ? word(labels, "robust.slow", "This is taking longer than usual. Still trying.") : word(labels, "robust.loading", "Loading…")}
      </p>
      <div aria-hidden="true">{children}</div>
      {slow ? (
        <p aria-hidden="true" className="mt-6 text-base text-muted">
          {word(labels, "robust.slow", "This is taking longer than usual. Still trying.")}
        </p>
      ) : null}
    </main>
  );
}

const LIST = "review lead-desk visits outbox";
const FORM = "settings my-assistant phone-number billing";
export function shapeOf(pathname: string | null): SkeletonShape {
  // "", "app", "tenants", <workspace>, <page>, <what is under the page>: Calls and Conversations keep their shape under them (an open call or chat); the others only for the page itself
  const [, , , , page = "", under = ""] = (pathname ?? "").split("/");
  return page === "calls" || page === "chats" ? "split" : under ? "cards" : LIST.split(" ").includes(page) ? "list" : FORM.split(" ").includes(page) ? "form" : "cards";
}

/**
 * The frame of `app/app/tenants/[tenantId]/loading.tsx` (job fast-taps): ONE boundary for the workspace, so a tap from one page to another shows a frame, while opening a call or a chat inside Calls or Conversations does not
 * (a boundary of its own around those two pages blanked the list and lost the scroll whenever one was opened or closed). It adds no boundary: it only chooses what the fallback looks like.
 */
export function RouteSkeleton({ children }: { children?: ReactNode }) {
  return <PageSkeleton shape={shapeOf(usePathname())}>{children}</PageSkeleton>;
}
