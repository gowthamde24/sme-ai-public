"use client";

import { useEffect, useState } from "react";

import { word, type Labels } from "../labels";
import { pageMain } from "../ui";
import { useLabels } from "./labels-context";

/** After this long a skeleton adds a sentence: slow is not the same as stuck. */
export const SLOW_AFTER_MS = 8000;

const bar = "rounded-lg bg-surface-2 motion-safe:animate-pulse";

/**
 * What a page shows while its data is on the way (job BW; app/app/loading.tsx): the shape of a page (a title, a line, three cards) in the page's own colours, so the frame never jumps. It is announced once
 * ("Loading…"), pulses only for people who have not asked for reduced motion, and after eight seconds says that it is taking longer than usual and that it is still trying.
 */
/** The shape a page has (job fast-taps, 30 Dec 2026): `cards` is the general one; `list` a title, a row of filters and rows; `split` a list with the open item beside it (from a laptop up); `form` stacked sections. */
export type SkeletonShape = "cards" | "list" | "split" | "form";

function ListRows({ n = 6 }: { n?: number }) {
  return (
    <div className="flex flex-col gap-2">
      {Array.from({ length: n }, (_, i) => (
        <div key={i} className="flex items-center gap-3 rounded-xl border border-line bg-surface p-3">
          <div className={`${bar} size-10 shrink-0 rounded-full`} />
          <div className="flex min-w-0 flex-1 flex-col gap-2">
            <div className={`${bar} h-4 w-1/2`} />
            <div className={`${bar} h-3 w-4/5`} />
          </div>
          <div className={`${bar} hidden h-4 w-12 sm:block`} />
        </div>
      ))}
    </div>
  );
}

function Shaped({ shape }: { shape: SkeletonShape }) {
  if (shape === "list" || shape === "split") {
    return (
      <div className="flex flex-col gap-4">
        <div className={`${bar} h-10 w-2/3 max-w-sm`} />
        <div className="flex gap-2">
          {[0, 1, 2].map((i) => (
            <div key={i} className={`${bar} h-9 w-20 rounded-full`} />
          ))}
        </div>
        {shape === "split" ? (
          <div className="grid gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
            <ListRows />
            <div className="hidden flex-col gap-3 rounded-xl border border-line bg-surface p-5 lg:flex">
              <div className={`${bar} h-6 w-1/2`} />
              <div className={`${bar} h-4 w-full`} />
              <div className={`${bar} h-4 w-5/6`} />
              <div className={`${bar} h-24 w-full`} />
            </div>
          </div>
        ) : (
          <ListRows />
        )}
      </div>
    );
  }
  if (shape === "form") {
    return (
      <div className="flex flex-col gap-4">
        <div className={`${bar} h-10 w-2/3 max-w-sm`} />
        {[0, 1, 2].map((i) => (
          <div key={i} className="flex flex-col gap-3 rounded-xl border border-line bg-surface p-5">
            <div className={`${bar} h-5 w-1/3`} />
            <div className={`${bar} h-11 w-full`} />
            <div className={`${bar} h-11 w-full`} />
          </div>
        ))}
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-4">
      <div className={`${bar} h-10 w-2/3 max-w-sm`} />
      <div className={`${bar} h-5 w-full max-w-xl`} />
      <div className="mt-2 grid gap-4 md:grid-cols-2">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="flex flex-col gap-3 rounded-xl border border-line bg-surface p-5">
            <div className={`${bar} h-6 w-1/2`} />
            <div className={`${bar} h-4 w-full`} />
            <div className={`${bar} h-4 w-5/6`} />
            <div className={`${bar} h-10 w-1/3`} />
          </div>
        ))}
      </div>
    </div>
  );
}

export function PageSkeleton({ labels: given, shape = "cards" }: { labels?: Labels; shape?: SkeletonShape }) {
  const inFrame = useLabels();
  const labels = given ?? inFrame;
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setSlow(true), SLOW_AFTER_MS);
    return () => clearTimeout(t);
  }, []);
  return (
    <main className={pageMain} aria-busy="true" data-skeleton="">
      <p role="status" className="sr-only">
        {slow ? word(labels, "robust.slow", "This is taking longer than usual. Still trying.") : word(labels, "robust.loading", "Loading…")}
      </p>
      <div aria-hidden="true">
        <Shaped shape={shape} />
      </div>
      {slow ? (
        <p aria-hidden="true" className="mt-6 text-base text-muted">
          {word(labels, "robust.slow", "This is taking longer than usual. Still trying.")}
        </p>
      ) : null}
    </main>
  );
}
