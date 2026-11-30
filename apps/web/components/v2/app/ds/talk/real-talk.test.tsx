import { act, cleanup, fireEvent, render, renderHook, screen } from "@testing-library/react";
import * as React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import type { AudioIO, SocketLike } from "@/lib/browser-voice/client";

import { AskVoiceContext } from "../../today/ask/ask-store";
import type { BrowserVoice } from "../../today/ask/browser-voice";
import { LevelBars, TalkLiveBody } from "./TalkLive";
import { CHANGE_DECISION } from "@/lib/browser-voice/protocol";
import { AUTO_RETRY_MS, PLAN_ANSWER_MS, planOf, REAL_CONNECT_MS, useRealTalk } from "./use-real-talk";
import { useTalkLive, type TalkLive } from "./use-talk-live";

const dict = appDict("en") as Record<string, string>;
const WORDS = Object.fromEntries(Object.entries(dict).filter(([k]) => k.startsWith("dst.") || k.startsWith("tv6.talk.") || k.startsWith("bv.")));
const json = (o: unknown): string => JSON.stringify(o);
const ACTION = "55555555-5555-4555-8555-555555555555";
const BASE = "/app/tenants/22222222-2222-4222-8222-222222222222";
const VOICE = { url: "wss://x/v1/tenants/t/voice-chat", tokenUrl: `${BASE}/voice-token`, language: "te", words: {}, languageNames: {} } as unknown as BrowserVoice;

