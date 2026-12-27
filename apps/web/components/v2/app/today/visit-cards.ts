import type { NeedsCard } from "./types";

// (apart from visit-group.ts, which only the server runs: the page carries just these two)
/** The address part that opens Today's list of waiting visits (the "Review" of the visits job leads here). */
export const VISITS_HASH = "visits-waiting";

/** A card that is a visit waiting for a person: a caller who asked for one, or one the assistant proposed. */
export const isVisitCard = (c: NeedsCard): boolean => c.type === "visit" || (c.type === "person" && c.bookHref !== null);
