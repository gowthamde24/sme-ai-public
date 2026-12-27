"use client";

import { Suspense, lazy, type ComponentProps } from "react";

const Form = lazy(() => import("./CopyForm").then((m) => ({ default: m.CopyForm })));
const Who = lazy(() => import("./NumbersList").then((m) => ({ default: m.NumbersList })));

/** The form as its own chunk, so the route's first JavaScript stays small (per-route budget). Same props as `CopyForm`. */
export function CopyForm(props: ComponentProps<typeof Form>) {
  return (
    <Suspense fallback={<span aria-hidden="true" data-skeleton="" className="jb-skeleton block h-[320px] rounded-xl" />}>
      <Form {...props} />
    </Suspense>
  );
}

/** The same for "who answers this number" on its card (Phone numbers page): `NumbersList` with `single`. */
export function WhoLine(props: ComponentProps<typeof Who>) {
  return (
    <Suspense fallback={<span aria-hidden="true" data-skeleton="" className="jb-skeleton block h-11 rounded-xl" />}>
      <Who {...props} />
    </Suspense>
  );
}