class FakeSocket implements SocketLike {
  binaryType = "blob";
  readyState = 0;
  sent: (string | ArrayBuffer)[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((e: { data: unknown }) => void) | null = null;
  onclose: ((e: { code: number; reason: string }) => void) | null = null;
  onerror: (() => void) | null = null;
  send(d: string | ArrayBuffer) {
    this.sent.push(d);
  }
  close() {
    this.readyState = 3;
  }
  open() {
    this.readyState = 1;
    this.onopen?.();
  }
  say(m: unknown) {
    this.onmessage?.({ data: typeof m === "string" ? m : json(m) });
  }
  drop(code = 1006) {
    this.readyState = 3;
    this.onclose?.({ code, reason: "" });
  }
  types() {
    return this.sent.map((s) => (typeof s === "string" ? (JSON.parse(s) as { type: string }).type : "audio"));
  }
}
function fakeAudio(opts: { deny?: boolean } = {}) {
  let frame: ((pcm: ArrayBuffer, level: number) => void) | null = null;
  const calls = { closed: 0, micStopped: 0, flushed: 0, muted: [] as boolean[] };
  const io: AudioIO = {
    startMic: async (cb) => {
      if (opts.deny) throw new Error("NotAllowedError");
      frame = cb;
    },
    stopMic: () => void calls.micStopped++,
    mute: (on) => void calls.muted.push(on),
    play: () => undefined,
    flush: () => void calls.flushed++,
    playing: () => false,
    close: () => void calls.closed++,
    analyser: () => null,
  };
  return { io, calls, frame: (level = 0.01) => frame?.(new ArrayBuffer(640), level) };
}

let sockets: FakeSocket[];
let audio: ReturnType<typeof fakeAudio>;
const confirm = vi.fn();
const askConsent = vi.fn();
const setup = (over: { deny?: boolean; language?: "te"; stt?: "te" } = {}) => {
  audio = fakeAudio(over);
  return renderHook(() => useRealTalk(VOICE, { base: BASE, ...(over.language ? { language: over.language } : {}), ...(over.stt ? { stt: over.stt } : {}), audioFactory: () => audio.io, socketFactory: () => (sockets.push(new FakeSocket()), sockets.at(-1) as FakeSocket), confirm, askConsent }));
};
const flush = () => act(async () => void (await Promise.resolve()));
const begin = async (hook: ReturnType<typeof setup>) => {
  act(() => hook.result.current.start());
  await flush();
  await flush();
};
const ready = async (hook: ReturnType<typeof setup>) => {
  await begin(hook);
  const s = sockets.at(-1) as FakeSocket;
  act(() => {
    s.open();
    s.say({ type: "ready", session_id: "s", language: "te", limits: { session_seconds: 600 } });
    s.say({ type: "state", state: "listening", step: null });
  });
};

beforeEach(() => {
  sockets = [];
  confirm.mockReset();
  askConsent.mockReset();
  vi.stubGlobal("fetch", vi.fn(async () => ({ ok: true, json: async () => ({ token: "tok" }) })));
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("Talk live is part of the ONE conversation (owner, 14 Nov)", () => {
  it("starts in the conversation of the thread, adopts the id the API gives, and says when it ended", async () => {
    audio = fakeAudio();
    const adopt = vi.fn();
    const ended = vi.fn();
    const conversation = { get: () => "66666666-6666-4666-8666-666666666666", adopt, ended };
    const h = renderHook(() => useRealTalk(VOICE, { base: BASE, audioFactory: () => audio.io, socketFactory: () => (sockets.push(new FakeSocket()), sockets.at(-1) as FakeSocket), conversation }));
    await begin(h as unknown as ReturnType<typeof setup>);
    const s = sockets.at(-1) as FakeSocket;
    act(() => s.open());
    const start = JSON.parse(s.sent[0] as string) as { type: string; conversation_id?: string };
    expect(start.type).toBe("start");
    expect(start.conversation_id).toBe("66666666-6666-4666-8666-666666666666");
    act(() => s.say({ type: "ready", session_id: "s", language: "te", conversation_id: "77777777-7777-4777-8777-777777777777", limits: {} }));
    expect(adopt).toHaveBeenCalledWith("77777777-7777-4777-8777-777777777777");
    expect(ended).not.toHaveBeenCalled();
    act(() => h.result.current.end());
    await flush();
    expect(ended).toHaveBeenCalledTimes(1);
  });
});

describe("a practice call (C1's practice-call contract)", () => {
  const practising = () => {
    audio = fakeAudio();
    const conversation = { get: () => "66666666-6666-4666-8666-666666666666", adopt: vi.fn(), ended: vi.fn() };
    return renderHook(() => useRealTalk(VOICE, { base: BASE, practice: { employeeId: "22222222-2222-4222-8222-222222222222" }, stt: "te", conversation, audioFactory: () => audio.io, socketFactory: () => (sockets.push(new FakeSocket()), sockets.at(-1) as FakeSocket) }));
  };
  it("starts as practice_call with the chosen employee: no pinned recogniser and no conversation thread, as a real call has neither", async () => {
    const h = practising();
    await begin(h as unknown as ReturnType<typeof setup>);
    const s = sockets.at(-1) as FakeSocket;
    act(() => s.open());
    expect(JSON.parse(s.sent[0] as string)).toEqual({ type: "start", access_token: "tok", language: "te", mode: "practice_call", employee_id: "22222222-2222-4222-8222-222222222222" });
  });
  it("keeps what a real call would do about not being called: 'yes' is not taken back, it stays after the card closes, and the next call starts clean", async () => {
    const h = practising();
    await begin(h as unknown as ReturnType<typeof setup>);
    const s = sockets.at(-1) as FakeSocket;
    act(() => {
      s.open();
      s.say({ type: "ready", session_id: "s", language: "te", limits: {} });
      s.say({ type: "practice_outcome", do_not_call: "unsure" });
    });
    expect(h.result.current.outcome).toBe("unsure");
    act(() => {
      s.say({ type: "practice_outcome", do_not_call: "yes" });
      s.say({ type: "practice_outcome", do_not_call: "unsure" });
    });
    expect(h.result.current.outcome).toBe("yes");
    act(() => h.result.current.end());
    await flush();
    expect([h.result.current.active, h.result.current.outcome]).toEqual([false, "yes"]);
    await begin(h as unknown as ReturnType<typeof setup>);
    expect(h.result.current.outcome).toBeNull();
  });
  it("has no 30 second stop and no countdown of its own (the API asks 'are you there?'), and its quiet hang-up is a normal end", async () => {
    vi.useFakeTimers();
    const h = practising();
    await act(async () => {
      h.result.current.start();
      await vi.advanceTimersByTimeAsync(0);
    });
    const s = sockets.at(-1) as FakeSocket;
    act(() => {
      s.open();
      s.say({ type: "ready", session_id: "s", language: "te", limits: { session_seconds: 600 } });
      s.say({ type: "state", state: "listening", step: null });
    });
    await act(async () => void (await vi.advanceTimersByTimeAsync(45_000)));
    expect(s.types()).not.toContain("stop");
    expect(h.result.current.notice).toBeNull();
    act(() => s.say({ type: "limit", reason: "idle" }));
    act(() => s.drop(1000));
    expect(h.result.current.problem ?? null).toBeNull();
  });
});

describe("Talk live with the real voice", () => {
  it("is idle until start(); a tap that the browser refuses (microphone blocked) says so in words, with Try again, and no socket is opened", async () => {
    const h = setup({ deny: true });
    expect(h.result.current).toMatchObject({ real: true, active: false });
    await begin(h);
    expect(sockets).toHaveLength(0); // the socket is opened only after the microphone said yes
    expect(h.result.current.problem).toEqual({ kind: "mic", word: null, retry: true });
    expect(h.result.current.active).toBe(true); // the bar stays, showing why
  });

  it("the FIRST failure to connect is tried once more by itself (a second Talk right after the first can reach the API too early); the second failure is 'Couldn't connect' with Try again, which opens a new one and it can work", async () => {
    vi.useFakeTimers();
    const h = setup();
    act(() => h.result.current.start());
    await act(async () => void (await vi.advanceTimersByTimeAsync(0)));
    act(() => sockets[0].drop(1006));
    expect(h.result.current.problem).toBeNull(); // nothing is said yet: the bar keeps connecting
    expect(h.result.current.connecting).toBe(true);
    await act(async () => void (await vi.advanceTimersByTimeAsync(AUTO_RETRY_MS + 10)));
    expect(sockets).toHaveLength(2); // the same call, once more
    act(() => sockets[1].drop(1006));
    expect(h.result.current.problem).toEqual({ kind: "connect", word: null, retry: true });
    act(() => h.result.current.retry!());
    await act(async () => void (await vi.advanceTimersByTimeAsync(0)));
    expect(sockets).toHaveLength(3);
    expect(h.result.current.problem).toBeNull();
    act(() => {
      sockets[2].open();
      sockets[2].say({ type: "ready", session_id: "s", language: "te", limits: {} });
    });
    expect(h.result.current.connecting).toBe(false);
    expect(h.result.current.problem).toBeNull();
  });
  it("a first failure that works the second time is never shown to the person", async () => {
    vi.useFakeTimers();
    const h = setup();
    act(() => h.result.current.start());
    await act(async () => void (await vi.advanceTimersByTimeAsync(0)));
    act(() => sockets[0].drop(1006));
    await act(async () => void (await vi.advanceTimersByTimeAsync(AUTO_RETRY_MS + 10)));
    act(() => {
      sockets[1].open();
      sockets[1].say({ type: "ready", session_id: "s", language: "te", limits: {} });
    });
    expect(h.result.current.problem).toBeNull();
    expect(h.result.current.connecting).toBe(false);
    expect(h.result.current.finished).toBe(false);
  });

  it("a socket that opens but never says ready ends in 'Couldn't connect' after the wait (and one more try), never silence", async () => {
    vi.useFakeTimers();
    const h = setup();
    act(() => h.result.current.start());
    await act(async () => void (await vi.advanceTimersByTimeAsync(0)));
    act(() => sockets[0].open());
    expect(h.result.current.connecting).toBe(true);
    await act(async () => void (await vi.advanceTimersByTimeAsync(REAL_CONNECT_MS + 10))); // the first wait ends: tried once more by itself
    expect(h.result.current.problem).toBeNull();
    await act(async () => void (await vi.advanceTimersByTimeAsync(AUTO_RETRY_MS + 10)));
    expect(sockets).toHaveLength(2);
    act(() => sockets[1].open());
    await act(async () => void (await vi.advanceTimersByTimeAsync(REAL_CONNECT_MS + 10)));
    expect(h.result.current.problem?.kind).toBe("connect");
  });

  it("the token cannot be had: Couldn't connect, and no microphone is opened", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => ({ ok: false })));
    const h = setup();
    await begin(h);
    expect(h.result.current.problem?.kind).toBe("connect");
    expect(sockets).toHaveLength(0);
  });

  it("maps the API's states (paused counts as listening) and draws the words as they come: the person's interim words are replaced in place, the assistant's grow", async () => {
    const h = setup();
    await ready(h);
    const s = sockets[0];
    expect(h.result.current.state).toBe("listening");
    act(() => s.say({ type: "state", state: "thinking", step: "working" }));
    expect(h.result.current.state).toBe("thinking");
    act(() => s.say({ type: "state", state: "paused" }));
    expect(h.result.current.state).toBe("listening");
    act(() => {
      s.say({ type: "state", state: "listening" });
      s.say({ type: "transcript", text: "call every", final: false });
    });
    act(() => s.say({ type: "transcript", text: "call everyone who asked about silk", final: true }));
    act(() => {
      s.say({ type: "state", state: "speaking" });
      s.say({ type: "caption", who: "assistant", text: "Found 14 ", final: false, spoken: true });
    });
    expect(h.result.current.state).toBe("speaking");
    expect(h.result.current.lines).toEqual([
      { who: "owner", text: "call everyone who asked about silk" },
      { who: "assistant", text: "Found 14 " },
    ]);
  });

  const PLAN = { type: "confirm_action", action_id: ACTION, title: "Call 14 people", summary: "About silk sarees", steps: ["Call", "Offer a visit"], count: 14, channel: "call", estimate: { messages: 0, call_minutes: 40, cost_paise: 18000 }, expires_at: "2026-10-28T20:00:00Z", status: "proposed" };
  const sentJson = () => sockets[0].sent.filter((x): x is string => typeof x === "string").map((x) => JSON.parse(x) as Record<string, unknown>);

  it("the plan card comes from confirm_action with only the numbers the API gave (no invented calling hours); Yes goes on the voice socket and the API's `action` message shows the state", async () => {
    const h = setup();
    await ready(h);
    act(() => sockets[0].say(PLAN));
    expect(h.result.current.plan).toMatchObject({ what: "Call 14 people", people: 14, minutes: 40, cost: "₹180", channel: "call", time: "", hours: "" });
    expect(h.result.current.planStatus).toBe("proposed");
    await act(async () => h.result.current.decide("yes"));
    expect(sentJson()).toContainEqual({ type: "confirm", action_id: ACTION, decision: "yes" });
    expect(confirm).not.toHaveBeenCalled();
    expect(h.result.current.planBusy).toBe(true);
    act(() => sockets[0].say({ type: "action", action_id: ACTION, status: "confirmed" }));
    expect(h.result.current.planBusy).toBe(false);
    expect(h.result.current.planStatus).toBe("confirmed");
    expect(h.result.current.answer).toBe("yes");
  });

  it("the second confirmation of a big plan goes on the socket with the yes (and a plain yes does not carry it)", async () => {
    const h = setup();
    await ready(h);
    act(() => sockets[0].say({ ...PLAN, count: 255 }));
    await act(async () => h.result.current.decide("yes", true));
    expect(sentJson()).toContainEqual({ type: "confirm", action_id: ACTION, decision: "yes", second_confirm: true });
  });

  it("'Record their consent' on the card goes to this workspace with the plan's id, and the NEW plan card the API returns replaces the old one (the old action is dead)", async () => {
    const NEW = "66666666-6666-4666-8666-666666666666";
    askConsent.mockResolvedValue({ ok: true, result: { how: "owner_confirms", asked: 3, queued: null, blocked: null, blockedReasons: {}, templateStatus: null, newAction: { type: "confirm_action", action_id: NEW, title: "Call 17 people", summary: "S", steps: [], count: 17, channel: "call", estimate: null, status: "proposed" }, newTaskId: null } });
    const h = setup();
    await ready(h);
    act(() => sockets[0].say(PLAN));
    let out: unknown;
    await act(async () => void (out = await h.result.current.askConsent?.("owner_confirms")));
    expect(askConsent).toHaveBeenCalledWith(BASE, ACTION, "owner_confirms");
    expect(out).toMatchObject({ ok: true });
    expect(h.result.current.plan?.what).toBe("Call 17 people");
    expect(h.result.current.plan?.people).toBe(17);
  });

  it("a WhatsApp ask leaves the plan as it is; with no plan on the card there is nothing to ask for", async () => {
    askConsent.mockResolvedValue({ ok: true, result: { how: "whatsapp", asked: 3, queued: 3, blocked: 0, blockedReasons: {}, templateStatus: null, newAction: null, newTaskId: null } });
    const h = setup();
    await ready(h);
    await act(async () => expect(await h.result.current.askConsent?.("whatsapp")).toEqual({ ok: false, error: "state" }));
    act(() => sockets[0].say(PLAN));
    await act(async () => void (await h.result.current.askConsent?.("whatsapp")));
    expect(h.result.current.plan?.what).toBe("Call 14 people");
  });

  it("a yes that would pass today's call limit (the socket's `daily_cap_exceeded`) says so in our words and keeps the plan waiting", async () => {
    const h = setup();
    await ready(h);
    act(() => sockets[0].say(PLAN));
    await act(async () => h.result.current.decide("yes"));
    act(() => sockets[0].say({ type: "error", code: "daily_cap_exceeded", message: "x", fatal: false }));
    expect(h.result.current.planError).toBe("dst.err.cap");
    expect(h.result.current.planBusy).toBe(false);
    expect(h.result.current.planStatus).toBe("proposed");
  });

  it("the API's `second_yes_required` after a plain yes keeps the plan waiting and says 'ask the second question' (secondAsked), with no error sentence", async () => {
    const h = setup();
    await ready(h);
    act(() => sockets[0].say(PLAN));
    await act(async () => h.result.current.decide("yes"));
    act(() => sockets[0].say({ type: "error", code: "second_yes_required", message: "నిజంగా 255 మందికి కాల్ చెయ్యనా?", fatal: false }));
    expect(h.result.current.secondAsked).toBe(true);
    expect(h.result.current.planError).toBeNull();
    expect(h.result.current.planBusy).toBe(false);
    expect(h.result.current.planStatus).toBe("proposed");
  });

  it("the typed route's `second` refusal (fallback, line closed) also says 'ask the second question', and the second yes carries the flag", async () => {
    confirm.mockResolvedValueOnce({ ok: false, error: "second" }).mockResolvedValueOnce({ ok: true, status: "confirmed" });
    const h = setup();
    await ready(h);
    act(() => sockets[0].say(PLAN));
    sockets[0].readyState = 3;
    await act(async () => h.result.current.decide("yes"));
    expect(h.result.current.secondAsked).toBe(true);
    expect(h.result.current.planError).toBeNull();
    await act(async () => h.result.current.decide("yes", true));
    expect(confirm).toHaveBeenLastCalledWith(BASE, ACTION, "yes", true);
  });

  it("Change goes on the socket too (the assistant hears it and goes on talking); the card shows 'declined' when the API says so", async () => {
    const h = setup();
    await ready(h);
    act(() => sockets[0].say(PLAN));
    await act(async () => h.result.current.decide("change"));
    expect(sentJson()).toContainEqual({ type: "confirm", action_id: ACTION, decision: CHANGE_DECISION });
    expect(confirm).not.toHaveBeenCalled();
    act(() => sockets[0].say({ type: "action", action_id: ACTION, status: "declined" }));
    expect(h.result.current.planStatus).toBe("declined");
    expect(h.result.current.answer).toBe("change");
    expect(h.result.current.planBusy).toBe(false);
    expect(h.result.current.active).toBe(true);
  });

  it("a refusal after the tap (second step needed) ends the wait and says so in words; the plan stays open", async () => {
    const h = setup();
    await ready(h);
    act(() => sockets[0].say(PLAN));
    await act(async () => h.result.current.decide("yes"));
    expect(h.result.current.planBusy).toBe(true);
    act(() => sockets[0].say({ type: "error", code: "mfa_required", message: "Confirm with your authenticator app", fatal: false }));
    expect(h.result.current.planBusy).toBe(false);
    expect(h.result.current.planError).toBe("bv.chat.err.mfa");
    expect(h.result.current.planStatus).toBe("proposed");
  });

  it("an API that does not answer a tap within PLAN_ANSWER_MS leaves the card open with a plain-words error, not a spinner for ever", async () => {
    const h = setup();
    await ready(h);
    act(() => sockets[0].say(PLAN));
    vi.useFakeTimers();
    await act(async () => h.result.current.decide("yes"));
    expect(h.result.current.planBusy).toBe(true);
    act(() => void vi.advanceTimersByTime(PLAN_ANSWER_MS + 10));
    expect(h.result.current.planBusy).toBe(false);
    expect(h.result.current.planError).toBe("bv.chat.err.down");
    expect(h.result.current.planStatus).toBe("proposed");
  });

  it("when the line is not open the written chat's confirm route is the fallback (a refusal is a plain-words key, not silence)", async () => {
    confirm.mockResolvedValueOnce({ ok: false, error: "mfa" }).mockResolvedValueOnce({ ok: true, status: "declined" });
    const h = setup();
    await ready(h);
    act(() => sockets[0].say(PLAN));
    sockets[0].readyState = 3;
    await act(async () => h.result.current.decide("yes"));
    expect(confirm).toHaveBeenCalledWith(BASE, ACTION, "yes", false);
    expect(h.result.current.planError).toBe("bv.chat.err.mfa");
    expect(h.result.current.planStatus).toBe("proposed");
    await act(async () => h.result.current.decide("change"));
    expect(confirm).toHaveBeenLastCalledWith(BASE, ACTION, "no", false);
    expect(h.result.current.planStatus).toBe("declined");
  });

  it("a spoken 'yes' the API recognised (the `action` message) updates the card without a tap", async () => {
    const h = setup();
    await ready(h);
    act(() => sockets[0].say({ type: "confirm_action", action_id: ACTION, title: "T", summary: "S", steps: [], count: null, channel: null, estimate: null }));
    act(() => sockets[0].say({ type: "action", action_id: ACTION, status: "confirmed" }));
    expect(h.result.current.planStatus).toBe("confirmed");
    expect(h.result.current.answer).toBe("yes");
    expect(confirm).not.toHaveBeenCalled();
  });

  it("a tap while it speaks cuts it off (barge-in) and it listens", async () => {
    const h = setup();
    await ready(h);
    act(() => sockets[0].say({ type: "state", state: "speaking" }));
    act(() => h.result.current.bargeIn!());
    expect(sockets[0].types()).toContain("barge_in");
    expect(h.result.current.state).toBe("listening");
  });

  it("Mute really stops: the microphone track is turned off and no audio frame is sent; unmuting sends again", async () => {
    const h = setup();
    await ready(h);
    act(() => audio.frame());
    const before = sockets[0].types().filter((x) => x === "audio").length;
    expect(before).toBe(1);
    act(() => h.result.current.toggleMute());
    expect(h.result.current.muted).toBe(true);
    expect(audio.calls.muted).toEqual([true]);
    act(() => audio.frame());
    act(() => audio.frame());
    expect(sockets[0].types().filter((x) => x === "audio")).toHaveLength(before);
    act(() => h.result.current.toggleMute());
    act(() => audio.frame());
    expect(sockets[0].types().filter((x) => x === "audio")).toHaveLength(before + 1);
  });

  it("End turns the microphone off, tells the API and goes back to normal; the same when the page goes away", async () => {
    const h = setup();
    await ready(h);
    act(() => h.result.current.end());
    expect(sockets[0].types()).toContain("stop");
    expect(audio.calls.micStopped).toBeGreaterThan(0);
    expect(h.result.current).toMatchObject({ active: false, lines: [], plan: null, muted: false });
    const g = setup();
    await ready(g);
    g.unmount();
    expect(audio.calls.micStopped).toBeGreaterThan(0);
  });

  it("the microphone is off the moment the tab is hidden, and the conversation ends quietly", async () => {
    const h = setup();
    await ready(h);
    Object.defineProperty(document, "visibilityState", { configurable: true, get: () => "hidden" });
    act(() => void document.dispatchEvent(new Event("visibilitychange")));
    Object.defineProperty(document, "visibilityState", { configurable: true, get: () => "visible" });
    expect(sockets[0].types()).toContain("stop");
    expect(audio.calls.micStopped).toBeGreaterThan(0);
    expect(h.result.current.finished).toBe(true);
  });

  it("the API's own reasons are said in words: the time limit offers a new one, 'busy' and 'daily' use the existing sentences; a goodbye just closes", async () => {
    const h = setup();
    await ready(h);
    act(() => {
      sockets[0].say({ type: "limit", reason: "session" });
      sockets[0].drop(1000);
    });
    expect(h.result.current.problem).toEqual({ kind: "end", word: "session", retry: true });
    const g = setup();
    await ready(g);
    const s = sockets[1];
    act(() => {
      s.say({ type: "error", code: "busy", message: "open elsewhere", fatal: true });
      s.drop(4429);
    });
    expect(g.result.current.problem).toEqual({ kind: "end", word: "busy", retry: true });
    const d = setup();
    await ready(d);
    const t = sockets[2];
    act(() => {
      t.say({ type: "limit", reason: "daily_limit" });
      t.drop(1000);
    });
    expect(d.result.current.problem).toEqual({ kind: "end", word: "daily", retry: false });
    const b = setup();
    await ready(b);
    const u = sockets[3];
    act(() => {
      u.say({ type: "limit", reason: "goodbye" });
      u.drop(1000);
    });
    expect(b.result.current.problem).toBeNull();
    expect(b.result.current.finished).toBe(true);
  });

  it("a line that drops while talking is 'lost' with Try again; the session_ending notice shows the time left", async () => {
    const h = setup();
    await ready(h);
    act(() => sockets[0].say({ type: "notice", code: "session_ending", seconds_left: 45 }));
    await flush();
    expect(h.result.current.notice?.kind).toBe("ending");
    act(() => sockets[0].drop(1006));
    expect(h.result.current.problem).toEqual({ kind: "lost", word: "unavailable", retry: true });
  });

  it("a failed turn that does not end the session (ai_paused_until) is drawn in plain words and Mute, Type and End keep working", async () => {
    const h = setup();
    await ready(h);
    act(() => sockets[0].say({ type: "error", code: "ai_paused_until", message: "AI help is paused because this workspace's AI allowance for the period is used up", fatal: false }));
    expect(h.result.current.turnProblem).toBe("ai_paused_until");
    expect(h.result.current.problem).toBeNull();
    expect(h.result.current.active).toBe(true);
    const { container } = render(<TalkLiveBody variant="bar" live={h.result.current} words={WORDS} language="తెలుగు" onType={() => undefined} />);
    expect(container.querySelector('[data-part="talk-turn-problem"]')).toHaveTextContent("AI help is paused: this workspace's AI allowance is used up for now");
    act(() => h.result.current.toggleMute());
    expect(h.result.current.muted).toBe(true);
    act(() => h.result.current.end());
    expect(audio.calls.micStopped).toBeGreaterThan(0);
    // the next turn clears it
    const g = setup();
    await ready(g);
    act(() => sockets.at(-1)!.say({ type: "error", code: "x_failed", message: "m", fatal: false }));
    expect(g.result.current.turnProblem).toBe("x_failed");
    act(() => sockets.at(-1)!.say({ type: "state", state: "thinking", step: null }));
    expect(g.result.current.turnProblem).toBeNull();
  });

  it("barge-in while nothing plays is harmless (interrupted with 0 ms changes no line); while audio plays audio_stop flushes the playback queue, then interrupted marks the cut sentence", async () => {
    const h = setup();
    await ready(h);
    act(() => h.result.current.bargeIn!()); // nothing speaks: nothing to cut
    expect(sockets[0].types()).not.toContain("barge_in");
    act(() => sockets[0].say({ type: "interrupted", ms: 0, spoken: null }));
    expect(h.result.current.lines).toEqual([]);
    act(() => {
      sockets[0].say({ type: "state", state: "speaking" });
      sockets[0].say({ type: "caption", who: "assistant", text: "Yes, we have twelve silks from fourteen thousand", final: true, spoken: true });
    });
    const flushed = audio.calls.flushed;
    act(() => sockets[0].say({ type: "audio_stop" }));
    expect(audio.calls.flushed).toBe(flushed + 1);
    act(() => sockets[0].say({ type: "interrupted", ms: 520, spoken: "Yes, we have twelve silks" }));
    expect(h.result.current.lines).toEqual([{ who: "assistant", text: "Yes, we have twelve silks", cut: true }]);
  });

  it("the first message carries the composer's language and pins the recogniser to it (Telugu comes back in native script from the first word)", async () => {
    const h = setup({ language: "te", stt: "te" });
    await begin(h);
    act(() => sockets[0].open());
    const start = JSON.parse(sockets[0].sent.find((x) => typeof x === "string" && x.includes('"start"')) as string);
    expect(start).toMatchObject({ type: "start", language: "te", stt_language: "te" });
  });

  it("planOf never invents calling hours or a cost", () => {
    expect(planOf({ actionId: ACTION, title: "T", summary: "S", steps: [], count: null, channel: null, estimate: null, needsSecondFactor: false, expiresAt: "", status: "proposed" })).toMatchObject({ cost: "", time: "", hours: "", people: null, minutes: null });
  });
});

