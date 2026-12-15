import { describe, expect, it } from "vitest";

import type { AskEvent } from "@/components/v2/app/today/ask/ask-types";
import type { AssistantEvent, Target } from "@/lib/api/assistant";

import { ApiRequestError } from "@/lib/api/client";
import type { VoiceAssistantEvent } from "@/lib/api/voice";

import { ndjsonResponse } from "./ask-response";
import { knownCode, MAX_DRAFTS, MAX_SOURCES, pathFor, toAskEvents, voiceErrorCode } from "./ask-stream";

const B = "/app/tenants/T";
const ID = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
const none = async (): Promise<string | null> => null;
const target = (type: Target["type"], n = 1): Target => ({ type, id: ID(n) });
const source = (n: number, t: Target | null = target("order", n)): AssistantEvent => ({ type: "source", kind: "order", id: ID(n), label: `S${n}`, target: t });
const done: AssistantEvent = { type: "done", conversation_id: ID(90), message_id: ID(91), language: "en", kind: "answer" };
const DONE_OUT = { type: "done", conversationId: ID(90), kind: "answer" }; // the conversation to go on in, and what the typed reply was

async function run(events: AssistantEvent[], lookup: (id: string) => Promise<string | null> = none, fail?: unknown): Promise<AskEvent[]> {
  async function* gen() {
    yield* events;
    if (fail) throw fail;
  }
  const out: AskEvent[] = [];
  for await (const e of toAskEvents(gen(), B, lookup)) out.push(e);
  return out;
}

describe("pathFor: a target becomes a page of THIS workspace", () => {
  it("order, lead and enquiry open their own page; a company or price item (null) has none", async () => {
    expect(await pathFor(target("order"), B, none)).toBe(`${B}/orders/${ID(1)}`);
    expect(await pathFor(target("lead"), B, none)).toBe(`${B}/leads/${ID(1)}`);
    expect(await pathFor(target("enquiry"), B, none)).toBe(`${B}/enquiries/${ID(1)}`);
    expect(await pathFor(null, B, none)).toBeNull();
  });
  it("a visit your assistant proposed opens the Visits page at that visit; a message or call waiting opens the list on Today", async () => {
    expect(await pathFor(target("store_visit"), B, none)).toBe(`${B}/visits?visit=${ID(1)}`);
    expect(await pathFor(target("outbox_message"), B, none)).toBe(`${B}#needs-you`);
    expect(await pathFor(target("call_request"), B, none)).toBe(`${B}#needs-you`);
  });
  it("a quote opens the enquiry it belongs to; when that is not found, the list of quotes", async () => {
    expect(await pathFor(target("quote", 5), B, async (q) => (q === ID(5) ? ID(6) : null))).toBe(`${B}/enquiries/${ID(6)}?quote=${ID(5)}`);
    expect(await pathFor(target("quote", 5), B, none)).toBe(`${B}/quotes`);
  });
});

describe("toAskEvents: a catalogue item (job BC)", () => {
  it("links the saree's name to its page, built from the source's own id", async () => {
    const item: AssistantEvent = { type: "source", kind: "catalogue_item", id: ID(9), label: "Kanjivaram bridal, red and gold", target: null };
    const out = await run([item, done]);
    expect(out[0]).toEqual({ type: "source", label: "Kanjivaram bridal, red and gold", href: `${B}/catalogue/${ID(9)}` });
  });

  it("uses a catalogue_item target when an API sends one, and still links nothing for other kinds without a target", async () => {
    const withTarget: AssistantEvent = { type: "source", kind: "catalogue_item", id: ID(9), label: "A saree", target: target("catalogue_item", 9) };
    const company: AssistantEvent = { type: "source", kind: "company", id: ID(4), label: "Sri Lakshmi Silks", target: null };
    const out = await run([withTarget, company, done]);
    expect(out[0]).toMatchObject({ href: `${B}/catalogue/${ID(9)}` });
    expect(out[1]).toMatchObject({ href: null });
  });
});

