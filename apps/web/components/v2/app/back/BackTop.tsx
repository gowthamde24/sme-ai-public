import { backTarget } from "@/lib/nav/back-parent";

import { type Words } from "../words";

import { BackTopLive } from "./BackTopLive";

/**
 * "← Back to <page>" at the top-left of a sub-page: one pattern for every sub-page and edit screen. The server draws the FIRST paint from the path the layout read (the table in lib/nav/back-parent.ts: a top-level page, or a
 * page that draws its own back link, has no entry and shows nothing); BackTopLive then follows the address bar, because the layout is not rendered again when the person moves to another page (see there).
 */
export function BackTop({ path, base, words }: { path: string | null; base: string; words?: Words }) {
  return <BackTopLive initialPath={path} initial={backTarget(path)} base={base} words={words} />;
}
