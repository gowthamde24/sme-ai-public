import { bad, int, iso, list, oneOf, optStr, rec, str, uuid } from "./shape";
import { DNC_HOWS, DNC_REASONS, isMaskedNumber, type DncEntry, type DncPage } from "@/lib/jobs/dnc";

/**
 * The Do-Not-Call list as the contract sends it (FINAL 1.0, sections 6 and 15): `{id, phone_masked, reason, at, state?, added_by, history[{at, how}]}`; reasons `stop_whatsapp | asked_on_call | added_by_owner | other`; `how` is `customer_message | owner_recorded_yes | form_tick`.
 * A lifted entry LEAVES the list: `GET /do-not-call?include=lifted` returns it with `state: "lifted"` and its history.
 * Pure parsers, no request (the mock fixtures run through them too: lib/jobs/fixtures.test.ts). Only a MASKED number ever comes back.
 */
export function parseDncEntry(json: unknown): DncEntry {
  const x = rec(json, "do-not-call entry");
  const masked = optStr(x.phone_masked, "phone_masked", 32);
  if (masked === null || !isMaskedNumber(masked)) bad("phone_masked");
  return {
    id: uuid(x.id, "id"),
    phoneMasked: masked,
    // a reason word from a newer API reads as "other" (kept by a rule, never removable), never a list that fails: one new word must not empty the whole page (18 Dec 2026)
    // the API's `stack19_complaint` (C1's PR-4) is `support_complaint` here (no brand name in v2 source or the string store)
    reason: x.reason === "stack19_complaint" ? "support_complaint" : (DNC_REASONS as readonly unknown[]).includes(x.reason) && x.reason !== "support_complaint" ? (x.reason as DncEntry["reason"]) : "other",
    // the API's name for it is `added_at` (reading `at` here failed every list that had a number in it)
    at: iso(x.added_at, "added_at"),
    // a number the owner took off comes back as `removed`: for the screen it is the same as lifted (it is not on the list)
    state: x.state === undefined || x.state === "active" ? "active" : oneOf(x.state, ["lifted", "removed"] as const, "state") && "lifted",
    addedBy: x.added_by === null || x.added_by === undefined ? null : str(x.added_by, "added_by", 60).trim() || null,
    // a history line with a `how` we do not know is left out, never the entry
    history: list(x.history ?? [], "history", 20).flatMap((row) => {
      const r = rec(row, "history");
      // `by` (customer | owner_recorded) may still be sent: `how` says it all, so it is not read
      return (DNC_HOWS as readonly unknown[]).includes(r.how) ? [{ at: iso(r.at, "history.at"), how: oneOf(r.how, DNC_HOWS, "history.how") }] : [];
    }),
  };
}
export function parseDncPage(json: unknown): DncPage {
  const x = rec(json, "do-not-call list");
  const items = list(x.items, "items", 200).map(parseDncEntry);
  return { items, count: int(x.count ?? items.length, "count", 0, 100_000_000), nextCursor: x.next_cursor === null || x.next_cursor === undefined ? null : (optStr(x.next_cursor, "next_cursor", 300) as string) };
}
