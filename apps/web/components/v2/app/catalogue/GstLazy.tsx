"use client";

import * as React from "react";

import type { GstSummary } from "@/lib/api/prices";
import type { GstRun } from "./GstQuestion";
import type { Words } from "../words";

const Card = React.lazy(() => import("./GstQuestion").then((m) => ({ default: m.GstQuestion })));

/** The GST card loads after the page is up (its code is not part of the price page's first-visit JavaScript: the route has a budget). Until it is there a card of the same height stands in its place, so nothing jumps. */
export function GstLazy(props: { words: Words; run: GstRun; canSave: boolean; securityHref: string; summary?: GstSummary | null }) {
  return (
    <React.Suspense fallback={<section aria-busy="true" data-part="gst-loading" className="mb-6 min-h-[17.5rem] rounded-xl border border-line bg-surface max-md:min-h-[19rem]" />}>
      <Card {...props} />
    </React.Suspense>
  );
}
