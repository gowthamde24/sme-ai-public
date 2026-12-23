import type { ReactNode } from "react";

import { typicalMinutes } from "@/components/v2/app/setup/guided-logic";
import { SetupCta } from "@/components/v2/app/today/v6/day-one/SetupCta";
import { wordsFor } from "@/i18n/app-words";
import type { Lang } from "@/i18n/lang";
import type { Knows, KnowsKey } from "@/lib/api/assistant-knows";

import type { SetupProgress } from "./setup-progress";

/**
 * Guided setup v1 (owner 22 Dec 2026): "Set up your assistant, about N minutes" as the first thing on Today, for the Owner of a NEW shop who has neither finished nor skipped the guided setup. "New" is decided from what
 * the server reads, the day-one checklist's own facts: the business has no name of its own yet (`shop`) or nothing in what it sells (`catalogue`). Facts that could not be read (`done` null) draw nothing. How far the
 * Owner got is the guided setup's cookie (setup-progress.ts): `started` says "Continue setup"; `done` or `skipped` draw nothing (the knows card takes over). N is counted in guided-logic.ts (`typicalMinutes`).
 * Safe saves (23 Dec): when the assistant's knows answer is there (the read Today already makes), IT decides: the button is drawn until the name, what the shop sells (price lists count: C1's `sells` counts priced rows
 * too) and the hours are all known; a filled shop with no catalogue items never sees it. Knows unreadable = the day-one facts as before.
 */
const FILLED: readonly KnowsKey[] = ["name_town", "sells", "hours"];
export function setupCtaOf({ owner, done, progress, catalogue, lang, base, knows = null }: { owner: boolean; done: Partial<Record<string, boolean>> | null; progress: SetupProgress; catalogue: boolean; lang: Lang; base: string; knows?: Knows | null }): ReactNode {
  if (!owner || progress === "done" || progress === "skipped") return null;
  if (knows?.available) {
    if (FILLED.every((k) => knows.items.some((i) => i.key === k && i.known))) return null;
  } else if (done === null || (done.shop === true && done.catalogue === true)) return null;
  const w = wordsFor(lang, ["gs.cta."]);
  const label = progress === "started" ? (w["gs.cta.continue"] ?? "") : (w["gs.cta.start"] ?? "").replace("{n}", String(typicalMinutes(catalogue)));
  return <SetupCta href={`${base}/setup`} label={label} sub={w["gs.cta.sub"] ?? ""} />;
}
