import type { ReactNode } from "react";

import type { AnswerWord } from "@/lib/assistant-status/answer-word";

import type { Words } from "../../words";
import type { DayOneActions } from "./day-one/DayOne";
import type { StepView } from "./day-one/steps";
import type { Working } from "./lower-data";
import type { ResultsView } from "./results-data";

/** A call that is live now, as the page read it from the calls list (the same reader as the Calls page's live strip): who, and how long it has gone on. */
export type LiveCallSeed = { id: string; who: string; elapsedS: number };

/** What the day-one checklist is given (the page decides everything; the checklist only draws). */
export type DayOneIn = { name: string; steps: StepView[]; canGoLive: boolean; missing: ("business_name" | "phone_number")[]; actions: DayOneActions; helpHref: string; testCallHref: string; /** FIRST_DAY_OPEN: the open layout of the page (no ring, no cards) */ open?: boolean };

/**
 * What the page gives Today for the design system v6 (DESIGN_V6): the words, the language's name, the business name and language, today's calls (the start times, for "Your day"; null = not known), the approved job, this week's results, a made-up live call (staging only), the day-one checklist
 * (or null) and the "Finish setup" chip (or null). Today's own data (the cards, the visits, the new leads) is read inside TodayView, where it already is.
 */
export type V6In = {
  words: Words;
  language: string;
  /** The business's own language code (its profile's first language), or null. */
  businessLang: string | null;
  shop: string;
  /** undefined = the tasks could not be read (never drawn as "Nothing is running"); null = nothing running */
  working: Working | null | undefined;
  results: ResultsView;
  dayCalls: string[] | null;
  /** Calls today where the caller asked for a person (status asked_person); null = not known. */
  dayTransferred: number | null;
  /** The calls live now (status live in the calls list); empty = none. */
  liveCalls: LiveCallSeed[];
  mockLive: { caller: string } | null;
  /** "Start demo call" / "End demo call" (a DEMO workspace, Owner and Admin, DEMO_CALL on): the two actions bound to the workspace by the page; null = not offered. */
  demoCall: { start: () => Promise<{ ok: boolean }>; end: () => Promise<{ ok: boolean }> } | null;
  dayOne: DayOneIn | null;
  /** Guided setup v1: the big "Set up your assistant" link, the first thing on Today for a new shop's Owner (null or absent: none). A server-drawn link. */
  setupCta?: ReactNode;
  chip: ReactNode;
  /** the "Get started" card under the band (steps left, not hidden), or null */
  started?: ReactNode;
  /** what the phone assistant knows and what is missing (Owner and Admin), or null when all is known or it cannot be told */
  knows?: ReactNode;
  /** the morning part (C1's today-morning.md: the blockers, the numbers with yesterday's, what is coming up today, the credits), or null where the API has no morning page */
  morning?: ReactNode;
  /** JOBS: the "Running now" section (jobs as compact rows), drawn under Needs you; null = JOBS is off. */
  jobs?: ReactNode;
  /** TODAY_OPEN: the open look of Today (bare category icons, one orange action per row, no boxes for empty notes) */
  open?: boolean;
  /** What the band's header says about answering (`answerWord` of the assistant's status); absent = "Ready to answer". */
  answer?: AnswerWord;
};
