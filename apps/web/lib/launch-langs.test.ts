import { describe, expect, it } from "vitest";

import { LAUNCH_LANGS, shownWithSaved } from "./launch-langs";

describe("the four launch languages in every menu (#1717 follow-up)", () => {
  const ALL = ["en", "te", "hi", "kn", "ta", "ml", "mr"] as const;
  it("offers only the four when nothing else is saved", () => {
    expect(shownWithSaved(ALL, [])).toEqual([...LAUNCH_LANGS]);
  });
  it("keeps a paused language a person already saved, so the next Save never drops it", () => {
    expect(shownWithSaved(ALL, ["ta"])).toEqual(["en", "te", "hi", "kn", "ta"]);
    expect(shownWithSaved(ALL, [null, undefined, "mr"])).toEqual(["en", "te", "hi", "kn", "mr"]);
  });
});
