"use client";

import { usePathname } from "next/navigation";

import { PageSkeleton, type SkeletonShape } from "./Skeleton";

/**
 * The shape of the page being opened, from its address (the part after the workspace): Calls and Conversations, and what opens inside them, are a list with the open item beside it; Leads, Lead desk, Visits and Outbox a list; Settings, My assistant,
 * Phone number and Billing (the page itself, not what is under it) stacked sections; everything else the general frame.
 */
export function shapeOf(pathname: string | null): SkeletonShape {
  const rest = (pathname ?? "").replace(/^\/app\/tenants\/[^/]+/, "").replace(/\/+$/, "");
  if (/^\/(calls|chats)(\/|$)/.test(rest)) return "split";
  if (/^\/(review|lead-desk|visits|outbox)$/.test(rest)) return "list";
  if (/^\/(settings|my-assistant|phone-number|billing)$/.test(rest)) return "form";
  return "cards";
}

/**
 * The frame of `app/app/tenants/[tenantId]/loading.tsx` (job fast-taps): ONE boundary for the workspace, so a tap from one page to another shows a frame, while opening a call or a chat inside Calls or Conversations does not
 * (a boundary of its own around those two pages blanked the list and lost the scroll whenever one was opened or closed). It adds no boundary: it only chooses what the fallback looks like.
 */
export function RouteSkeleton() {
  return <PageSkeleton shape={shapeOf(usePathname())} />;
}