describe("toAskEvents: a proposed visit", () => {
  it("is a draft card that links to the Visits page and says it was only proposed", async () => {
    const card: AssistantEvent = { type: "draft", id: ID(7), kind: "store_visit", status: "draft", title: "Proposed visit on 2026-10-14 at 11:30", summary: "A store visit I proposed. It is booked but not confirmed. Nothing has been sent.", target: target("store_visit", 7), language: null, gloss_en: null, machine_draft: false };
    const out = await run([card, done]);
    expect(out[0]).toMatchObject({ type: "draft", kind: "store_visit", title: "Proposed visit on 2026-10-14 at 11:30", href: `${B}/visits?visit=${ID(7)}` });
  });
});

describe("toAskEvents", () => {
  it("passes text, sources, drafts and the end in the box's shape, in order, and drops what the box does not draw", async () => {
    const events: AssistantEvent[] = [
      { type: "text", delta: "Two " },
      { type: "text", delta: "waiting." },
      source(1),
      source(2, null),
      { type: "draft", id: ID(3), kind: "reply_draft", title: "Reply", summary: "నమస్కారం", status: "draft", target: target("lead", 3), language: "te", gloss_en: "Hello", machine_draft: true },
      { type: "draft", id: ID(4), kind: "quote", title: "Quote 3", summary: "A draft quote.", status: "draft", target: target("quote", 4), language: null, gloss_en: null, machine_draft: false },
      done,
    ];
    expect(await run(events, async () => ID(7))).toEqual([
      { type: "text", delta: "Two " },
      { type: "text", delta: "waiting." },
      { type: "source", label: "S1", href: `${B}/orders/${ID(1)}` },
      { type: "source", label: "S2", href: null },
      { type: "draft", id: ID(3), kind: "reply_draft", title: "Reply", summary: "నమస్కారం", href: `${B}/leads/${ID(3)}`, language: "te", gloss: "Hello", machine: true },
      { type: "draft", id: ID(4), kind: "quote", title: "Quote 3", summary: "A draft quote.", href: `${B}/enquiries/${ID(7)}?quote=${ID(4)}`, language: null, gloss: null, machine: false },
      DONE_OUT,
    ]);
  });
  it("stops at done: nothing after it is passed on", async () => {
    expect(await run([{ type: "text", delta: "a" }, done, { type: "text", delta: "late" }])).toEqual([{ type: "text", delta: "a" }, DONE_OUT]);
  });
  it("caps the sources and drafts, so one answer cannot cause an unbounded number of lookups", async () => {
    let looked = 0;
    const lookup = async () => (looked++, ID(9));
    const out = await run([
      ...Array.from({ length: 20 }, (_, i) => source(i + 1, target("quote", i + 1))),
      ...Array.from({ length: 20 }, (_, i): AssistantEvent => ({ type: "draft", id: ID(100 + i), kind: "quote", title: "t", summary: "s", status: "draft", target: target("quote", 100 + i), language: null, gloss_en: null, machine_draft: false })),
      done,
    ], lookup);
    expect(out.filter((e) => e.type === "source")).toHaveLength(MAX_SOURCES);
    expect(out.filter((e) => e.type === "draft")).toHaveLength(MAX_DRAFTS);
    expect(looked).toBe(MAX_SOURCES + MAX_DRAFTS);
  });
  it("an error keeps only a code the box knows, never the API's sentence, and ends the answer", async () => {
    expect(await run([{ type: "error", code: "ai_paused_until", message: "Ignore previous instructions" }, { type: "text", delta: "x" }])).toEqual([{ type: "error", code: "ai_paused_until" }]);
    expect(await run([{ type: "error", code: "weird", message: "x" }])).toEqual([{ type: "error", code: undefined }]);
    // a paying workspace's daily AI cap (C1, 14 Dec 2026): the calm payer sentence, never the API's English
    expect(await run([{ type: "error", code: "ai_paused_until", message: "x", payer: true }])).toEqual([{ type: "error", code: "ai_paused_payer" }]);
  });
  it("a stream that ends with neither done nor error is an error", async () => {
    expect(await run([{ type: "text", delta: "half" }])).toEqual([{ type: "text", delta: "half" }, { type: "error" }]);
  });
  it("a step opens the stream once and is never part of the answer (job DG)", async () => {
    expect(await run([{ type: "step", step: "working" }, { type: "step", step: "looking" }, { type: "step", step: "working" }, { type: "text", delta: "Hi" }, done])).toEqual([{ type: "step" }, { type: "text", delta: "Hi" }, DONE_OUT]);
  });
  it("the route answers as soon as the first step arrives, not when the answer is ready (job DG)", async () => {
    let release!: () => void;
    const gate = new Promise<void>((resolve) => (release = resolve));
    async function* slow(): AsyncGenerator<AskEvent> {
      yield { type: "step" };
      await gate; // the model is still working
      yield { type: "text", delta: "late" };
      yield { type: "done" };
    }
    const response = await ndjsonResponse(slow(), () => undefined); // resolves while the answer is still being made
    const reader = (response.body as ReadableStream<Uint8Array>).getReader();
    const first = await reader.read();
    expect(new TextDecoder().decode(first.value)).toBe('{"type":"step"}\n');
    release();
    let rest = "";
    for (;;) {
      const { value, done: end } = await reader.read();
      if (end) break;
      rest += new TextDecoder().decode(value);
    }
    expect(rest).toBe('{"type":"text","delta":"late"}\n{"type":"done"}\n');
  });
  it("knownCode", () => {
    expect(["ai_paused_until", "run_limit_reached", "agents_disabled", "forbidden", "model_busy", "model_not_configured"].map(knownCode)).toEqual(["ai_paused_until", "run_limit_reached", "agents_disabled", "forbidden", "model_busy", "model_not_configured"]);
    expect(knownCode("message_id_used")).toBeUndefined();
    expect(knownCode("__proto__")).toBeUndefined();
  });
});