describe("the live bar hands the composer's language to the voice", () => {
  it("both the language and the pinned recogniser reach useTalkLive (not null)", async () => {
    vi.resetModules();
    const spy = vi.fn(() => ({ real: true, active: true, state: "listening", seconds: 0, lines: [], plan: null, answer: null, muted: false, start: () => undefined, end: () => undefined, toggleMute: () => undefined, decide: () => undefined }));
    vi.doMock("./use-talk-live", () => ({ useTalkLive: spy, clock: () => "0:00" }));
    const { default: LiveBar } = await import("../../today/v6/LiveBar");
    render(<LiveBar variant="bar" words={WORDS} language="తెలుగు" voiceLanguage="te" stt="te" onClose={() => undefined} />);
    expect(spy).toHaveBeenCalledWith("command", expect.objectContaining({ language: "te", stt: "te" }));
    vi.doUnmock("./use-talk-live");
  });
});

describe("which conversation the screen uses", () => {
  const wrap = (voice: BrowserVoice | null) => {
    const Wrapper = ({ children }: { children: React.ReactNode }) => <AskVoiceContext.Provider value={voice}>{children}</AskVoiceContext.Provider>;
    return Wrapper;
  };
  it("with no voice (flag off, a test) the made-up conversation stays, and it labels itself a preview", () => {
    vi.useFakeTimers();
    const h = renderHook(() => useTalkLive("command"), { wrapper: wrap(null) });
    expect(h.result.current.real).toBeUndefined();
    act(() => h.result.current.start());
    act(() => void vi.advanceTimersByTime(1300));
    expect(h.result.current.lines).toHaveLength(1);
  });
  it("with the page's voice (BROWSER_VOICE on) it is the real one: nothing is played on start", () => {
    const h = renderHook(() => useTalkLive("command"), { wrapper: wrap(VOICE) });
    expect(h.result.current.real).toBe(true);
    expect(h.result.current.lines).toEqual([]);
  });
});

