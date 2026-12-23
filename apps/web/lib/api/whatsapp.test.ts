import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiContractError } from "./client";

const apiRequest = vi.fn();
vi.mock("./client", async (importOriginal) => ({ ...(await importOriginal<typeof import("./client")>()), apiRequest: (...a: unknown[]) => apiRequest(...a) }));

import { listChatTemplates, sendChatTemplate, submitTemplate, submitTemplateDrafts, syncTemplates, activateWhatsapp, connectionState, disableWhatsapp, getThread, getWhatsappAccount, listConversations, markConversationRead, parseAccount, parseConversationPage, parseThread, putWhatsappAccount } from "./whatsapp";

const T = "22222222-2222-4222-8222-222222222222";
const L = "33333333-3333-4333-8333-333333333333";
const ACCOUNT = { configured: true, status: "active", waba_id: "123456789", phone_number_id: "987654321", display_phone: "+91 98765 43210", coexistence: false, token_ref: "SHOP_TOKEN", token_available: true, updated_at: "2026-10-12T10:00:00Z" };
beforeEach(() => vi.clearAllMocks());

describe("the number's four states", () => {
  it("no account is 'not connected'", () => {
    expect(connectionState(parseAccount({ configured: false, status: "none" }))).toEqual({ state: "not_connected", why: null });
  });
  it("saved but not switched on is 'connecting'; active with its secret is 'connected'", () => {
    expect(connectionState(parseAccount({ ...ACCOUNT, status: "pending" })).state).toBe("connecting");
    expect(connectionState(parseAccount(ACCOUNT)).state).toBe("connected");
  });
  it("switched off, or without its secret on the server, 'needs attention', and says which", () => {
    expect(connectionState(parseAccount({ ...ACCOUNT, status: "disabled" }))).toEqual({ state: "needs_attention", why: "disabled" });
    expect(connectionState(parseAccount({ ...ACCOUNT, token_available: false }))).toEqual({ state: "needs_attention", why: "token_missing" });
    expect(connectionState(parseAccount({ ...ACCOUNT, status: "disabled", number_moved: true }))).toEqual({ state: "needs_attention", why: "moved" });
    // C1 #1734: why it is off (a moved number is said first)
    expect(connectionState(parseAccount({ ...ACCOUNT, status: "disabled", disconnect_reason: "by_owner" }))).toEqual({ state: "needs_attention", why: "by_owner" });
    expect(connectionState(parseAccount({ ...ACCOUNT, status: "disabled", disconnect_reason: "by_meta" }))).toEqual({ state: "needs_attention", why: "by_meta" });
    expect(connectionState(parseAccount({ ...ACCOUNT, status: "disabled", disconnect_reason: "by_meta", number_moved: true }))).toEqual({ state: "needs_attention", why: "moved" });
    expect(connectionState(parseAccount({ ...ACCOUNT, status: "disabled", disconnect_reason: "who_knows" }))).toEqual({ state: "needs_attention", why: "disabled" });
    expect(connectionState(parseAccount({ ...ACCOUNT, number_moved: "yes" }))).toEqual({ state: "connected", why: null }); // only true counts
    expect(connectionState(parseAccount({ ...ACCOUNT, status: "pending", token_available: false }))).toEqual({ state: "needs_attention", why: "token_missing" });
  });
  it("a status we do not know, or a token_ref with spaces, is a contract error", () => {
    expect(() => parseAccount({ ...ACCOUNT, status: "broken" })).toThrow(ApiContractError);
    expect(() => parseAccount({ ...ACCOUNT, token_ref: "a b" })).toThrow(ApiContractError);
  });
});