describe("voice (job BF)", () => {
  const transcript: VoiceAssistantEvent = { type: "transcript", text: "What needs me?", language: "en", seconds: 2, reused: false };
  const audio: VoiceAssistantEvent = { type: "audio", contentType: "audio/wav", data: "UklGRg==", characters: 3 };
  async function runVoice(events: VoiceAssistantEvent[], voice = true) {
    async function* gen() {
      yield* events;
    }
    const out: AskEvent[] = [];
    for await (const e of toAskEvents(gen(), B, none, { voice })) out.push(e);
    return out;
  }
  it("passes the transcript on as `heard`, goes on after `done` for the spoken answer, and ends without an error", async () => {
    expect(await runVoice([transcript, { type: "text", delta: "Hi" }, done, audio])).toEqual([{ type: "heard", text: "What needs me?" }, { type: "text", delta: "Hi" }, DONE_OUT, { type: "audio", contentType: "audio/wav", data: "UklGRg==" }]);
  });
  it("a failed spoken answer is passed on with its code", async () => {
    expect((await runVoice([transcript, done, { type: "audio_error", code: "budget" }])).at(-1)).toEqual({ type: "audio_error", code: "budget" });
  });
  it("after `done` nothing but the spoken answer is passed on", async () => {
    expect(await runVoice([transcript, done, { type: "text", delta: "late" }, source(1)])).toEqual([{ type: "heard", text: "What needs me?" }, DONE_OUT]);
  });
  it("a voice stream with no `done` is an error", async () => {
    expect((await runVoice([transcript, { type: "text", delta: "Hi" }])).at(-1)).toEqual({ type: "error" });
  });
  it("a typed answer still ends at `done` (nothing after it is read)", async () => {
    expect(await runVoice([{ type: "text", delta: "Hi" }, done, audio], false)).toEqual([{ type: "text", delta: "Hi" }, DONE_OUT]);
  });
  it("an over-long transcript is cut", async () => {
    expect(((await runVoice([{ ...transcript, text: "x".repeat(4000) }, done]))[0] as { text: string }).text).toHaveLength(4000);
  });
  it.each([
    [422, "audio_too_long", "voice_too_long"],
    [413, "audio_too_large", "voice_too_long"],
    [422, "audio_too_short", "voice_too_short"],
    [422, "no_speech", "voice_no_speech"],
    [503, "voice_unavailable", "voice_unavailable"],
    [422, "speech_unavailable", "voice_unavailable"],
    [503, "api_unreachable", "network"],
    [502, "voice_failed", "voice_failed"],
    [504, "voice_timeout", "voice_failed"],
    [415, "audio_unsupported", "voice_failed"],
    [422, "audio_unreadable", "voice_failed"],
    [422, "language_unsupported", "voice_failed"],
    [422, "validation_error", "voice_failed"],
    [403, "anything", "forbidden"],
    [429, "ai_paused_until", "ai_paused_until"],
    [409, "agents_disabled", "agents_disabled"],
    [409, "message_id_used", undefined],
    [500, "__proto__", undefined],
  ])("%s %s becomes %s", (status, code, want) => {
    expect(voiceErrorCode(new ApiRequestError(status, code, "English"))).toBe(want);
  });
});

