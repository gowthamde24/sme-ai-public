import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ list: vi.fn(), get: vi.fn() }));
vi.mock("next/navigation", () => ({ redirect: (to: string) => { throw new Error(`NEXT_REDIRECT:${to}`); } }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ id: "u", email: "e@example.test", accessToken: "tok" }) }));
vi.mock("@/i18n/get-lang", () => ({ getLang: async () => "en" }));
vi.mock("@/lib/api/catalogue", async (orig) => ({ ...(await orig<typeof import("@/lib/api/catalogue")>()), listCatalogueItems: (...a: unknown[]) => h.list(...a), getCatalogueItem: (...a: unknown[]) => h.get(...a) }));

import { ApiAuthError } from "@/lib/api/client";

import { openPhotoPanelAction, photoItemAction } from "./photo-actions";

const T = "11111111-1111-4111-8111-111111111111";
const I = "33333333-3333-4333-8333-333333333333";
const row = (over: Record<string, unknown>) => ({ id: I, name: "Kanchi", active: true, photo_count: 2, cover: { thumb_url: "https://x.test/a.jpg", width: 4, height: 5 }, ...over });
beforeEach(() => {
  h.list.mockReset();
  h.get.mockReset();
});

describe("Send a photo: the panel's reads", () => {
  it("lists only shown items that have photos, 50 at a time, with the catalogue words", async () => {
    h.list.mockResolvedValue({ items: [row({}), row({ id: "x1", active: false }), row({ id: "x2", photo_count: 0 })], next_cursor: "c1" });
    const r = await openPhotoPanelAction(T);
    expect(h.list).toHaveBeenCalledWith("tok", T, { limit: 50 });
    expect(r).toMatchObject({ ok: true, next: "c1", items: [{ id: I, name: "Kanchi", photoCount: 2 }] });
    expect(r.ok && Object.keys(r.words).some((k) => k.startsWith("catalogue."))).toBe(true);
    await openPhotoPanelAction(T, "c1");
    expect(h.list).toHaveBeenLastCalledWith("tok", T, { limit: 50, after: "c1" });
  });
  it("reads a chosen item's photos; a hidden item is refused; bad ids never reach the API", async () => {
    h.get.mockResolvedValueOnce({ active: true, photos: [{ id: "p" }] }).mockResolvedValueOnce({ active: false, photos: [] });
    expect(await photoItemAction(T, I)).toEqual({ ok: true, photos: [{ id: "p" }] });
    expect(await photoItemAction(T, I)).toMatchObject({ ok: false });
    expect(await photoItemAction(T, "x")).toMatchObject({ ok: false });
    expect(await openPhotoPanelAction("x")).toMatchObject({ ok: false });
    expect(h.get).toHaveBeenCalledTimes(2);
  });
  it("a failed read is one plain sentence; a lost session goes to sign-in", async () => {
    h.list.mockRejectedValueOnce(new Error("down"));
    expect(await openPhotoPanelAction(T)).toMatchObject({ ok: false, error: expect.any(String) });
    h.list.mockRejectedValueOnce(new ApiAuthError("expired"));
    await expect(openPhotoPanelAction(T)).rejects.toThrow("NEXT_REDIRECT:/login");
  });
});
