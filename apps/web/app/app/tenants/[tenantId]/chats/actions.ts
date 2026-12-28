"use server";

import { revalidatePath } from "next/cache";

import type { Out, ReplyResult, ReplyState } from "@/components/v2/app/whatsapp/wa-types";
import { appT } from "@/i18n/app";
import { getLang } from "@/i18n/get-lang";
import { getCatalogueItem, listCatalogueItems } from "@/lib/api/catalogue";
import { isCanonicalUuid } from "@/lib/api/crm";
import { ApiContractError } from "@/lib/api/client";
import { captionOf, MAX_CHAT_PHOTOS, type PhotoItem } from "@/lib/chats/photos";
import { formatRupees } from "@/lib/money";
import { failureOf } from "@/lib/api/failure";
import { approveOutboxMessage, getOutboxMessage, OUTBOX_LANGUAGES, rejectOutboxMessage, submitOutboxMessage, type OutboxLanguage, type OutboxMessage } from "@/lib/api/outbox";
import { getThread, markConversationRead, sendChatTemplate, type Thread } from "@/lib/api/whatsapp";
import { requireUser } from "@/lib/auth/session";
import { sendIfPlain } from "@/lib/outbox/one-press";

/**
 * Customer chats, what a person does in a chat (job CC, screen 5). A reply is a NEW message through the outbox, with the words the person wrote and the category "reply to what the customer wrote": the policy decides, as it does for every
 * message (consent, a customer who asked us to stop, quiet hours, the 24-hour window, the owner's OK for money and promises). Approving a waiting message sends it (Owner and Admin, second factor); declining blocks it. Every answer is
 * the state and the closed reason, or one sentence of ours with the API's closed code. Nothing here sends a message by itself.
 */
const result = (m: OutboxMessage, note: ReplyResult["note"] = null): ReplyResult => ({ status: m.status, reason: m.reason, scheduledFor: m.scheduled_for, failure: m.failure_code, note });

async function run<T>(tenantId: string, ids: string[], inputOk: boolean, work: (token: string) => Promise<T>): Promise<Out<T>> {
  const user = await requireUser();
  const t = appT(await getLang());
  if (!inputOk || !isCanonicalUuid(tenantId) || ids.some((i) => !isCanonicalUuid(i))) return { ok: false, kind: "invalid", error: t("apierr.invalid") };
  try {
    return { ok: true, data: await work(user.accessToken) };
  } catch (error) {
    return failureOf(error, t);
  }
}

