"use client";

import dynamic from "next/dynamic";

import type { NeedsYouItem } from "./types";

/**
 * The opened card's sentence in Telugu, Hindi or Kannada (CardSentence) as a chunk of its own: Today's first load does not carry the sentence maker (the route-JS budget, scripts/audit-route-js.mjs). Only a card opened by a press draws it, and English
 * never does (it shows the API's sentence at once). While it loads the line is empty (never the English sentence first, then another); if it fails to load, the line is the API's own sentence, as when the words do not know the kind. Tests mock this module
 * to the real component.
 */
function ApiSentence({ item }: { item: NeedsYouItem }) {
  return <>{item.summary}</>;
}
export const CardSentence = dynamic(() => import("./CardSentence").then((m) => m.CardSentence, () => ApiSentence), { ssr: false, loading: () => null });
