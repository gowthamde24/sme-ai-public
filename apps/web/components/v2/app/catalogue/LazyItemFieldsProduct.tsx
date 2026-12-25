"use client";

import { Suspense, lazy, type ComponentProps } from "react";

const Inner = lazy(() => import("./ItemFieldsProduct").then((m) => ({ default: m.ItemFieldsProduct })));

/** `ItemFieldsProduct` as its own lazy chunk, like the saree's form (the route's first-visit JavaScript has a budget). Same props. */
export function ItemFieldsProduct(props: ComponentProps<typeof Inner>) {
  return (
    <Suspense fallback={null}>
      <Inner {...props} />
    </Suspense>
  );
}
