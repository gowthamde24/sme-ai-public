import { describe, expect, it } from "vitest";

import { answerWord } from "./answer-word";
import type { AssistantStatus } from "./types";

const status = (over: Partial<AssistantStatus>): AssistantStatus => ({ state: "not_live", canGoLive: false, missing: [], usingDefaults: [], ...over });

describe("what Today's header says about answering", () => {
  it("live, or a status that cannot be read: Ready to answer", () => {
    expect(answerWord(null)).toBe("ready");
    expect(answerWord(status({ state: "live", canGoLive: true, phoneNumberState: "ready" }))).toBe("ready");
  });

  it("paused (by the Owner or by support): Paused", () => {
    expect(answerWord(status({ state: "paused", phoneNumberState: "ready" }))).toBe("paused");
    expect(answerWord(status({ state: "paused", heldBySupport: true }))).toBe("paused");
  });

  it("not live with a working number: Phone line on · Not live yet (also while in training)", () => {
    expect(answerWord(status({ state: "not_live", phoneNumberState: "ready" }))).toBe("line_on");
    expect(answerWord(status({ state: "in_training", phoneNumberState: "ready" }))).toBe("line_on");
  });

  it("not live and the number is not working yet, or there is none: Not live yet", () => {
    expect(answerWord(status({ phoneNumberState: "getting_ready" }))).toBe("not_live");
    expect(answerWord(status({ phoneNumberState: "none", missing: ["phone_number"] }))).toBe("not_live");
    expect(answerWord(status({ state: "in_training", phoneNumberState: "getting_ready" }))).toBe("not_live");
  });

  it("an older API without phone_number_state: the number is on when missing no longer holds phone_number", () => {
    expect(answerWord(status({ missing: [] }))).toBe("line_on");
    expect(answerWord(status({ missing: ["business_name"] }))).toBe("line_on");
    expect(answerWord(status({ missing: ["phone_number"] }))).toBe("not_live");
  });
});