describe("the bar says what the real conversation is doing", () => {
  const live = (over: Partial<TalkLive> = {}): TalkLive => ({ real: true, active: true, state: "listening", seconds: 5, lines: [], plan: null, answer: null, muted: false, start: vi.fn(), end: vi.fn(), toggleMute: vi.fn(), decide: vi.fn(), ...over });
  for (const variant of ["bar", "card"] as const) {
    it(`${variant}: 'Couldn't connect · Try again' with a working button; a blocked microphone says how to allow it; no preview label`, () => {
      const retry = vi.fn();
      render(<TalkLiveBody variant={variant} live={live({ problem: { kind: "connect", word: null, retry: true }, retry })} words={WORDS} language="తెలుగు" onType={() => undefined} />);
      expect(screen.getByRole("alert")).toHaveTextContent("Couldn't connect");
      fireEvent.click(screen.getByRole("button", { name: "Try again" }));
      expect(retry).toHaveBeenCalled();
      expect(document.body).not.toHaveTextContent("made up");
      cleanup();
      render(<TalkLiveBody variant={variant} live={live({ problem: { kind: "mic", word: null, retry: true }, retry })} words={WORDS} language="తెలుగు" onType={() => undefined} />);
      expect(screen.getByRole("alert")).toHaveTextContent("Click the lock beside the address");
    });
    it(`${variant}: connecting, muted, interrupt while it speaks, a real plan with its numbers and no calling hours, and its state after Yes`, () => {
      const bargeIn = vi.fn();
      const plan = { what: "Call 14 people", summary: "About silk", time: "", cost: "₹180", hours: "", people: 14, messages: 0, minutes: 40, channel: "call" as const };
      render(<TalkLiveBody variant={variant} live={live({ connecting: true })} words={WORDS} language="తెలుగు" onType={() => undefined} />);
      expect(document.querySelector('[data-part="talk-label"]')).toHaveTextContent("CONNECTING");
      cleanup();
      render(<TalkLiveBody variant={variant} live={live({ muted: true })} words={WORDS} language="తెలుగు" onType={() => undefined} />);
      expect(screen.getByText("Muted. Nothing you say is heard.")).toBeInTheDocument();
      cleanup();
      render(<TalkLiveBody variant={variant} live={live({ state: "speaking", bargeIn, plan, planStatus: "proposed" })} words={WORDS} language="తెలుగు" onType={() => undefined} />);
      fireEvent.click(screen.getByRole("button", { name: "Interrupt" }));
      expect(bargeIn).toHaveBeenCalled();
      const card = document.querySelector('[data-part="talk-plan"]') as HTMLElement;
      expect(card).toHaveTextContent("14 people · about 40 call minutes · by phone call · ₹180");
      expect(card.textContent).not.toMatch(/hours/i);
      expect(screen.getByRole("button", { name: "Yes, call them" })).toBeInTheDocument(); // a calling plan says what it will do
      cleanup();
      render(<TalkLiveBody variant={variant} live={live({ plan, planStatus: "confirmed", answer: "yes" })} words={WORDS} language="తెలుగు" onType={() => undefined} />);
      expect(screen.queryByRole("button", { name: "Yes, call them" })).toBeNull();
      expect(document.querySelector('[data-part="talk-answer"]')).toHaveTextContent("Approved. It is being done.");
    });
  }
  it("the sound bars follow the analyser's loudness (and stand by themselves without one)", async () => {
    vi.stubGlobal("matchMedia", () => ({ matches: false, addEventListener: () => undefined, removeEventListener: () => undefined }));
    const analyser = { fftSize: 16, getByteTimeDomainData: (a: Uint8Array) => a.fill(250) } as unknown as AnalyserNode;
    const { container, rerender } = render(<LevelBars analyser={analyser} />);
    await act(async () => void (await new Promise((r) => setTimeout(r, 60))));
    const bars = Array.from(container.querySelectorAll<HTMLElement>(".ds-bars > span"));
    expect(bars.every((b) => b.style.height !== "")).toBe(true);
    expect(container.firstElementChild).toHaveAttribute("data-follows", "sound");
    rerender(<LevelBars analyser={null} />);
    expect(container.firstElementChild).toHaveAttribute("data-follows", "style");
    expect(bars.every((b) => b.style.height === "")).toBe(true);
  });
});

