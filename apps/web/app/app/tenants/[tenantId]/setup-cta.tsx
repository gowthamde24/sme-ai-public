import type { ReactNode } from "react";

import { typicalMinutes } from "@/components/v2/app/setup/guided-logic";
import { SetupCta } from "@/components/v2/app/today/v6/day-one/SetupCta";
import { wordsFor } from "@/i18n/app-words";
import type { Lang } from "@/i18n/lang";

import type { SetupProgress } from "./setup-progress";

/**
 * Guided setup v1 (owner 22 Dec 2026): "Set up your assistant, about N minutes" as the first thing on Today, for the Owner of a NEW shop who has neither finished nor skipped the guided setup. "New" is decided from what
 * the server reads, the day-one checklist's own facts: the business has no name of its own yet (`shop`) or nothing in what it sells (`catalogue`). Facts that could not be read (`done` null) draw nothing. How far the
 * Owner got is the guided setup's cookie (setup-progress.ts): `started` says "Continue setup"; `done` or `skipped` draw nothing (the knows card takes over). N is counted in guided-logic.ts (`typicalMinutes`).
 */
export function setupCtaOf({ owner, done, progress, catalogue, lang, base }: { owner: boolean; done: Partial<Record<string, boolean>> | null; progress: SetupProgress; catalogue: boolean; lang: Lang; base: string }): ReactNode {
  if (!owner || done === null || progress === "done" || progress === "skipped") return null;
  if (done.shop === true && done.catalogue === true) return null;
  const w = wordsFor(lang, ["gs.cta."]);
  const label = progress === "started" ? (w["gs.cta.continue"] ?? "") : (w["gs.cta.start"] ?? "").replace("{n}", String(typicalMinutes(catalogue)));
  return <SetupCta href={`${base}/setup`} label={label} sub={w["gs.cta.sub"] ?? ""} />;
}