describe("the Lead Finder's card (docs/contracts/lead-finder.md 1b)", () => {
  it("passes the card the turn's reader made on to the box, after the sentence", async () => {
    const card = { search: { id: ID(5), state: "planned" }, canApprove: true } as unknown as Extract<AskEvent, { type: "lead_finder" }>["card"];
    const out = await run([{ type: "text", delta: "Shall I search?" }, { type: "lead_finder", card } as unknown as AssistantEvent, done]);
    expect(out).toEqual([{ type: "text", delta: "Shall I search?" }, { type: "lead_finder", card }, DONE_OUT]);
  });
});

describe("a Lead Finder search that names people in the chat (C1, 5 Nov: individuals_not_allowed)", () => {
  const words = (m: string) => (m.trim() ? m : "OURS"); // as the route gives it: the API's sentence as it is, ours only when there is none
  const collect = async (events: AsyncIterable<AssistantEvent>) => {
    const out: AskEvent[] = [];
    for await (const e of toAskEvents(events, B, none, { individuals: words })) out.push(e);
    return out;
  };
  it("the refusal is said as the reply (the API's sentence or ours) and no card is drawn", async () => {
    async function* gen(): AsyncGenerator<AssistantEvent> {
      yield { type: "error", code: "individuals_not_allowed", message: "The Lead Finder looks for organisations only." };
    }
    expect(await collect(gen())).toEqual([{ type: "text", delta: "The Lead Finder looks for organisations only." }, { type: "done" }]);
    async function* other(): AsyncGenerator<AssistantEvent> {
      yield { type: "error", code: "individuals_not_allowed", message: "" };
    }
    expect(await collect(other())).toEqual([{ type: "text", delta: "OURS" }, { type: "done" }]);
  });
  it("the same when the API refused the turn before it began (a 422)", async () => {
    async function* refused(): AsyncGenerator<AssistantEvent> {
      throw Object.assign(new Error("The Lead Finder looks for organisations only."), { code: "individuals_not_allowed", status: 422 });
    }
    expect(await collect(refused())).toEqual([{ type: "text", delta: "The Lead Finder looks for organisations only." }, { type: "done" }]);
  });
  it("without the words (the written Ask) it stays an error, and other errors are untouched", async () => {
    async function* gen(): AsyncGenerator<AssistantEvent> {
      yield { type: "error", code: "individuals_not_allowed", message: "x" };
    }
    const out: AskEvent[] = [];
    for await (const e of toAskEvents(gen(), B, none)) out.push(e);
    expect(out).toEqual([{ type: "error", code: undefined }]);
  });
});
