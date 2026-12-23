/**
 * The key of the words for a CALL's category. A call never saves a visit (C1, 22 Dec 2026: "Visit booked" on a call is only the summary's label, the visit itself is booked by a person), so the category `visit_booked` of a call reads
 * "Visit asked for" (app audit A1). Only the call screens use this; a chat's or a lead's own outcome keeps its words. The outcome card of one call, which can see a real visit row, says "booked" only when there is one.
 */
export const callCategoryKey = (category: string): string => (category === "visit_booked" || category === "visit_asked" ? "outcome.cat.visit_asked" : `outcome.cat.${category}`);
/** C1's outcome codes that mean a visit was only asked for: the new `visit_asked` (22 Dec 2026: sent when the call has no linked visit), its category form, and an older API's `category_visit_booked`. */
const ASKED_CODES: readonly string[] = ["visit_asked", "category_visit_asked", "category_visit_booked"];
/** The same for C1's outcome code of a call. Any other code keeps `oc.<code>`; a code the page has no words for falls back as before (the category's words, then the API's sentence). */
export const callCodeKey = (code: string): string => (ASKED_CODES.includes(code) ? "outcome.cat.visit_asked" : `oc.${code}`);
