/**
 * "What it may do on its own", in three plain choices (owner 3 Dec 2026; wording by the planner). The choices are a READING of two stored settings that exist today; nothing new is stored and nothing here writes:
 *   1. the automatic WhatsApp replies switch (`PUT /ai-assistant/auto-reply {enabled}`; Owner, second factor), and
 *   2. whether the assistant books a store visit on a call by itself (`GET /limits` kind `call_visits`: `alone` or `needs_ok`; tighten-only through `PUT /limits`, loosened where the call settings are).
 * routine = replies by itself, visits wait for you · ask = nothing goes out without your OK · visits = replies and books visits by itself · custom = the two settings say something that is none of the three (it asks before replying on WhatsApp
 * but books visits on calls by itself). A setting that could not be read leaves the choice unknown (null) when it is the switch; an unknown visits setting is not claimed either way.
 */
export type AutonomyChoice = "routine" | "ask" | "visits" | "custom";
export function autonomyChoice(repliesOn: boolean | null, visits: "alone" | "needs_ok" | null): AutonomyChoice | null {
  if (repliesOn === null) return null;
  if (repliesOn) return visits === "alone" ? "visits" : "routine";
  return visits === "alone" ? "custom" : "ask";
}
