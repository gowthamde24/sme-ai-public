// @vitest-environment node
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const listLeadTemplates = vi.fn();
vi.mock("@/lib/api/lead-templates", () => ({ listLeadTemplates: () => listLeadTemplates() }));
vi.mock("@/lib/screens/flag", () => ({ leadsScreens: () => "on" }));

import { forgetTemplates, readTemplates } from "./source";

const T = (id: string) => ({ packId: id }) as never;

describe("readTemplates keeps the list for ten minutes (the same for everybody; job fast-taps)", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.clearAllMocks();
    forgetTemplates();
  });
  afterEach(() => vi.useRealTimers());

  it("asks the API once for any number of calls inside ten minutes, and again after", async () => {
    listLeadTemplates.mockResolvedValue([T("a")]);
    await readTemplates();
    await readTemplates();
    expect(listLeadTemplates).toHaveBeenCalledTimes(1);
    vi.advanceTimersByTime(10 * 60_000 + 1);
    await readTemplates();
    expect(listLeadTemplates).toHaveBeenCalledTimes(2);
  });

  it("calls that arrive while it is being asked share the one answer", async () => {
    let done!: (v: unknown[]) => void;
    listLeadTemplates.mockReturnValue(new Promise((r) => (done = r)));
    const all = [readTemplates(), readTemplates(), readTemplates()];
    done([T("a")]);
    expect((await Promise.all(all)).map((l) => l.length)).toEqual([1, 1, 1]);
    expect(listLeadTemplates).toHaveBeenCalledTimes(1);
  });

  it("a copy that cannot be renewed is kept (never 'no templates' because of one bad answer)", async () => {
    listLeadTemplates.mockResolvedValueOnce([T("a")]);
    await readTemplates();
    vi.advanceTimersByTime(11 * 60_000);
    listLeadTemplates.mockRejectedValueOnce(new Error("down"));
    expect(await readTemplates()).toHaveLength(1);
  });

  it("with no copy yet, a failure is an empty list (as before) and is not remembered", async () => {
    listLeadTemplates.mockRejectedValueOnce(new Error("down"));
    expect(await readTemplates()).toEqual([]);
    listLeadTemplates.mockResolvedValueOnce([T("a")]);
    expect(await readTemplates()).toHaveLength(1);
    expect(listLeadTemplates).toHaveBeenCalledTimes(2);
  });

  it("every caller gets its own list: one that changes its copy changes nobody else's", async () => {
    listLeadTemplates.mockResolvedValue([T("a")]);
    const one = await readTemplates();
    one.push(T("b"));
    expect(await readTemplates()).toHaveLength(1);
  });
});
