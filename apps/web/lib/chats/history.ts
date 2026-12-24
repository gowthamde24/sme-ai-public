import { fetchTimeline, type TimelineItem } from "@/lib/api/customer-timeline";

/**
 * The History beside a chat (owner, 23 Dec 2026): only what the chat itself does not show. The chat has every message we sent and what the customer wrote on WhatsApp and Instagram; an e-mail or a website form is not in it, so that stays.
 */
export const notInChat = (i: TimelineItem): boolean => i.kind !== "message_out" && !(i.kind === "message_in" && (i.detail.channel === undefined || i.detail.channel === null || i.detail.channel === "whatsapp" || i.detail.channel === "instagram"));

/** How many lines the history shows. */
export const HISTORY_MAX = 8;
const PAGE = 100;
const PAGES = 3;

/** The newest of these. The API's pages are mostly messages in a busy chat, so older pages are read until there is enough, three at most (300 lines). An older page that cannot be read leaves what was found. */
export async function readHistory(token: string, tenantId: string, leadId: string): Promise<TimelineItem[]> {
  const first = await fetchTimeline(token, tenantId, leadId, null, PAGE);
  const found = first.items.filter(notInChat);
  let before = first.nextBefore;
  for (let n = 1; n < PAGES && before !== null && found.length < HISTORY_MAX; n += 1) {
    const page = await fetchTimeline(token, tenantId, leadId, before, PAGE).catch(() => null);
    if (page === null) break;
    found.push(...page.items.filter(notInChat));
    before = page.nextBefore;
  }
  return found;
}
