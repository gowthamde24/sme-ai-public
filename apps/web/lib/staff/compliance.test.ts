import { describe, expect, it } from "vitest";

import { parseAbandoned, readAbandoned, sampleAbandonedJson } from "./compliance";

describe("Compliance (the calling rules in numbers; supabase 992610)", () => {
  it("reads the abandoned-calls answer, and refuses a broken one by name", () => {
    const a = parseAbandoned({ hours: 24, answered: 0, abandoned: 0, rate_percent: null, alarm: false, by_business: [], complaints: [] });
    expect(a).toMatchObject({ ratePercent: null, alarm: false });
    expect(parseAbandoned(sampleAbandonedJson(168)).complaints[0]).toMatchObject({ complaints10d: 2, paused: false });
    expect(() => parseAbandoned({ ...sampleAbandonedJson(24), alarm: "yes" })).toThrow(/alarm/);
  });
  it("the sample refuses a viewer, as the API does", async () => {
    expect((await readAbandoned("viewer", 24)).ok).toBe(false);
    expect((await readAbandoned("finance", 24)).ok).toBe(true);
  });
});
