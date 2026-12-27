import { timeInIndia } from "@/lib/jobs/clock-words";
import type { Visit } from "@/lib/api/visits";

import { dayShort, shiftDay, todayInIndia } from "../../visits/dates";
import { indiaDay } from "../time";
import type { NeedsCard } from "../types";
import type { VisitRow } from "./Lower";

/** What the card needs of a booked visit: `GET /visits` has all of it; today's store list has it but for the end. */
export type BookedVisit = Pick<Visit, "id" | "starts_at" | "who"> & { ends_at?: string; status?: string; line: string | null };

/** The card covers today and the six days after it. */
export const NEXT_DAYS = 7;
const MOST = 6;
/** A visit that will still happen (or is happening): not over, not cancelled. A visit without an end counts for an hour. */
const COMING = new Set(["booked", "confirmed", "arrived"]);
const HOUR = 3_600_000;

export const bookedOf = (visits: readonly Visit[]): BookedVisit[] => visits.map((v) => ({ id: v.id, starts_at: v.starts_at, ends_at: v.ends_at, who: v.party_size > 1 ? `${v.who} +${v.party_size - 1}` : v.who, status: v.status, line: v.purpose }));

/**
 * "Next visits": the visits of the coming 7 days, soonest first: the booked ones, and the ones a caller asked for that nobody has booked yet (from "Needs you", one row per person and time). At most six rows; `more` says how many are left out. Pure.
 */
export function nextVisits(booked: readonly BookedVisit[], needs: readonly NeedsCard[], now: number, lang: string, nameOf: (raw: string | null) => string): { rows: VisitRow[]; more: number } {
  const last = shiftDay(todayInIndia(now), NEXT_DAYS - 1);
  const coming = (iso: string, end = Date.parse(iso) + HOUR) => Number.isFinite(end) && end > now && indiaDay(iso) <= last;
  const all: { at: number; row: VisitRow }[] = [];
  const add = (id: string, iso: string, who: string, line: string | null, state: "booked" | "asked") =>
    all.push({ at: Date.parse(iso), row: { id, day: dayShort(indiaDay(iso), lang), time: timeInIndia(iso), who, line, state } });
  for (const v of booked) if ((v.status === undefined || COMING.has(v.status)) && coming(v.starts_at, v.ends_at ? Date.parse(v.ends_at) : undefined)) add(v.id, v.starts_at, v.who, v.line, "booked");
  for (const c of needs) if (c.type === "person" && c.bookHref !== null && c.visitAt && c.test !== true && c.book?.asked.reason !== "already_booked" && coming(c.visitAt)) add(c.id, c.visitAt, nameOf(c.customer), null, "asked");
  all.sort((a, b) => a.at - b.at);
  return { rows: all.slice(0, MOST).map((x) => x.row), more: Math.max(0, all.length - MOST) };
}
