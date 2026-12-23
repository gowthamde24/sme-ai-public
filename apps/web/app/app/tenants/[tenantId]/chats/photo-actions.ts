"use server";

import { redirect } from "next/navigation";

import { getLang } from "@/i18n/get-lang";
import { appT } from "@/i18n/app";
import { ApiAuthError } from "@/lib/api/client";
import { getCatalogueItem, listCatalogueItems, type Photo } from "@/lib/api/catalogue";
import { isCanonicalUuid } from "@/lib/api/crm";
import { requireUser } from "@/lib/auth/session";

import { catalogueWords } from "../catalogue/catalogue-words";

/**
 * "Send a photo" in a chat (planner, 23 Dec 2026): the panel is loaded only when the person opens it, and so are its words and the catalogue. It lists the shop's sarees that can be sent (shown, with at least one photo), 50 at a time in the API's
 * own order; choosing one reads its photos, and the existing "Send to a customer" (SendToCustomer + sendCatalogueAction) sends them to THIS chat through the outbox, with the same one-press rule. Nothing is sent from here. SERVER ONLY.
 */
export type PanelItem = { id: string; name: string; cover: { thumb_url: string | null; width: number; height: number } | null; photoCount: number };
export type PanelOpen = { ok: true; words: Record<string, string>; items: PanelItem[]; next: string | null } | { ok: false; error: string };
export type PanelPhotos = { ok: true; photos: Photo[] } | { ok: false; error: string };

async function read<T>(work: (token: string) => Promise<T>): Promise<{ ok: true; data: T } | { ok: false; error: string }> {
  const user = await requireUser();
  try {
    return { ok: true, data: await work(user.accessToken) };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    return { ok: false, error: appT(await getLang())("today.err.generic") };
  }
}

export async function openPhotoPanelAction(tenantId: string, after: string | null = null): Promise<PanelOpen> {
  const t = appT(await getLang());
  if (!isCanonicalUuid(tenantId) || (after !== null && (typeof after !== "string" || after.length > 200))) return { ok: false, error: t("today.err.generic") };
  const r = await read((token) => listCatalogueItems(token, tenantId, { limit: 50, ...(after ? { after } : {}) }));
  if (!r.ok) return r;
  const items = r.data.items
    .filter((i) => i.active && i.photo_count > 0)
    .map((i) => ({ id: i.id, name: i.name, cover: i.cover ? { thumb_url: i.cover.thumb_url, width: i.cover.width, height: i.cover.height } : null, photoCount: i.photo_count }));
  return { ok: true, words: catalogueWords(await getLang()), items, next: r.data.next_cursor };
}

export async function photoItemAction(tenantId: string, itemId: string): Promise<PanelPhotos> {
  if (!isCanonicalUuid(tenantId) || !isCanonicalUuid(itemId)) return { ok: false, error: appT(await getLang())("today.err.generic") };
  const r = await read((token) => getCatalogueItem(token, tenantId, itemId));
  if (!r.ok) return r;
  return r.data.active ? { ok: true, photos: r.data.photos } : { ok: false, error: appT(await getLang())("catalogue.send.inactive" as "today.err.generic") };
}
