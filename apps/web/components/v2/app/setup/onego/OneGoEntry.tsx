"use client";

import { useRouter } from "next/navigation";
import * as React from "react";

import type { Lang } from "@/i18n/lang";

import { makeT, type Words } from "../../words";
import type { OneGoActions, ProfileNow } from "./logic";
import type { OneGoStart as OneGoStartType } from "./OneGoStart";

// "Talk once, confirm" is a chunk of its own (its review page, the edit boxes, the voice typing, the "knows" list): the /setup page's first script holds only this small file, and Today never loads either.
// `preloadOneGo` lets a test (or a caller that knows) have it ready.
let loaded: typeof OneGoStartType | null = null;
export function preloadOneGo(): Promise<void> {
  return import("./OneGoStart").then((m) => {
    loaded = m.OneGoStart;
  });
}

// For this tab (until a reload): the workspaces whose API answered that it has no draft, and those whose "one go" was finished here. Moving between the guided steps draws the first screen again; neither comes back.
const gone = new Set<string>();
const finished = new Set<string>();
/** Tests only: forget both. */
export function resetOneGoEntry(): void {
  gone.clear();
  finished.clear();
}

type Props = { tenantId: string; base: string; lang: Lang; /** `wordsFor(lang, ONEGO_WORDS)` */ words: Words; actions: OneGoActions; profile?: ProfileNow | null; hasCatalogue?: boolean; /** the Owner (an Admin sets no amounts) */ owner?: boolean };

/**
 * The "one go" start in the guided setup's first screen (`data-slot="onego-start"`, SetupWizard.tsx), above the step-by-step questions, which stay as they are: "Next" goes on one question at a time. Finishing it takes it away and reads
 * the page again, so the questions after it show what was just saved. When the API turns out to have no draft (an older API: 404), it goes away with one plain line and the step-by-step questions are the way.
 */
export function OneGoEntry({ tenantId, base, lang, words, actions, profile = null, hasCatalogue = false, owner = true }: Props) {
  const router = useRouter();
  const t = makeT(words);
  const [Start, setStart] = React.useState<typeof OneGoStartType | null>(() => loaded);
  const [state, setState] = React.useState<"open" | "gone" | "done">(() => (gone.has(tenantId) ? "gone" : finished.has(tenantId) ? "done" : "open"));
  const [toldGone, setToldGone] = React.useState(false);
  React.useEffect(() => {
    if (Start || state !== "open") return;
    let live = true;
    void preloadOneGo().then(() => live && setStart(() => loaded));
    return () => {
      live = false;
    };
  }, [Start, state]);

  if (state !== "open")
    return toldGone ? (
      <p role="status" data-part="onego-gone" className="m-0 text-left text-base text-muted">
        {t("og.err.unavailable")}
      </p>
    ) : null;
  if (!Start) return null;
  return (
    <div className="flex min-w-0 flex-col items-stretch gap-4 text-left">
      <Start
        base={base}
        lang={lang}
        words={words}
        actions={actions}
        profile={profile}
        hasCatalogue={hasCatalogue}
        owner={owner}
        onUnavailable={() => {
          gone.add(tenantId);
          setToldGone(true);
          setState("gone");
        }}
        onDone={() => {
          finished.add(tenantId);
          setState("done");
          router.refresh();
        }}
      />
      <p data-part="onego-or" className="m-0 border-t border-line pt-4 text-base text-muted">
        {t("og.or.steps")}
      </p>
    </div>
  );
}
