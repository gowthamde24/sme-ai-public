"use client";

import { usePathname } from "next/navigation";

import { PageSkeleton, type SkeletonShape } from "./Skeleton";

/** The shape of the page being opened, from its address: Calls and Conversations are a list with the open item beside it, everything else the general frame. */
export function shapeOf(pathname: string | null): SkeletonShape {
  return pathname && /\/(calls|chats)(\/|$)/.test(pathname) ? "split" : "cards";
}

/**
 * The frame of `app/app/tenants/[tenantId]/loading.tsx` (job fast-taps): ONE boundary for the workspace, so a tap from one page to another shows a frame, while opening a call or a chat inside Calls or Conversations does not
 * (a boundary of its own around those two pages blanked the list and lost the scroll whenever one was opened or closed). It adds no boundary: it only chooses what the fallback looks like.
 */
export function RouteSkeleton() {
  return <PageSkeleton shape={shapeOf(usePathname())} />;
}
