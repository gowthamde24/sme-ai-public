"use client";

import { needsSentence } from "@/lib/today-needs-sentence";

import { dayShort } from "../visits/dates";
import { indiaClock, indiaDay } from "./time";
import type { TodayWords } from "./today-words";
import type { NeedsYouItem } from "./types";

/** The sentence of an opened "Needs you" card in the person's own language (Telugu, Hindi, Kannada): made from the app's words (lib/today-needs-sentence), else the API's own sentence. A chunk of its own (LazyCardSentence): only an opened card in another language than English draws it. */
export function CardSentence({ item, words, lang }: { item: NeedsYouItem; words: TodayWords; lang: string }) {
  return <>{needsSentence(item, words, (iso) => `${dayShort(indiaDay(iso), lang)}, ${indiaClock(iso)}`) || item.summary}</>;
}
