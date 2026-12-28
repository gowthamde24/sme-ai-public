/** Photos in a chat reply (planner, 28 Dec 2026, point 7). The API takes at most 4 photo ids in one message (`photo_ids`, C1); one photo (the cover) of each chosen item goes with the item's name, and its price only when the person ticked it. */
export const MAX_CHAT_PHOTOS = 4;
/** items in one go from a chat: more than four go as several messages, in order (planner, 28 Dec 2026) */
export const MAX_CHAT_ITEMS = 12;
export const MAX_CAPTION = 1000;

export type PhotoItem = { id: string; name: string; thumb: string | null; price: string | null };

/** The words that go with the photos: what the person typed, then one line per item ("Name" or "Name: ₹4,500" when the price is ticked and the item has one). Cut to what one message may hold. */
export function captionOf(typed: string, items: readonly { name: string; price: string | null }[], withPrice: boolean): string {
  const lines = items.map((i) => (withPrice && i.price ? `${i.name}: ${i.price}` : i.name));
  return [typed.trim(), ...lines].filter((l) => l !== "").join("\n").slice(0, MAX_CAPTION);
}
