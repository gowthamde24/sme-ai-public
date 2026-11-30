import { describe, expect, it } from "vitest";

import { parseAiUndertaking } from "./ai-undertaking";

const BODY = { version: "ai-mention-off-2026-11-30", title: "Turn off the AI mention in the opening line?", lead: "I understand and agree:", points: ["a", "b", "c", "d"], accepted: false, accepted_at: null };

describe("the written promise (C1's greeting-disclosure contract)", () => {
  it("is read as the API words it", () => {
    expect(parseAiUndertaking(BODY)).toEqual({ version: BODY.version, title: BODY.title, lead: BODY.lead, points: ["a", "b", "c", "d"], accepted: false, acceptedAt: null });
    expect(parseAiUndertaking({ ...BODY, accepted: true, accepted_at: "2026-11-30T10:00:00Z" })?.acceptedAt).toBe("2026-11-30T10:00:00Z");
  });
  it("is never shown in part: a missing or broken piece means no promise", () => {
    for (const bad of [null, {}, { ...BODY, version: "" }, { ...BODY, title: " " }, { ...BODY, points: [] }, { ...BODY, points: ["a", ""] }, { ...BODY, points: "a" }]) expect(parseAiUndertaking(bad)).toBeNull();
  });
});
