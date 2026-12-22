/**
 * The key of the words for a CALL's category. A call never saves a visit (C1, 22 Dec 2026: "Visit booked" on a call is only the summary's label, the visit itself is booked by a person), so the category `visit_booked` of a call reads
 * "Visit asked for" (app audit A1). Only the call screens use this; a chat's or a lead's own outcome keeps its words. The outcome card of one call, which can see a real visit row, says "booked" only when there is one.
 */
export const callCategoryKey = (category: string): string => (category === "visit_booked" ? "outcome.cat.visit_asked" : `outcome.cat.${category}`);
/** The same for C1's outcome code of a call (`category_visit_booked`). */
export const callCodeKey = (code: string): string => (code === "category_visit_booked" ? "outcome.cat.visit_asked" : `oc.${code}`);
