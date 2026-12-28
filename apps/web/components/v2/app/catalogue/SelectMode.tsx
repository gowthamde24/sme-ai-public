"use client";

import * as React from "react";

import { secondary } from "../visits/styles";
import type { SelectLiveProps } from "./SelectLive";

type Live = typeof import("./SelectLive");
const loadLive = (): Promise<Live> => import("./SelectLive");

/**
 * "Select" above the photos and the list (planner, 28 Dec 2026, point 9; the owner: "select multiple products at once and send to customer"). This file is ONLY the first button: the ticks, the bar, the send window and the button
 * afterwards are a separate part (SelectLive), loaded on the first press, because the catalogue route's first-visit JavaScript has a budget (this file is kept as small as it can be). The button says it is loading; a load that fails says so
 * and the same press tries again. `labels` = [the button, the button while loading, the failure], said by the page. Offered to people who may write to customers (`actions` null = not offered).
 */
export function SelectShell({ labels, load = loadLive, children, ...rest }: Omit<SelectLiveProps, "actions"> & { actions: SelectLiveProps["actions"] | null; labels: readonly [string, string, string]; /** for tests: how the other part is loaded */ load?: () => Promise<Live>; children: React.ReactNode }) {
  const [live, setLive] = React.useState<Live | "loading" | "failed" | null>(null);
  const Part = typeof live === "object" ? live?.SelectLive : null;
  return (
    <>
      {!rest.actions ? null : Part ? (
        <Part {...(rest as SelectLiveProps)} />
      ) : (
        <>
          <button type="button" onClick={() => (setLive("loading"), load().then(setLive, () => setLive("failed")))} disabled={live === "loading"} className={`${secondary} self-start`}>
            {labels[live === "loading" ? 1 : 0]}
          </button>
          {live === "failed" ? <p role="alert" className="m-0 text-sm text-red-text">{labels[2]}</p> : null}
        </>
      )}
      {children}
    </>
  );
}
