import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { parseItem } from "@/lib/api/catalogue";
import { ITEM_A, LEAD_FOUND, PHOTO_A1, PHOTO_A2, itemJson } from "@/lib/api/catalogue-fixtures";
import { parseOutboxMessage } from "@/lib/api/outbox";
import { PRICE_JSON, QUIET_JSON, SENT_JSON } from "@/lib/api/outbox-fixtures";

const putCatalogueItem = vi.fn();
const getCatalogueItem = vi.fn();
const removeCataloguePhoto = vi.fn();
const reorderCataloguePhotos = vi.fn();
const searchLeads = vi.fn();
const submitOutboxMessage = vi.fn();
const approveOutboxMessage = vi.fn();
const getThread = vi.fn();
const revalidatePath = vi.fn();
const redirectMock = vi.fn((to: string) => {
  throw new Error(`NEXT_REDIRECT:${to}`);
});
vi.mock("next/cache", () => ({ revalidatePath: (...a: unknown[]) => revalidatePath(...a) }));
vi.mock("next/navigation", () => ({ redirect: (to: string) => redirectMock(to) }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ id: "u", email: "e@example.test", accessToken: "tok" }) }));
vi.mock("@/i18n/get-lang", () => ({ getLang: async () => "en" }));
vi.mock("@/lib/api/catalogue", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api/catalogue")>()),
  putCatalogueItem: (...a: unknown[]) => putCatalogueItem(...a),
  getCatalogueItem: (...a: unknown[]) => getCatalogueItem(...a),
  removeCataloguePhoto: (...a: unknown[]) => removeCataloguePhoto(...a),
  reorderCataloguePhotos: (...a: unknown[]) => reorderCataloguePhotos(...a),
}));
vi.mock("@/lib/api/whatsapp", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/whatsapp")>()), getThread: (...a: unknown[]) => getThread(...a) }));
vi.mock("@/lib/api/lead-search", () => ({ searchLeads: (...a: unknown[]) => searchLeads(...a) }));
vi.mock("@/lib/api/outbox", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/outbox")>()), submitOutboxMessage: (...a: unknown[]) => submitOutboxMessage(...a), approveOutboxMessage: (...a: unknown[]) => approveOutboxMessage(...a) }));

import { removePhotoAction, reorderPhotosAction, saveItemAction, searchLeadsAction, sendCatalogueAction, setAssistantAction, showItemAction } from "./catalogue-actions";

const T = "22222222-2222-4222-8222-222222222222";
const MSG = "11111111-aaaa-4aaa-8aaa-000000000001";
const saved = parseItem(itemJson());
const refusal = (status: number, code: string) => new ApiRequestError(status, code, "the API's own English sentence that must never reach the person");
const input = { name: "  Maroon Kanchi pattu ", fabric: "kanchi_pattu" as const, colours: ["maroon" as const], zari: "rich" as const, border: " Temple border ", occasions: ["wedding" as const], priceBand: "25k_50k" as const, stockStatus: "in_stock" as const, active: true };

beforeEach(() => vi.clearAllMocks());

describe("show an item to customers", () => {
  it("sends the item as it is now, only shown, and never a price", async () => {
    getCatalogueItem.mockResolvedValue({ ...saved, active: false });
    putCatalogueItem.mockResolvedValue({ item: saved, created: false });
    expect(await showItemAction(T, ITEM_A)).toEqual({ ok: true, item: saved });
    expect(putCatalogueItem).toHaveBeenCalledExactlyOnceWith("tok", T, ITEM_A, { name: saved.name, fabric: saved.fabric, colours: saved.colours, zari: saved.zari, border: saved.border, occasions: saved.occasions, priceBand: saved.price_band, stockStatus: saved.stock_status, active: true });
    expect(revalidatePath).toHaveBeenCalledWith(`/app/tenants/${T}/catalogue/${ITEM_A}`);
  });
  it("without a photo it is refused in our words; a wrong id asks nothing", async () => {
    getCatalogueItem.mockResolvedValue({ ...saved, active: false });
    putCatalogueItem.mockRejectedValue(refusal(409, "needs_photo"));
    const r = await showItemAction(T, ITEM_A);
    expect(r.ok).toBe(false);
    expect(JSON.stringify(r)).toContain("at least one photo");
    expect(JSON.stringify(r)).not.toContain("API's own");
    getCatalogueItem.mockClear();
    expect((await showItemAction(T, "x")).ok).toBe(false);
    expect(getCatalogueItem).not.toHaveBeenCalled();
  });
});

describe("the assistant may talk about this", () => {
  const asIs = { name: saved.name, fabric: saved.fabric, colours: saved.colours, zari: saved.zari, border: saved.border, occasions: saved.occasions, priceBand: saved.price_band, stockStatus: saved.stock_status };
  it("sends the item as it is now, with that one switch and never a price", async () => {
    for (const [active, on] of [[true, false], [false, true]] as const) {
      putCatalogueItem.mockClear();
      getCatalogueItem.mockResolvedValue({ ...saved, active, assistant_may_tell: !on });
      putCatalogueItem.mockResolvedValue({ item: { ...saved, active, assistant_may_tell: on }, created: false });
      expect(await setAssistantAction(T, ITEM_A, on)).toEqual({ ok: true });
      expect(putCatalogueItem).toHaveBeenCalledExactlyOnceWith("tok", T, ITEM_A, { ...asIs, active, assistantMayTell: on });
    }
    expect(revalidatePath).toHaveBeenCalledWith(`/app/tenants/${T}/catalogue/${ITEM_A}`);
  });
  it("an older API (the item has no such field) is never sent it", async () => {
    getCatalogueItem.mockResolvedValue(saved);
    expect(await setAssistantAction(T, ITEM_A, false)).toMatchObject({ ok: false, stale: true });
    expect(putCatalogueItem).not.toHaveBeenCalled();
  });
  it("a refusal (Sales) is said in our words, and an answer with another state is no success", async () => {
    getCatalogueItem.mockResolvedValue({ ...saved, assistant_may_tell: true });
    putCatalogueItem.mockRejectedValue(refusal(403, "forbidden"));
    const r = await setAssistantAction(T, ITEM_A, false);
    expect(r.ok).toBe(false);
    expect(JSON.stringify(r)).not.toContain("API's own");
    putCatalogueItem.mockResolvedValue({ item: { ...saved, assistant_may_tell: true }, created: false });
    expect((await setAssistantAction(T, ITEM_A, false)).ok).toBe(false);
  });
  it("hiding and showing never send the switch: the API sets it", async () => {
    getCatalogueItem.mockResolvedValue({ ...saved, active: false, assistant_may_tell: false });
    putCatalogueItem.mockResolvedValue({ item: saved, created: false });
    await showItemAction(T, ITEM_A);
    await saveItemAction(T, ITEM_A, { ...input, active: false });
    await saveItemAction(T, ITEM_A, { ...input, active: true });
    expect(putCatalogueItem).toHaveBeenCalledTimes(3);
    for (const c of putCatalogueItem.mock.calls) expect(c[3]).not.toHaveProperty("assistantMayTell");
    // the one exception: the form says that only the last photo went
    await saveItemAction(T, ITEM_A, { ...input, active: false, assistantMayTell: true });
    expect(putCatalogueItem.mock.calls[3][3]).toMatchObject({ active: false, assistantMayTell: true });
  });
});

describe("save a saree", () => {
  it("saves with the person's token, trims the words, and leaves the exact price out when none is sent", async () => {
    putCatalogueItem.mockResolvedValue({ item: saved, created: true });
    const r = await saveItemAction(T, ITEM_A, input);
    expect(r).toEqual({ ok: true, item: saved });
    const [token, tenant, id, sent] = putCatalogueItem.mock.calls[0];
    expect([token, tenant, id]).toEqual(["tok", T, ITEM_A]);
    expect(sent).toEqual({ name: "Maroon Kanchi pattu", fabric: "kanchi_pattu", colours: ["maroon"], zari: "rich", border: "Temple border", occasions: ["wedding"], priceBand: "25k_50k", stockStatus: "in_stock", active: true });
    expect("price" in sent).toBe(false);
    expect(revalidatePath).toHaveBeenCalledWith(`/app/tenants/${T}/catalogue`);
    expect(revalidatePath).toHaveBeenCalledWith(`/app/tenants/${T}/catalogue/${ITEM_A}`);
  });

  it("an empty border is none", async () => {
    putCatalogueItem.mockResolvedValue({ item: saved, created: false });
    await saveItemAction(T, ITEM_A, { ...input, border: null });
    expect(putCatalogueItem.mock.calls[0][3].border).toBeNull();
  });

  it("turns rupees into paise to set the exact price, and sends a clear as a clear", async () => {
    putCatalogueItem.mockResolvedValue({ item: saved, created: false });
    await saveItemAction(T, ITEM_A, { ...input, price: { rupees: 38500.5 } });
    expect(putCatalogueItem.mock.calls[0][3].price).toEqual({ paise: 3_850_050 });
    await saveItemAction(T, ITEM_A, { ...input, price: { clear: true } });
    expect(putCatalogueItem.mock.calls[1][3].price).toEqual({ clear: true });
  });

  it.each([
    ["a bad tenant", { tenant: "x" }],
    ["a bad item id", { id: "x" }],
    ["no name", { over: { name: "   " } }],
    ["a name over 120", { over: { name: "n".repeat(121) } }],
    ["an unknown fabric", { over: { fabric: "velvet" } }],
    ["no colour", { over: { colours: [] } }],
    ["five colours", { over: { colours: ["red", "blue", "green", "pink", "gold"] } }],
    ["the same colour twice", { over: { colours: ["red", "red"] } }],
    ["an unknown occasion", { over: { occasions: ["funeral"] } }],
    ["an unknown band", { over: { priceBand: "free" } }],
    ["an unknown stock word", { over: { stockStatus: "gone" } }],
    ["a non-boolean active", { over: { active: "yes" } }],
    ["a border over 120", { over: { border: "b".repeat(121) } }],
    ["a clear that is not true", { over: { price: { clear: false } } }],
  ])("refuses %s before any request", async (_what, spec: Record<string, unknown>) => {
    const r = await saveItemAction((spec.tenant as string) ?? T, (spec.id as string) ?? ITEM_A, { ...input, ...((spec.over as object) ?? {}) } as never);
    expect(r).toMatchObject({ ok: false });
    expect(putCatalogueItem).not.toHaveBeenCalled();
  });

  it.each([0, 0.5, 1_000_001, Number.NaN, Infinity])("refuses an exact price of %s rupees in words about money", async (rupees) => {
    const r = await saveItemAction(T, ITEM_A, { ...input, price: { rupees } });
    expect(r).toEqual({ ok: false, error: "The exact price must be between ₹1 and ₹10,00,000." });
    expect(putCatalogueItem).not.toHaveBeenCalled();
  });

  it("says 'needs your authenticator' for a missing second factor and points at it; an admin who sends a price is told only the owner can", async () => {
    putCatalogueItem.mockRejectedValueOnce(refusal(403, "mfa_required"));
    expect(await saveItemAction(T, ITEM_A, { ...input, price: { rupees: 100 } })).toMatchObject({ ok: false, mfa: true, error: expect.stringContaining("authenticator") });
    putCatalogueItem.mockRejectedValueOnce(refusal(403, "forbidden"));
    expect(await saveItemAction(T, ITEM_A, { ...input, price: { rupees: 100 } })).toEqual({ ok: false, error: expect.stringContaining("Only the owner can set the exact price") });
    putCatalogueItem.mockRejectedValueOnce(refusal(403, "forbidden"));
    expect(await saveItemAction(T, ITEM_A, input)).toEqual({ ok: false, error: "Your role does not allow this. Nothing was changed." });
  });

  it("explains 'needs a photo' in its own words and never passes the API's text on", async () => {
    putCatalogueItem.mockRejectedValue(refusal(409, "needs_photo"));
    const r = await saveItemAction(T, ITEM_A, input);
    expect(r).toMatchObject({ ok: false, error: expect.stringContaining("at least one photo") });
    expect(JSON.stringify(r)).not.toContain("API's own English");
  });

  it("a rejected session goes to sign-in", async () => {
    putCatalogueItem.mockRejectedValue(new ApiAuthError("x"));
    await expect(saveItemAction(T, ITEM_A, input)).rejects.toThrow("NEXT_REDIRECT:/login");
  });
});

describe("remove and reorder photos", () => {
  it("removes with the token and returns the item; the last photo of a shown saree is explained", async () => {
    removeCataloguePhoto.mockResolvedValue(saved);
    expect(await removePhotoAction(T, PHOTO_A1)).toEqual({ ok: true, item: saved });
    expect(removeCataloguePhoto).toHaveBeenCalledWith("tok", T, PHOTO_A1);
    removeCataloguePhoto.mockRejectedValue(refusal(409, "needs_photo"));
    expect(await removePhotoAction(T, PHOTO_A1)).toMatchObject({ ok: false, error: expect.stringContaining("last photo") });
    expect(await removePhotoAction(T, "x")).toMatchObject({ ok: false, stale: true });
  });

  it("reorders every live photo once; a list with a repeat, a stranger or more than eight is refused first", async () => {
    reorderCataloguePhotos.mockResolvedValue(saved);
    expect(await reorderPhotosAction(T, ITEM_A, [PHOTO_A2, PHOTO_A1])).toEqual({ ok: true, item: saved });
    expect(reorderCataloguePhotos).toHaveBeenCalledWith("tok", T, ITEM_A, [PHOTO_A2, PHOTO_A1]);
    for (const bad of [[], [PHOTO_A1, PHOTO_A1], ["x"], Array.from({ length: 9 }, (_, i) => `0f8a927d-1111-4a11-8a11-00000000000${i}`)]) {
      reorderCataloguePhotos.mockClear();
      expect(await reorderPhotosAction(T, ITEM_A, bad as string[])).toMatchObject({ ok: false });
      expect(reorderCataloguePhotos).not.toHaveBeenCalled();
    }
  });
});

describe("find a customer", () => {
  it("returns the hits for two letters or more; shorter is an empty list without a request", async () => {
    searchLeads.mockResolvedValue([{ leadId: LEAD_FOUND, customer: "Sri", city: null, contactName: null, phoneLast4: "0001" }]);
    expect(await searchLeadsAction(T, " Sri ")).toEqual({ ok: true, items: [{ leadId: LEAD_FOUND, customer: "Sri", city: null, contactName: null, phoneLast4: "0001" }] });
    expect(searchLeads).toHaveBeenCalledWith("tok", T, "Sri");
    searchLeads.mockClear();
    expect(await searchLeadsAction(T, "a")).toEqual({ ok: true, items: [] });
    expect(searchLeads).not.toHaveBeenCalled();
  });

  it("a failed search is a sentence of ours", async () => {
    searchLeads.mockRejectedValue(refusal(503, "api_unreachable"));
    expect(await searchLeadsAction(T, "Sri")).toEqual({ ok: false, error: "The catalogue is not available right now. Try again shortly." });
  });
});

describe("send a saree to a customer", () => {
  const send = { messageId: MSG, itemId: ITEM_A, leadId: LEAD_FOUND, photoIds: [PHOTO_A1, PHOTO_A2], text: "  Here is a saree.  ", language: "en", keepRecord: true };
  const answer = (over: Record<string, unknown>) => ({ message: parseOutboxMessage({ ...SENT_JSON, ...over }), replayed: false });

  it("puts ONE message with the photos in the outbox: info, the photo ids in order, the record choice, no price and no number", async () => {
    submitOutboxMessage.mockResolvedValue(answer({}));
    await sendCatalogueAction(T, send);
    expect(submitOutboxMessage).toHaveBeenCalledTimes(1);
    expect(submitOutboxMessage).toHaveBeenCalledWith("tok", T, { messageId: MSG, leadId: LEAD_FOUND, text: "Here is a saree.", language: "en", category: "info", photoIds: [PHOTO_A1, PHOTO_A2], keepRecord: true });
    expect(revalidatePath).toHaveBeenCalledWith(`/app/tenants/${T}/outbox`);
  });

  it("sent: says it was sent", async () => {
    submitOutboxMessage.mockResolvedValue(answer({ status: "sent", reason: "auto_allowed" }));
    expect(await sendCatalogueAction(T, send)).toMatchObject({ ok: true, state: "sent", text: "Sent to the customer.", why: null });
  });

  it.each([
    ["money", "the caption mentions a price."],
    ["commitment", "the caption makes a promise."],
    ["complaint", "the caption touches a complaint."],
    ["model_flagged", "the checker asked for a person to look at it."],
    ["uncertain", "the words could not be checked yet."],
    ["category_other", "it is not a routine message."],
    ["no_inbound_window", "this customer has not written to the shop lately."],
    ["auto_off", "automatic sending is off for this business, so every message waits for approval."],
  ])("waiting for approval because of %s: says so, and why, in plain words", async (reason, why) => {
    submitOutboxMessage.mockResolvedValue(answer({ status: "needs_approval", reason, sent_at: null }));
    const r = await sendCatalogueAction(T, send);
    expect(r).toMatchObject({ ok: true, state: "needs_approval", text: "Waiting for the owner or an admin to approve it.", why: `Why it waits: ${why}` });
  });

  it("one press (the Owner or an Admin): a plain saved message is approved on the same id ONLY when this customer's 24 hours are open; without sendNow it only waits", async () => {
    approveOutboxMessage.mockReset().mockResolvedValue({ message: parseOutboxMessage({ ...SENT_JSON, status: "sent", reason: "owner_approved" }), dispatched: null });
    getThread.mockReset().mockResolvedValue({ window_open: true, channel: "whatsapp" });
    submitOutboxMessage.mockResolvedValue(answer({ status: "needs_approval", reason: "auto_off", flags: [], source: "owner", sent_at: null }));
    expect(await sendCatalogueAction(T, send)).toMatchObject({ state: "needs_approval" });
    expect(approveOutboxMessage).not.toHaveBeenCalled();
    expect(getThread).not.toHaveBeenCalled();
    expect(await sendCatalogueAction(T, { ...send, sendNow: true })).toMatchObject({ ok: true, state: "sent" });
    expect(getThread).toHaveBeenCalledWith("tok", T, LEAD_FOUND, { limit: 1 });
    expect(approveOutboxMessage).toHaveBeenCalledWith("tok", T, expect.any(String));
  });

  it("a catalogue photo (info) to a customer whose 24 hours are closed or unknown is never approved with one press: it stays waiting", async () => {
    approveOutboxMessage.mockReset();
    submitOutboxMessage.mockResolvedValue(answer({ status: "needs_approval", reason: "auto_off", flags: [], source: "owner", sent_at: null }));
    getThread.mockReset().mockResolvedValueOnce({ window_open: false, channel: "whatsapp" }).mockRejectedValueOnce(new Error("down"));
    expect(await sendCatalogueAction(T, { ...send, sendNow: true })).toMatchObject({ state: "needs_approval" });
    expect(await sendCatalogueAction(T, { ...send, sendNow: true })).toMatchObject({ state: "needs_approval" });
    expect(approveOutboxMessage).not.toHaveBeenCalled();
  });

  it("recheck N1: an open window that is Instagram's, or a channel the API does not say, never counts: the photo stays waiting", async () => {
    approveOutboxMessage.mockReset();
    submitOutboxMessage.mockResolvedValue(answer({ status: "needs_approval", reason: "auto_off", flags: [], source: "owner", sent_at: null }));
    getThread.mockReset().mockResolvedValueOnce({ window_open: true, channel: "instagram" }).mockResolvedValueOnce({ window_open: true, channel: null });
    expect(await sendCatalogueAction(T, { ...send, sendNow: true })).toMatchObject({ state: "needs_approval", why: "Why it waits: this customer's newest message came on Instagram, so a WhatsApp message waits for a person's OK." }); // L4: neutral
    expect(await sendCatalogueAction(T, { ...send, sendNow: true })).toMatchObject({ state: "needs_approval" });
    expect(approveOutboxMessage).not.toHaveBeenCalled();
  });

  it("recheck N5: a closed WhatsApp window says that real reason, not 'automatic sending is off'", async () => {
    approveOutboxMessage.mockReset();
    submitOutboxMessage.mockResolvedValue(answer({ status: "needs_approval", reason: "auto_off", flags: [], source: "owner", sent_at: null }));
    getThread.mockReset().mockResolvedValue({ window_open: false, channel: "whatsapp" });
    expect(await sendCatalogueAction(T, { ...send, sendNow: true })).toMatchObject({ why: expect.stringMatching(/has not written on WhatsApp in the last 24 hours/) });
  });

  it("one press: the second step is said; a lost answer that cannot be read again is a plain refusal (the same id makes a retry safe)", async () => {
    getThread.mockReset().mockResolvedValue({ window_open: true, channel: "whatsapp" });
    submitOutboxMessage.mockResolvedValue(answer({ status: "needs_approval", reason: "auto_off", flags: [], source: "owner", sent_at: null }));
    approveOutboxMessage.mockReset().mockRejectedValueOnce(new ApiRequestError(403, "mfa_required", "x"));
    expect(await sendCatalogueAction(T, { ...send, sendNow: true })).toMatchObject({ ok: true, state: "needs_approval", why: expect.stringMatching(/two-step code/) });
    approveOutboxMessage.mockRejectedValueOnce(new Error("lost"));
    expect(await sendCatalogueAction(T, { ...send, sendNow: true })).toMatchObject({ ok: false, error: "We could not confirm it. Check the chat before sending again." });
  });

  it.each([
    ["a price", { reason: "money", flags: ["money"] }],
    ["a promise", { reason: "commitment", flags: ["commitment"] }],
    ["a complaint", { reason: "complaint", flags: ["complaint"] }],
    ["the closed 24 hours", { reason: "no_inbound_window", flags: [] }],
    ["the checker's doubt", { reason: "uncertain", flags: [] }],
  ])("one press never sends a message held for %s: it stays waiting and says why", async (_n, over) => {
    approveOutboxMessage.mockReset();
    getThread.mockReset().mockResolvedValue({ window_open: true, channel: "whatsapp" });
    submitOutboxMessage.mockResolvedValue(answer({ status: "needs_approval", sent_at: null, source: "owner", ...over }));
    expect(await sendCatalogueAction(T, { ...send, sendNow: true })).toMatchObject({ state: "needs_approval", why: expect.stringMatching(/^Why it waits: /) });
    expect(approveOutboxMessage).not.toHaveBeenCalled();
  });

  it("a reason this screen has no words for still says that a rule asks for approval", async () => {
    submitOutboxMessage.mockResolvedValue(answer({ status: "needs_approval", reason: "owner_approved", sent_at: null }));
    expect(await sendCatalogueAction(T, send)).toMatchObject({ why: "Why it waits: a rule of the shop asks for approval." });
  });

  it("held for the morning: says when it goes out, in India time", async () => {
    submitOutboxMessage.mockResolvedValue({ message: parseOutboxMessage({ ...QUIET_JSON, scheduled_for: "2099-01-01T03:30:00Z" }), replayed: false });
    expect(await sendCatalogueAction(T, send)).toMatchObject({ ok: true, state: "queued", text: expect.stringMatching(/^Queued\. It goes out at 9:00/) });
  });

  it.each([
    ["stopped", "this customer asked us to stop."],
    ["no_opt_in", "the customer has not agreed to WhatsApp messages."],
    ["daily_limit", "this customer already has the daily limit of messages."],
    ["switch_off", "sending is switched off."],
    ["no_contact", "a rule of the system stopped it."],
  ])("blocked because of %s: says it was NOT sent, and why", async (reason, why) => {
    submitOutboxMessage.mockResolvedValue(answer({ status: "blocked", reason, sent_at: null }));
    expect(await sendCatalogueAction(T, send)).toMatchObject({ ok: true, state: "blocked", text: `Not sent: ${why}` });
  });

  it("a failed send is 'WhatsApp did not take it', not a success", async () => {
    submitOutboxMessage.mockResolvedValue(answer({ status: "failed", reason: "send_failed", failure_code: "rejected", sent_at: null }));
    expect(await sendCatalogueAction(T, send)).toMatchObject({ state: "blocked", text: "Not sent: WhatsApp did not take it." });
  });

  it("says whether a record was asked for", async () => {
    submitOutboxMessage.mockResolvedValue(answer({}));
    expect((await sendCatalogueAction(T, send) as { recordText: string }).recordText).toContain("Keep a record is on");
    const off = (await sendCatalogueAction(T, { ...send, keepRecord: false })) as { recordText: string };
    expect(off.recordText).toBe("No record was made, as you chose.");
    expect(submitOutboxMessage.mock.calls[1][2].keepRecord).toBe(false);
  });

  it.each([
    ["a bad message id", { messageId: "x" }],
    ["a bad lead id", { leadId: "x" }],
    ["a bad item id", { itemId: "x" }],
    ["no photo", { photoIds: [] }],
    ["five photos", { photoIds: Array.from({ length: 5 }, (_, i) => `0f8a927d-1111-4a11-8a11-00000000000${i}`) }],
    ["the same photo twice", { photoIds: [PHOTO_A1, PHOTO_A1] }],
    ["a photo id that is not a uuid", { photoIds: ["../../x"] }],
    ["a caption of one letter", { text: "x" }],
    ["a caption over 1000", { text: "x".repeat(1001) }],
    ["a language we do not send in", { language: "fr" }],
  ])("refuses %s before anything is sent", async (_what, over) => {
    const r = await sendCatalogueAction(T, { ...send, ...over } as never);
    expect(r).toMatchObject({ ok: false });
    expect(submitOutboxMessage).not.toHaveBeenCalled();
  });

  it("explains a refusal in our words: a photo that is gone, a customer who said stop, a missing second factor, a role", async () => {
    submitOutboxMessage.mockRejectedValueOnce(refusal(422, "invalid_reference"));
    expect(await sendCatalogueAction(T, send)).toEqual({ ok: false, error: "One of the photos is no longer available. Reload the page and choose again. Nothing was sent." });
    submitOutboxMessage.mockRejectedValueOnce(refusal(409, "customer_stopped"));
    expect(await sendCatalogueAction(T, send)).toEqual({ ok: false, error: "This customer asked us to stop. Nothing more is sent or called." });
    submitOutboxMessage.mockRejectedValueOnce(refusal(403, "forbidden"));
    expect(await sendCatalogueAction(T, send)).toEqual({ ok: false, error: "Your role does not allow this. Nothing was changed." });
    submitOutboxMessage.mockRejectedValueOnce(refusal(500, "boom"));
    expect(await sendCatalogueAction(T, send)).toEqual({ ok: false, error: "That did not work. Nothing was changed. Try again." });
  });

  it("a rejected session goes to sign-in", async () => {
    submitOutboxMessage.mockRejectedValue(new ApiAuthError("x"));
    await expect(sendCatalogueAction(T, send)).rejects.toThrow("NEXT_REDIRECT:/login");
  });

  it("the same message id twice is the API's replay, not a second message from this side", async () => {
    submitOutboxMessage.mockResolvedValue({ ...answer({}), replayed: true });
    await sendCatalogueAction(T, send);
    await sendCatalogueAction(T, send);
    expect(submitOutboxMessage.mock.calls.map((c) => c[2].messageId)).toEqual([MSG, MSG]);
  });
});
void PRICE_JSON;
