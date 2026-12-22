import type { AssistantStatus } from "./types";

/**
 * What Today's header says about answering (planner, 18 Dec 2026): "Ready to answer" only while the assistant is live; a shop owner is never told the assistant answers while My assistant says Not live.
 * `ready` = live, or the status cannot be read (the same rule as the checklist: nothing is drawn on a guess); `paused` = paused by the Owner or by support; `line_on` = not live yet but the phone number works;
 * `not_live` = not live yet and no working number. The number works when C1's `phone_number_state` is `ready`; an older API without it: when `missing` no longer holds `phone_number`.
 */
export type AnswerWord = "ready" | "paused" | "line_on" | "not_live";

export function answerWord(status: AssistantStatus | null): AnswerWord {
  if (status === null || status.state === "live") return "ready";
  if (status.state === "paused") return "paused";
  const lineOn = status.phoneNumberState !== undefined ? status.phoneNumberState === "ready" : !status.missing.includes("phone_number");
  return lineOn ? "line_on" : "not_live";
}