/** `sendNow` (the screen passes it for the Owner and an Admin only; the API checks the role again): one press sends the person's own words when the saved message waits for nothing but a person's OK and has no flag (lib/outbox/one-press.ts). */
export async function replyAction(tenantId: string, leadId: string, messageId: string, text: string, language: string, sendNow = false): Promise<Out<ReplyResult>> {
  const out = await run(tenantId, [leadId, messageId], typeof text === "string" && text.trim().length >= 1 && text.length <= 1000 && (OUTBOX_LANGUAGES as readonly string[]).includes(language), async (token) => {
    const saved = (await submitOutboxMessage(token, tenantId, { messageId, leadId, text: text.trim(), language: language as OutboxLanguage, category: "reply_to_inbound" })).message;
    if (sendNow !== true) return result(saved);
    const done = await sendIfPlain(token, tenantId, saved); // a reply to the customer: the API itself holds it when the 24 hours are over
    return result(done.message, done.note);
  });
  if (out.ok) revalidatePath(`/app/tenants/${tenantId}/chats`);
  return out;
}
/** What became of one reply whose answer was lost (the same words are about to be queued): its state, or `none` when the API does not have it. Reads only. */
export async function replyStateAction(tenantId: string, messageId: string): Promise<Out<ReplyState>> {
  const out = await run<ReplyState>(tenantId, [messageId], true, async (token) => (await getOutboxMessage(token, tenantId, messageId)).status);
  return !out.ok && out.kind === "not_found" ? { ok: true, data: "none" } : out;
}
/** An approved template to this chat (the 24 hour window is closed): `{template_id}` only, never words. It goes through the outbox, so consent, quiet hours, STOP and the word check apply. */
export async function sendTemplateAction(tenantId: string, leadId: string, templateId: string): Promise<Out<ReplyResult>> {
  const out = await run(tenantId, [leadId, templateId], true, (token) => sendChatTemplate(token, tenantId, leadId, templateId));
  if (out.ok) revalidatePath(`/app/tenants/${tenantId}/chats`);
  return out;
}
export async function approveChatMessageAction(tenantId: string, messageId: string): Promise<Out<ReplyResult>> {
  const out = await run(tenantId, [messageId], true, async (token) => result((await approveOutboxMessage(token, tenantId, messageId)).message));
  if (out.ok) revalidatePath(`/app/tenants/${tenantId}/outbox`);
  return out;
}
export async function rejectChatMessageAction(tenantId: string, messageId: string): Promise<Out<ReplyResult>> {
  const out = await run(tenantId, [messageId], true, async (token) => result((await rejectOutboxMessage(token, tenantId, messageId)).message));
  if (out.ok) revalidatePath(`/app/tenants/${tenantId}/outbox`);
  return out;
}
export async function refreshThreadAction(tenantId: string, leadId: string): Promise<Out<Thread>> {
  return run(tenantId, [leadId], true, (token) => getThread(token, tenantId, leadId));
}
export async function markReadAction(tenantId: string, leadId: string): Promise<Out<null>> {
  return run(tenantId, [leadId], true, async (token) => {
    await markConversationRead(token, tenantId, leadId);
    return null;
  });
}

/** Photos in a reply: the items of the business that have a photo (any business type: products, services, rooms, courses), for the picker. Reads only. */
export async function listPhotoItemsAction(tenantId: string): Promise<Out<PhotoItem[]>> {
  return run(tenantId, [], true, async (token) => {
    const page = await listCatalogueItems(token, tenantId, { limit: 50 });
    return page.items
      .filter((i) => i.cover !== null)
      .map((i) => ({ id: i.id, name: i.name, thumb: i.cover?.thumb_url ?? null, price: i.price_paise !== null ? formatRupees(i.price_paise) : i.price_text }));
  });
}
/** A reply with photos: the cover of each chosen item (at most 4) goes with the typed words and the item names (price only when `withPrice`). Through the outbox like every reply: the window, consent, STOP and the OK rules are the API's. */
export async function replyWithPhotosAction(tenantId: string, leadId: string, messageId: string, text: string, language: string, itemIds: string[], withPrice: boolean, sendNow = false): Promise<Out<ReplyResult>> {
  const ok = Array.isArray(itemIds) && itemIds.length >= 1 && itemIds.length <= MAX_CHAT_PHOTOS && typeof text === "string" && text.length <= 1000 && (OUTBOX_LANGUAGES as readonly string[]).includes(language);
  const out = await run(tenantId, [leadId, messageId, ...(Array.isArray(itemIds) ? itemIds : [])], ok, async (token) => {
    const items = await Promise.all(itemIds.map((id) => getCatalogueItem(token, tenantId, id)));
    const photoIds = items.map((i) => [...i.photos].sort((a, b) => a.position - b.position)[0]?.id).filter((x): x is string => typeof x === "string");
    if (photoIds.length === 0) throw new ApiContractError("photos");
    const caption = captionOf(text, items.map((i) => ({ name: i.name, price: i.price_paise !== null ? formatRupees(i.price_paise) : i.price_text })), withPrice);
    const saved = (await submitOutboxMessage(token, tenantId, { messageId, leadId, text: caption, language: language as OutboxLanguage, category: "reply_to_inbound", photoIds })).message;
    if (sendNow !== true) return result(saved);
    const done = await sendIfPlain(token, tenantId, saved);
    return result(done.message, done.note);
  });
  if (out.ok) revalidatePath(`/app/tenants/${tenantId}/chats`);
  return out;
}