describe("the account calls", () => {
  it("reads it; saves it with the typed ids and the name of the secret; switches it on and off", async () => {
    apiRequest.mockResolvedValue(ACCOUNT);
    expect((await getWhatsappAccount("tok", T)).configured).toBe(true);
    expect(apiRequest).toHaveBeenLastCalledWith(`/v1/tenants/${T}/whatsapp/account`, "tok");
    await putWhatsappAccount("tok", T, { wabaId: " 123456789 ", phoneNumberId: "987654321", displayPhone: "", coexistence: true, tokenRef: "SHOP_TOKEN" });
    expect(apiRequest).toHaveBeenLastCalledWith(`/v1/tenants/${T}/whatsapp/account`, "tok", { method: "PUT", body: JSON.stringify({ waba_id: "123456789", phone_number_id: "987654321", coexistence: true, token_ref: "SHOP_TOKEN" }) });
    apiRequest.mockClear();
    apiRequest.mockResolvedValueOnce({ id: "x", status: "active" }).mockResolvedValueOnce(ACCOUNT);
    expect((await activateWhatsapp("tok", T)).configured).toBe(true);
    expect(apiRequest).toHaveBeenNthCalledWith(1, `/v1/tenants/${T}/whatsapp/account/activate`, "tok", { method: "POST" });
    expect(apiRequest).toHaveBeenNthCalledWith(2, `/v1/tenants/${T}/whatsapp/account`, "tok"); // read again: what is true, not what was asked
    apiRequest.mockClear();
    apiRequest.mockResolvedValueOnce({ id: "x", status: "disabled" }).mockResolvedValueOnce({ ...ACCOUNT, status: "disabled" });
    expect(connectionState(await disableWhatsapp("tok", T)).state).toBe("needs_attention");
    expect(apiRequest).toHaveBeenNthCalledWith(1, `/v1/tenants/${T}/whatsapp/account/disable`, "tok", { method: "POST" });
  });
});

describe("the inbox", () => {
  const CONV = { lead_id: L, contact_id: "x", name: "Ravi Kumar", company: "WhatsApp customer 3fa9c1", phone: "+919876543210", last_at: "2026-10-12T10:00:00Z", last_direction: "in", preview: "Do you have red sarees?", last_inbound_at: "2026-10-12T10:00:00Z", window_open: true, window_expires_at: "2026-10-13T10:00:00Z", unread: true, stopped: false };
  it("reads the threads and drops the phone number (the screen has no use for it)", async () => {
    apiRequest.mockResolvedValue({ conversations: [CONV], next_before: null });
    const p = await listConversations("tok", T, { limit: 20, before: "2026-10-12T09:00:00Z" });
    expect(p.conversations[0]).toMatchObject({ lead_id: L, name: "Ravi Kumar", unread: true, window_open: true });
    expect(JSON.stringify(p)).not.toContain("9876543210");
    expect(apiRequest).toHaveBeenCalledWith(`/v1/tenants/${T}/conversations?limit=20&before=2026-10-12T09%3A00%3A00Z`, "tok");
  });
  it("carries the API's display_name of a thread and of a conversation (absent from an older API)", () => {
    expect(parseConversationPage({ conversations: [{ ...CONV, display_name: "Number ending 3210" }], next_before: null }).conversations[0].display_name).toBe("Number ending 3210");
    expect(parseConversationPage({ conversations: [CONV], next_before: null }).conversations[0].display_name).toBeNull();
  });
  it("a conversation with a direction we do not know is still listed (as the customer's, logged), and one that is not a conversation at all is left out, never a broken list", () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);
    const error = vi.spyOn(console, "error").mockImplementation(() => undefined);
    const page = parseConversationPage({ conversations: [{ ...CONV, last_direction: "sideways" }, { ...CONV, lead_id: "nope" }], next_before: null });
    expect(page.conversations.map((c) => c.last_direction)).toEqual(["in"]);
    expect(warn).toHaveBeenCalledWith(expect.stringContaining('"sideways"'));
    warn.mockRestore();
    error.mockRestore();
  });
  const THREAD = {
    lead_id: L, contact_id: "x", name: "Ravi Kumar", phone: "+919876543210", stopped: false, whatsapp_consent: "granted", window_open: true, window_expires_at: "2026-10-13T10:00:00Z", next_before: null,
    items: [
      { direction: "out", id: "44444444-4444-4444-8444-444444444444", at: "2026-10-12T10:05:00Z", text: "Yes, we have red sarees.", status: "needs_approval", reason: "money", source: "owner", delivery: null, delivered_at: null, read_at: null, delivery_error: null, failure_code: null, photos: 0 },
      { direction: "in", id: "55555555-5555-4555-8555-555555555555", at: "2026-10-12T10:00:00Z", text: "Do you have red sarees?" },
    ],
  };
  it("reads a thread: what we sent with its state and reason, what they sent as text", async () => {
    apiRequest.mockResolvedValue(THREAD);
    const t = await getThread("tok", T, L);
    expect(t.items[0]).toMatchObject({ direction: "out", status: "needs_approval", reason: "money", delivery: null });
    expect(t.items[1]).toMatchObject({ direction: "in", status: null, reason: null });
    expect(JSON.stringify(t)).not.toContain("9876543210");
    expect(t.whatsapp_consent).toBe("granted");
  });
  it("an outgoing message with a state or a delivery word we do not know is still shown (unknown status, no delivery), logged, never a broken chat", () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);
    expect(parseThread({ ...THREAD, items: [{ ...THREAD.items[0], status: "teleported" }] }).items[0]).toMatchObject({ direction: "out", status: "unknown" });
    expect(parseThread({ ...THREAD, items: [{ ...THREAD.items[0], delivery: "lost" }] }).items[0]).toMatchObject({ delivery: null });
    expect(parseThread({ ...THREAD, items: [{ ...THREAD.items[0], direction: "sideways" }] }).items[0]).toMatchObject({ direction: "in", status: null });
    expect(warn).toHaveBeenCalled();
    warn.mockRestore();
  });
  it("marks a thread read with a POST, and refuses a lead id that is not one", async () => {
    apiRequest.mockResolvedValue(null);
    await markConversationRead("tok", T, L);
    expect(apiRequest).toHaveBeenCalledWith(`/v1/tenants/${T}/conversations/${L}/read`, "tok", { method: "POST" });
    await expect(getThread("tok", T, "nope")).rejects.toThrow(ApiContractError);
  });
});