describe("the language of the live conversation can be changed on the bar (owner, 15 Nov)", () => {
  it("the hook says the session's language and sends set_language: a language pins it, Auto lets it follow the caller", async () => {
    const h = setup();
    await ready(h);
    expect(h.result.current.language).toBe("te");
    act(() => h.result.current.setLanguage!("en"));
    const sent = sockets[0].sent.filter((x): x is string => typeof x === "string").map((x) => JSON.parse(x) as { type: string; language?: string });
    expect(sent.at(-1)).toEqual({ type: "set_language", language: "en" });
    expect(h.result.current.language).toBe("en");
    act(() => h.result.current.setLanguage!("auto"));
    expect((JSON.parse(sockets[0].sent.at(-1) as string) as { language: string }).language).toBe("auto");
  });
  it("a start with the business language carries it, and pins the recogniser to it", async () => {
    const h = setup({ language: "te", stt: "te" });
    await begin(h);
    act(() => sockets[0].open());
    const start = JSON.parse(sockets[0].sent[0] as string) as { type: string; language: string; stt_language?: string };
    expect([start.type, start.language, start.stt_language]).toEqual(["start", "te", "te"]);
  });
  it("the bar shows a REAL choice (a select with each language in its own script and Auto) that changes the call; a made-up conversation keeps its plain label", () => {
    const setLanguage = vi.fn();
    const live = { real: true, active: true, state: "listening", seconds: 5, lines: [], plan: null, answer: null, muted: false, start: vi.fn(), end: vi.fn(), toggleMute: vi.fn(), decide: vi.fn(), language: "en", setLanguage } as unknown as TalkLive;
    const { unmount } = render(<TalkLiveBody live={live} words={WORDS} language="English" onType={vi.fn()} />);
    const pick = screen.getByRole("combobox", { name: "Language of this conversation" });
    expect(pick).toHaveValue("en");
    expect(Array.from((pick as HTMLSelectElement).options).map((o) => o.textContent)).toEqual(expect.arrayContaining(["Auto", "తెలుగు", "English", "हिंदी", "ಕನ್ನಡ"]));
    fireEvent.change(pick, { target: { value: "te" } });
    expect(setLanguage).toHaveBeenCalledWith("te");
    fireEvent.change(pick, { target: { value: "auto" } });
    expect(setLanguage).toHaveBeenLastCalledWith("auto");
    expect((pick as HTMLSelectElement).value).toBe("auto");
    unmount();
    render(<TalkLiveBody live={{ ...live, real: false, setLanguage: undefined } as TalkLive} words={WORDS} language="English" onType={vi.fn()} />);
    expect(screen.queryByRole("combobox")).toBeNull();
    expect(document.querySelector('[data-part="talk-language"]')).toHaveTextContent("English");
  });
  it("the bar variant has the same choice", () => {
    const live = { real: true, active: true, state: "listening", seconds: 5, lines: [], plan: null, answer: null, muted: false, start: vi.fn(), end: vi.fn(), toggleMute: vi.fn(), decide: vi.fn(), language: "te", setLanguage: vi.fn() } as unknown as TalkLive;
    render(<TalkLiveBody live={live} words={WORDS} language="తెలుగు" variant="bar" onType={vi.fn()} />);
    expect(screen.getByRole("combobox", { name: "Language of this conversation" })).toHaveValue("te");
  });
});
