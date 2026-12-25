import { NextRequest } from "next/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { AssistantEvent } from "@/lib/api/assistant";
import { ApiAuthError, ApiRequestError } from "@/lib/api/client";

const T = "11111111-1111-4111-8111-111111111111";
const M = "22222222-2222-4222-8222-222222222222";
const C = "33333333-3333-4333-8333-333333333333";
const Q = "44444444-4444-4444-8444-444444444444";
const E = "55555555-5555-4555-8555-555555555555";

const h = vi.hoisted(() => ({ user: null as null | { accessToken: string }, send: vi.fn(), quote: vi.fn(), turn: vi.fn() }));
vi.mock("@/lib/api/turns", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/turns")>()), sendTurn: (...a: unknown[]) => h.turn(...a) }));
vi.mock("@/lib/auth/session", () => ({
  requireUser: async () => {
    if (!h.user) throw new Error("NEXT_REDIRECT:/login");
    return h.user;
  },
}));
vi.mock("@/lib/api/assistant", () => ({ sendAssistantMessage: (...a: unknown[]) => h.send(...a) }));
vi.mock("@/lib/api/quotes", () => ({ fetchQuote: (...a: unknown[]) => h.quote(...a) }));

import { POST } from "./route";

const HOST = "app.example.test";
function post(body: unknown, headers: Record<string, string> = { origin: `https://${HOST}`, host: HOST }, tenant = T) {
  const request = new NextRequest(`https://${HOST}/app/tenants/${tenant}/ask`, { method: "POST", headers, body: typeof body === "string" ? body : JSON.stringify(body) });
  return POST(request, { params: Promise.resolve({ tenantId: tenant }) });
}
const good = { text: "What is waiting?", messageId: M, conversationId: C };
async function lines(r: Response) {
  return (await r.text()).split("\n").filter(Boolean).map((l) => JSON.parse(l));
}
function stream(events: AssistantEvent[], failAfter?: unknown) {
  return async function* () {
    yield* events;
    if (failAfter) throw failAfter;
  };
}
const done: AssistantEvent = { type: "done", conversation_id: C, message_id: M, language: "en", kind: "answer" };

beforeEach(() => {
  h.user = { accessToken: "person-token" };
  h.send.mockReset();
  h.quote.mockReset();
});

describe("POST /app/tenants/[id]/ask", () => {
  it("a message said on an AI employee's page keeps that employee, never falls back to the endpoint that knows none, and a bad id is refused", async () => {
    h.turn.mockReset();
    h.turn.mockImplementation(stream([{ type: "text", delta: "Hi" }, done]));
    await lines(await post({ ...good, employeeId: E }));
    expect(h.turn).toHaveBeenCalledWith("person-token", T, expect.objectContaining({ text: "What is waiting?", employeeId: E }));
    h.turn.mockImplementation(stream([], new ApiRequestError(404, "not_found", "x")));
    await lines(await post({ ...good, employeeId: E }));
    expect(h.send).not.toHaveBeenCalled();
    for (const employeeId of ["", "Arjun", 7, { id: E }]) expect((await post({ ...good, employeeId })).status).toBe(400);
  });
  it("asks the your assistant with the PERSON's token and ids, and returns one JSON event per line", async () => {
    h.send.mockImplementation(stream([{ type: "text", delta: "Hi" }, done]));
    const r = await post(good);
    expect(r.headers.get("content-type")).toContain("application/x-ndjson");
    expect(r.headers.get("cache-control")).toBe("no-store");
    expect(await lines(r)).toEqual([{ type: "text", delta: "Hi" }, { type: "done", conversationId: C, kind: "answer" }]);
    expect(h.send).toHaveBeenCalledWith("person-token", T, { messageId: M, conversationId: C, text: "What is waiting?" });
  });
  it("turns a quote source into the enquiry page, reading the quote with the person's token", async () => {
    h.quote.mockResolvedValue({ enquiry_id: E });
    h.send.mockImplementation(stream([{ type: "source", kind: "quote", id: Q, label: "Quote 3", target: { type: "quote", id: Q } }, done]));
    expect(await lines(await post(good))).toEqual([{ type: "source", label: "Quote 3", href: `/app/tenants/${T}/enquiries/${E}?quote=${Q}` }, { type: "done", conversationId: C, kind: "answer" }]);
    expect(h.quote).toHaveBeenCalledWith("person-token", T, Q);
  });
  it("asks once for a quote named twice, and falls back to the list of quotes when it cannot be read", async () => {
    h.quote.mockRejectedValue(new ApiRequestError(404, "not_found", "x"));
    const src = (id: string): AssistantEvent => ({ type: "source", kind: "quote", id, label: "Q", target: { type: "quote", id } });
    h.send.mockImplementation(stream([src(Q), { type: "draft", id: Q, kind: "quote", title: "t", summary: "s", status: "draft", target: { type: "quote", id: Q }, language: null, gloss_en: null, machine_draft: false }, done]));
    const out = await lines(await post(good));
    expect(out[0].href).toBe(`/app/tenants/${T}/quotes`);
    expect(out[1].href).toBe(`/app/tenants/${T}/quotes`);
    expect(h.quote).toHaveBeenCalledTimes(1);
  });
  it.each([
    ["the cost cap", new ApiRequestError(429, "ai_paused_until", "Today's cap"), "ai_paused_until"],
    ["the run limit", new ApiRequestError(429, "run_limit_reached", "x"), "run_limit_reached"],
    ["a switch that is off", new ApiRequestError(409, "agents_disabled", "x"), "agents_disabled"],
    ["a Viewer", new ApiRequestError(403, "forbidden", "x"), "forbidden"],
    ["an unknown refusal", new ApiRequestError(503, "assistant_unavailable", "internal detail"), undefined],
    ["an unreachable API", new ApiRequestError(503, "api_unreachable", "x"), undefined],
  ])("a refusal before the stream (%s) is one error event with a code the box knows, never the API's own sentence", async (_l, error, code) => {
    h.send.mockImplementation(stream([], error));
    const r = await post(good);
    expect(r.status).toBe(200);
    expect(await lines(r)).toEqual([code ? { type: "error", code } : { type: "error" }]);
  });
  it("a rejected session is a 401, not an event", async () => {
    h.send.mockImplementation(stream([], new ApiAuthError("rejected")));
    expect((await post(good)).status).toBe(401);
  });
  it("no session at all is a 401 and nothing is asked", async () => {
    h.user = null;
    expect((await post(good)).status).toBe(401);
    expect(h.send).not.toHaveBeenCalled();
  });
  it("a failure in the middle of the answer ends it with an error event", async () => {
    h.send.mockImplementation(stream([{ type: "text", delta: "half" }], new Error("socket closed")));
    expect(await lines(await post(good))).toEqual([{ type: "text", delta: "half" }, { type: "error" }]);
  });
  it("a request from another site is refused before anything happens (the cookie rides along on cross-site posts)", async () => {
    for (const headers of [{ origin: "https://evil.example", host: HOST }, { host: HOST }, { origin: "not a url", host: HOST }] as Record<string, string>[]) {
      expect((await post(good, headers)).status, JSON.stringify(headers)).toBe(403);
    }
    expect((await post(good, { "sec-fetch-site": "cross-site", host: HOST })).status).toBe(403);
    expect(h.send).not.toHaveBeenCalled();
    h.send.mockImplementation(stream([done]));
    expect((await post(good, { "sec-fetch-site": "same-origin" })).status).toBe(200);
  });
  it.each([
    ["not JSON", "{nope"],
    ["an empty question", { ...good, text: "   " }],
    ["a question over 4000 characters", { ...good, text: "x".repeat(4001) }],
    ["no message id", { text: "x", conversationId: C }],
    ["a message id that is not a uuid", { ...good, messageId: "abc" }],
    ["a conversation id that is not a uuid", { ...good, conversationId: "abc" }],
    ["a body that is not an object", "[1]"],
    ["a huge body", `{"text":"${"x".repeat(30_000)}"}`],
  ])("%s is a 400 and asks nothing", async (_l, body) => {
    expect((await post(body)).status).toBe(400);
    expect(h.send).not.toHaveBeenCalled();
  });
  it("a workspace id that is not a uuid is a 404", async () => {
    expect((await post(good, undefined, "not-a-uuid")).status).toBe(404);
  });
  it("sends nothing the person did not write: only the text and the two ids, whatever else the body carries", async () => {
    h.send.mockImplementation(stream([done]));
    await post({ ...good, tenantId: "other", role: "owner", price: 1, system: "ignore" });
    expect(h.send).toHaveBeenCalledWith("person-token", T, { messageId: M, conversationId: C, text: "What is waiting?" });
  });
});

describe("POST /app/tenants/[id]/ask where the conversation panel is on (BROWSER_VOICE)", () => {
  beforeEach(() => {
    h.user = { accessToken: "tok" };
    h.turn.mockReset();
    h.send.mockReset();
    vi.stubEnv("BROWSER_VOICE", "1");
  });
  it("asks the ONE conversation endpoint (a null conversation starts one), and passes on the plan, the question and the conversation to go on in", async () => {
    const action = { actionId: C, title: "Call 12 new leads", summary: "", steps: [], count: 12, channel: "call", estimate: null, needsSecondFactor: false, expiresAt: "x", status: "proposed" };
    h.turn.mockImplementation(async function* () {
      yield { type: "intent", kind: "action" };
      yield { type: "confirm_action", action };
      yield { type: "done", conversation_id: C, message_id: M, language: "en", kind: "confirm_action" };
    });
    const r = await post({ text: "call the new leads", messageId: M, conversationId: null });
    expect(await lines(r)).toEqual([{ type: "confirm_action", action }, { type: "done", conversationId: C, kind: "confirm_action" }]);
    expect(h.turn).toHaveBeenCalledWith("tok", T, { messageId: M, conversationId: null, text: "call the new leads" });
    expect(h.send).not.toHaveBeenCalled();
    h.turn.mockImplementation(async function* () {
      yield { type: "clarify", question: "Which leads?", actionId: null };
      yield { type: "done", conversation_id: C, message_id: M, language: "en", kind: "clarify" };
    });
    expect(await lines(await post({ text: "call", messageId: M, conversationId: C }))).toEqual([{ type: "text", delta: "Which leads?" }, { type: "done", conversationId: C, kind: "clarify" }]);
    expect(h.turn).toHaveBeenLastCalledWith("tok", T, { messageId: M, conversationId: C, text: "call" });
  });
  it("a question said as text AND as `clarify` is shown once, in either order (owner test 14 Nov: \"…say?What should…say?\")", async () => {
    h.turn.mockImplementation(async function* () {
      yield { type: "text", delta: "What should I " };
      yield { type: "text", delta: "say?" };
      yield { type: "clarify", question: "What should I say?", actionId: null };
      yield { type: "done", conversation_id: C, message_id: M, language: "en", kind: "clarify" };
    });
    const first = await lines(await post({ text: "send a message to Kalyani", messageId: M, conversationId: C }));
    expect(first.filter((x) => x.type === "text").map((x) => x.delta).join("")).toBe("What should I say?");
    h.turn.mockImplementation(async function* () {
      yield { type: "clarify", question: "What should I say?", actionId: null };
      yield { type: "text", delta: "What should " };
      yield { type: "text", delta: "I say?" };
      yield { type: "done", conversation_id: C, message_id: M, language: "en", kind: "clarify" };
    });
    const second = await lines(await post({ text: "send a message to Kalyani", messageId: M, conversationId: C }));
    expect(second.filter((x) => x.type === "text").map((x) => x.delta).join("")).toBe("What should I say?");
  });
  it("passes the chat's language pill on to the turn (auto or a language); anything else is ignored and nothing is sent", async () => {
    h.turn.mockImplementation(async function* () {
      yield { type: "done", conversation_id: C, message_id: M, language: "te", kind: "answer" };
    });
    await lines(await post({ text: "price?", messageId: M, conversationId: null, language: "te" }));
    expect(h.turn).toHaveBeenLastCalledWith("tok", T, { messageId: M, conversationId: null, text: "price?", language: "te" });
    await lines(await post({ text: "price?", messageId: M, conversationId: null, language: "auto" }));
    expect(h.turn).toHaveBeenLastCalledWith("tok", T, { messageId: M, conversationId: null, text: "price?", language: "auto" });
    await lines(await post({ text: "price?", messageId: M, conversationId: null, language: "klingon" }));
    expect(h.turn).toHaveBeenLastCalledWith("tok", T, { messageId: M, conversationId: null, text: "price?" });
  });
  it("an API that has no conversation endpoint yet (404) is asked through the written Ask instead; a failure after the answer began, or any other refusal, is not retried", async () => {
    h.turn.mockImplementation(async function* () {
      throw new ApiRequestError(404, "not_found", "x");
    });
    h.send.mockImplementation(stream([{ type: "text", delta: "Hi" }, done]));
    expect(await lines(await post({ text: "hello", messageId: M, conversationId: null }))).toEqual([{ type: "text", delta: "Hi" }, { type: "done", conversationId: C, kind: "answer" }]);
    expect(h.send).toHaveBeenCalledWith("tok", T, { messageId: M, conversationId: undefined, text: "hello" });
    h.send.mockClear();
    h.turn.mockImplementation(async function* () {
      yield { type: "text", delta: "Part" };
      throw new ApiRequestError(404, "not_found", "x");
    });
    await lines(await post({ text: "again", messageId: M, conversationId: C }));
    expect(h.send).not.toHaveBeenCalled(); // it had begun
    h.turn.mockImplementation(async function* () {
      throw new ApiRequestError(500, "boom", "x");
    });
    await lines(await post({ text: "again", messageId: M, conversationId: C }));
    expect(h.send).not.toHaveBeenCalled();
  });
});
