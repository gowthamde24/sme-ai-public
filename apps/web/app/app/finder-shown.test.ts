import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const access = vi.fn();
const jobs = vi.fn();
vi.mock("./frame-data", () => ({ readFinderAccessCached: (...a: unknown[]) => access(...a) }));
vi.mock("@/lib/api/jobs", () => ({ readJobs: (...a: unknown[]) => jobs(...a) }));

import { MOCK_PAGE_JOBS } from "@/lib/jobs/mock";

import { readFinderShown } from "./finder-shown";

const used = { ...MOCK_PAGE_JOBS.find((j) => j.kind === "researcher")!, enabled: true, assignId: "66666666-6666-4666-8666-666666666606" };
beforeEach(() => {
  vi.stubEnv("JOBS", "1");
  jobs.mockReset();
  jobs.mockResolvedValue([used]);
});
afterEach(() => vi.unstubAllEnvs());

describe("may a page speak of the Lead finder?", () => {
  it("only where the API says it is on and the shop uses it", async () => {
    access.mockResolvedValue({ access: "on" });
    expect(await readFinderShown("t", "a")).toBe(true);
    jobs.mockResolvedValue([{ ...used, customName: null, needsYou: 0, assignId: null }]);
    expect(await readFinderShown("t", "b")).toBe(false);
  });
  it("switched off (LEAD_FINDER off) or not readable is no, and the jobs are not asked", async () => {
    access.mockResolvedValue({ access: "hidden" });
    expect(await readFinderShown("t", "c")).toBe(false);
    access.mockRejectedValue(new Error("no answer"));
    expect(await readFinderShown("t", "d")).toBe(false);
    expect(jobs).not.toHaveBeenCalled();
  });
});
