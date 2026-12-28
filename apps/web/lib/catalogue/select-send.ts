import { captionOf } from "@/lib/chats/photos";

/** Sending several items to ONE customer (planner, 28 Dec 2026, point 9): up to 12 items; the API takes 4 photos in a message, so they go as several messages, in order, one photo (the cover) of each item with its name. */
export const MAX_SELECTED = 12;
export const PER_MESSAGE = 4;

export type Picked = { id: string; name: string; coverId: string; thumb: string | null; /** the exact price as text ("₹4,500"), null = the item has none */ price: string | null };

export function batchesOf<T>(xs: readonly T[], size = PER_MESSAGE): T[][] {
  const out: T[][] = [];
  for (let i = 0; i < xs.length; i += size) out.push(xs.slice(i, i + size));
  return out;
}

/** What one try is made of: the same customer, language, record choice, price choice and items in the same order is a RETRY (the same message ids go again and the outbox replays them); any change is a new try with new ids, so a retry never sends twice and never meets a conflict. */
export const tryKey = (leadId: string, language: string, withPrice: boolean, keep: boolean, picked: readonly Picked[]): string => JSON.stringify([leadId, language, withPrice, keep, picked.map((p) => p.id)]);

/** The words of one message: the item names (and prices when asked), nothing else; the person's own words are not part of a multi-item send. */
export const batchCaption = (batch: readonly Picked[], withPrice: boolean): string => captionOf("", batch, withPrice);

/** The items that have no price (said before sending when the price is ticked). */
export const withoutPrice = (picked: readonly Picked[]): Picked[] => picked.filter((p) => p.price === null);
