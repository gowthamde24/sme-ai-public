/** The two fixed lines the API puts on the list for a visit request (services/ai-api/app/autoreply/booking.py), never the customer's words. They are stored in English; the card shows them in the reader's language. */
export function visitRequestKey(item: string): "today.ask.visit" | "today.ask.visit_changed" | null {
  if (item === "Visit request: read the chat and confirm the day and time") return "today.ask.visit";
  return item === "Visit request changed: read the chat" ? "today.ask.visit_changed" : null;
}
