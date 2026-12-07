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
    reason: oneOf(x.reason, DNC_REASONS, "reason"),
    // the API's name for it is `added_at` (reading `at` here failed every list that had a number in it)
    at: iso(x.added_at, "added_at"),
    // a number the owner took off comes back as `removed`: for the screen it is the same as lifted (it is not on the list)
    state: x.state === undefined || x.state === "active" ? "active" : oneOf(x.state, ["lifted", "removed"] as const, "state") && "lifted",
    addedBy: x.added_by === null || x.added_by === undefined ? null : str(x.added_by, "added_by", 60).trim() || null,
    history: list(x.history ?? [], "history", 20).map((row) => {
      const r = rec(row, "history");
      // `by` (customer | owner_recorded) may still be sent: `how` says it all, so it is not read
      return { at: iso(r.at, "history.at"), how: oneOf(r.how, DNC_HOWS, "history.how") };
    }),
  };
}
export function parseDncPage(json: unknown): DncPage {
  const x = rec(json, "do-not-call list");
  const items = list(x.items, "items", 200).map(parseDncEntry);
  return { items, count: int(x.count ?? items.length, "count", 0, 100_000_000), nextCursor: x.next_cursor === null || x.next_cursor === undefined ? null : (optStr(x.next_cursor, "next_cursor", 300) as string) };
}
