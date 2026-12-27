type VisitKey = "today.ask.visit" | "today.ask.visit_changed" | "today.ask.visit_move" | "today.ask.visit_cancel";

const CHANGED = "Visit request changed: read the chat";
const WISHED = new RegExp(`^${CHANGED}\\. Wants (another time|to cancel)\\. Visit: (.{5,40})$`);

/** The fixed lines the API puts on the list for a visit request (services/ai-api/app/autoreply/booking.py), never the customer's words. They are stored in English; the card shows them in the reader's language. */
export function visitRequestKey(item: string): VisitKey | null {
  if (item === "Visit request: read the chat and confirm the day and time") return "today.ask.visit";
  const wished = WISHED.exec(item);
  if (wished) return wished[1] === "to cancel" ? "today.ask.visit_cancel" : "today.ask.visit_move";
  return item === CHANGED ? "today.ask.visit_changed" : null;
}

/** "Mon 28 Dec, 11:00 am": the visit the line is about, when it names one. */
export const visitRequestWhen = (item: string): string => WISHED.exec(item)?.[2] ?? "";
