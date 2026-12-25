"use client";

import { Suspense, lazy, type ComponentProps } from "react";

const Form = lazy(() => import("./CopyForm").then((m) => ({ default: m.CopyForm })));

/** The form as its own chunk, so the route's first JavaScript stays small (per-route budget). Same props as `CopyForm`. */
export function CopyForm(props: ComponentProps<typeof Form>) {
  return (
    <Suspense fallback={<span aria-hidden="true" data-skeleton="" className="jb-skeleton block h-[320px] rounded-xl" />}>
      <Form {...props} />
    </Suspense>
  );
}
