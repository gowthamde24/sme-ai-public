"use client";

import { Suspense, lazy, type ComponentProps } from "react";

const Inner = lazy(() => import("./ItemFieldsClassic").then((m) => ({ default: m.ItemFieldsClassic })));

/** `ItemFieldsClassic` as its own lazy chunk (without JOBS only; a saree route's first-visit JavaScript has a budget). Same props. */
export function ItemFieldsClassic(props: ComponentProps<typeof Inner>) {
  return (
    <Suspense fallback={null}>
      <Inner {...props} />
    </Suspense>
  );
}
