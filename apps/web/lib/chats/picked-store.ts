import type { PhotoItem } from "@/lib/chats/photos";

/**
 * The items chosen under "Add photos" in a chat and whether their price goes too, kept while the tab is open (job fast-taps, 1 Jan 2027): the chat is drawn anew when its waiting reply goes or changes ("Don't send", a new draft), and the photos the person chose for
 * their own reply must not go with it. Like what is typed (typed-store.ts): ONE entry per person and chat, in memory only (nothing is stored on the device or sent anywhere), emptied when the person signs out and when the chat is removed.
 */
type Picks = { readonly items: readonly PhotoItem[]; readonly withPrice: boolean };
const NONE: Picks = { items: [], withPrice: false };
const kept = new Map<string, Picks>();

export const readPicked = (key: string): Picks => kept.get(key) ?? NONE;
export function keepPicked(key: string, next: Partial<Picks>): void {
  const now = { ...readPicked(key), ...next };
  if (now.items.length === 0 && !now.withPrice) kept.delete(key);
  else kept.set(key, now);
}
/** Everything (signing out, a lost session; and for a test). */
export function forgetPicked(): void {
  kept.clear();
}
/** Everything of one chat ("Not a customer" removed it). */
export function forgetPickedChat(leadId: string): void {
  for (const key of [...kept.keys()]) if (key.endsWith(`:${leadId}`)) kept.delete(key);
}
if (typeof window !== "undefined") window.addEventListener("sme:left", forgetPicked);
