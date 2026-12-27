import { looksLikeId } from "@/lib/lead-desk/leads";
import { numberEnd } from "@/lib/person-name";

import { say } from "./today-words";

/** What a card calls the customer: their name; an internal placeholder ("Enquiry 92e730", an id) is never a name, it reads "New enquiry" (owner, 30 Oct and 4 Nov); none at all reads "a customer". An unnamed caller comes from the database as the English words "A caller": they are said in the reader's language. */
export function customerName(raw: string | null | undefined, words: Parameters<typeof say>[0]): string {
  const n = (raw ?? "").trim();
  if (n === "") return say(words, "today.customer.unknown");
  if (n === "A caller") return say(words, "today.customer.caller");
  const ending = numberEnd(n);
  if (ending) return say(words, "today.customer.ending", { n: ending });
  return looksLikeId(n) ? say(words, "today.customer.new") : n;
}