describe("the approved templates of one chat (24 hour window closed)", () => {
  const TPL = { id: "77777777-7777-4777-8777-777777777771", name: "lead_ack", language: "en", purpose: "lead_ack", preview: "Hello Ravi, thank you for contacting Sri Lakshmi Silks.", variables: [{ key: "first_name", label: "First name", value: "Ravi", editable: false }] };
  it("reads the list for this lead; one row that is not the contract's shape is left out, the rest load", async () => {
    apiRequest.mockResolvedValueOnce({ items: [TPL, { id: "not-an-id" }] });
    const got = await listChatTemplates("tok", T, L);
    expect(apiRequest).toHaveBeenCalledWith(`/v1/tenants/${T}/conversations/${L}/templates`, "tok");
    expect(got).toHaveLength(1);
    expect(got[0]).toMatchObject({ name: "lead_ack", preview: expect.stringContaining("Sri Lakshmi Silks"), variables: [{ key: "first_name", label: "First name", value: "Ravi" }] });
  });
  it("an empty list is none approved", async () => {
    apiRequest.mockResolvedValueOnce({ items: [] });
    expect(await listChatTemplates("tok", T, L)).toEqual([]);
  });
  it("sends the template id ONLY (no words, no variables) and returns the outbox's state and reason", async () => {
    apiRequest.mockResolvedValueOnce({ message: { status: "blocked", reason: "no_opt_in" }, replayed: false });
    const out = await sendChatTemplate("tok", T, L, TPL.id);
    expect(out).toEqual({ status: "blocked", reason: "no_opt_in" });
    const [path, , init] = apiRequest.mock.calls[0] as [string, string, { method: string; body: string }];
    expect(path).toBe(`/v1/tenants/${T}/conversations/${L}/template`);
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({ template_id: TPL.id });
  });
});

