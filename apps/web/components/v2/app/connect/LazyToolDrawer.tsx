"use client";

import { Suspense, lazy, type ComponentProps } from "react";

const ToolDrawer = lazy(() => import("./ToolDrawer").then((m) => ({ default: m.ToolDrawer })));

/**
 * The side panel as its own chunk (route-JS ceiling): the Connect page's first load does not carry the connector card; the chunk comes only when `?tool=` opens a panel. Only data and server actions arrive as props.
 */
export function LazyToolDrawer(props: ComponentProps<typeof ToolDrawer>) {
  return (
    <Suspense fallback={null}>
      <ToolDrawer {...props} />
    </Suspense>
  );
}
