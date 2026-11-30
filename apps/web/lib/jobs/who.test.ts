import { describe, expect, it } from "vitest";

import { isSpeaksKey, readSpeaksPatch, speaksPatch } from "./who";

describe("how a job speaks: only the closed choices", () => {
  it("a name every object inherits is not a choice: it is refused, not an error", () => {
    for (const name of ["constructor", "toString", "__proto__", "hasOwnProperty", "valueOf"]) {
      expect(isSpeaksKey(name)).toBe(false);
      expect(speaksPatch(name as never, "te")).toBeNull();
      expect(readSpeaksPatch(JSON.parse(`{"${name}": "te"}`))).toBeNull();
    }
    expect(isSpeaksKey("language")).toBe(true);
  });
});
