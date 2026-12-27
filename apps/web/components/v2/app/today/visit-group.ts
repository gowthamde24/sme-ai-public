import { numberEnd } from "@/lib/person-name";

import type { NeedsCard } from "./types";

type Person = Extract<NeedsCard, { type: "person" }>;

/** The address part that opens Today's list of waiting visits (the "Review" of the visits job leads here). */
export const VISITS_HASH = "visits-waiting";

/** A card that is a visit waiting for a person: a caller who asked for one, or one the assistant proposed. */
export const isVisitCard = (c: NeedsCard): boolean => c.type === "visit" || (c.type === "person" && c.bookHref !== null);

/** The database's words for a caller whose name it does not know (or no name at all). */
const nameless = (n: string | null | undefined): boolean => !n || n.trim() === "" || n.trim() === "A caller" || numberEnd(n) !== null;
/** The best name for a caller: the list's own, else the one the call knows (said on the call, or the customer's). */
export const callerNameOf = (listed: string | null, fromCall: string | null | undefined): string | null => (nameless(listed) && !nameless(fromCall) ? (fromCall as string).trim() : listed);

const digits = (p: string): string => p.replace(/\D/g, "").slice(-10);

/**
 * The same person who asked in several calls for the same visit time is ONE row ("asked 3 times"). The same person = the same phone number or the same customer, never the same name alone; the same time to the minute. The row is the newest call that can be
 * booked (or the one already booked), stands where the newest call stood, and carries the other calls' ids in `also`: booking or Done settles all of them. A test call is never mixed with a real one. Everything else keeps its place. Pure.
 */
export function groupVisits(cards: readonly NeedsCard[]): NeedsCard[] {
  type Group = { at: number; test: boolean; phones: Set<string>; leads: Set<string>; members: Person[] };
  const groups: Group[] = [];
  const out: (NeedsCard | Group)[] = [];
  for (const c of cards) {
    const time = c.type === "person" && c.bookHref !== null && c.visitAt ? Date.parse(c.visitAt) : NaN;
    if (c.type !== "person" || Number.isNaN(time)) {
      out.push(c);
      continue;
    }
    const phone = c.callBack ? digits(c.callBack.phone) : "";
    const minute = Math.floor(time / 60_000);
    let g = groups.find((x) => x.at === minute && x.test === (c.test === true) && ((phone !== "" && x.phones.has(phone)) || (c.leadHref !== null && x.leads.has(c.leadHref))));
    if (!g) {
      g = { at: minute, test: c.test === true, phones: new Set(), leads: new Set(), members: [] };
      groups.push(g);
      out.push(g);
    }
    if (phone) g.phones.add(phone);
    if (c.leadHref) g.leads.add(c.leadHref);
    g.members.push(c);
  }
  return out.map((x) => ("members" in x ? one(x.members) : x));
}

function one(m: readonly Person[]): Person {
  if (m.length === 1) return m[0];
  const main = m.find((c) => c.book?.asked.reason === "already_booked") ?? m.find((c) => c.book?.asked.bookable) ?? m[0];
  const name = m.map((c) => c.customer).find((n) => !nameless(n)) ?? m.map((c) => c.book?.name).find((n) => !nameless(n)) ?? main.customer;
  const kept = main.callBack ?? m.find((c) => c.callBack)?.callBack;
  return {
    ...main,
    at: m[0].at,
    customer: name,
    leadHref: main.leadHref ?? m.find((c) => c.leadHref)?.leadHref ?? null,
    gist: main.gist ?? m.find((c) => c.gist)?.gist ?? null,
    ...(kept !== undefined ? { callBack: kept } : {}),
    ...(main.book ? { book: { ...main.book, name: main.book.name ?? m.find((c) => c.book?.name)?.book?.name ?? null } } : {}),
    also: m.filter((c) => c !== main).map((c) => c.id),
  };
}

/** How many visits wait for a person, as rows on Today (the same person who asked five times is one). */
export const visitsWaiting = (needs: readonly NeedsCard[] | null): number | null => (needs === null ? null : needs.filter(isVisitCard).length);