describe("sending the templates for review (Owner and Admin)", () => {
  const TID = "77777777-7777-4777-8777-777777777771";
  const ROW = { id: TID, name: "lead_ack", language: "en", purpose: "followup", status: "submitted", opt_out_label: "Stop promotions" };
  it("send-all posts without a body and reads the counts and the templates as they stand now", async () => {
    apiRequest.mockResolvedValueOnce({ submitted: 2, refused: 1, templates: [ROW] });
    const out = await submitTemplateDrafts("tok", T);
    expect(out).toMatchObject({ submitted: 2, refused: 1, templates: [{ name: "lead_ack", status: "submitted", optOutLabel: "Stop promotions" }] });
    const [path, , init] = apiRequest.mock.calls[0] as [string, string, { method: string; body?: string }];
    expect(path).toBe(`/v1/tenants/${T}/whatsapp/templates/submit-drafts`);
    expect(init.method).toBe("POST");
    expect(init.body).toBeUndefined();
  });
  it("a person with no authenticator confirms with a button: send-all and send-one then carry `confirm: true` (owner 20 Nov, C1 #975); with one, still no body", async () => {
    apiRequest.mockResolvedValueOnce({ submitted: 1, refused: 0, templates: [ROW] });
    await submitTemplateDrafts("tok", T, true);
    expect((apiRequest.mock.calls[0] as [string, string, { body?: string }])[2].body).toBe('{"confirm":true}');
    apiRequest.mockResolvedValueOnce({ template: ROW });
    await submitTemplate("tok", T, TID, true);
    expect((apiRequest.mock.calls[1] as [string, string, { body?: string }])[2].body).toBe('{"confirm":true}');
    apiRequest.mockResolvedValueOnce({ template: ROW });
    await submitTemplate("tok", T, TID);
    expect((apiRequest.mock.calls[2] as [string, string, { body?: string }])[2].body).toBeUndefined();
  });
  it("send-all reads the drafts WhatsApp did not take, each with its code, its reason and what WhatsApp said; one bad row is left out; meta_name rides on the template", async () => {
    apiRequest.mockResolvedValueOnce({
      submitted: 1,
      refused: 2,
      failed: [{ id: TID, name: "visit_reminder", language: "te", code: "name_exists", reason: "WhatsApp already holds a template with this name in this language.", meta_code: 100, meta_subcode: 2388, meta_message: "Content in this language already exists." }, { id: "nope" }],
      templates: [{ ...ROW, meta_name: "lead_ack_v2" }],
    });
    const out = await submitTemplateDrafts("tok", T);
    expect(out.failed).toEqual([{ id: TID, name: "visit_reminder", language: "te", code: "name_exists", reason: "WhatsApp already holds a template with this name in this language.", metaMessage: "Content in this language already exists." }]);
    expect(out.templates[0].metaName).toBe("lead_ack_v2");
  });
  it("send-all reads `renamed` (the drafts sent under a new name); an API without it reads as none", async () => {
    apiRequest.mockResolvedValueOnce({ submitted: 1, refused: 0, renamed: [{ id: TID, name: "visit_reminder", language: "te", meta_name: "visit_reminder_v2" }, { id: "nope" }], templates: [ROW] });
    expect((await submitTemplateDrafts("tok", T)).renamed).toEqual([{ id: TID, name: "visit_reminder", language: "te", metaName: "visit_reminder_v2" }]);
    apiRequest.mockResolvedValueOnce({ submitted: 1, refused: 0, templates: [ROW] });
    expect((await submitTemplateDrafts("tok", T)).renamed).toEqual([]);
  });
  it("an API from before the list sends no `failed`: the answer still reads, with none listed", async () => {
    apiRequest.mockResolvedValueOnce({ submitted: 2, refused: 0, templates: [ROW] });
    expect((await submitTemplateDrafts("tok", T)).failed).toEqual([]);
  });
  it("one template: its own path, the template back", async () => {
    apiRequest.mockResolvedValueOnce({ template: ROW });
    expect((await submitTemplate("tok", T, TID)).status).toBe("submitted");
    expect(apiRequest.mock.calls[0][0]).toBe(`/v1/tenants/${T}/whatsapp/templates/${TID}/submit`);
  });
  it("a template id that is not an id never reaches the API", async () => {
    await expect(submitTemplate("tok", T, "../x")).rejects.toBeInstanceOf(ApiContractError);
    expect(apiRequest).not.toHaveBeenCalled();
  });
  it("sync reads how many changed", async () => {
    apiRequest.mockResolvedValueOnce({ changed: 1, templates: [{ ...ROW, status: "approved", opt_out_label: null }] });
    const out = await syncTemplates("tok", T);
    expect(out.changed).toBe(1);
    expect(out.templates[0]).toMatchObject({ status: "approved", optOutLabel: null });
    expect(apiRequest.mock.calls[0][0]).toBe(`/v1/tenants/${T}/whatsapp/templates/sync`);
  });
});
