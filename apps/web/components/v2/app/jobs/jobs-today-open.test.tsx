import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import { MOCK_JOBS } from "@/lib/jobs/mock";
import { jobState } from "@/lib/jobs/types";

import { JobsToday } from "./JobsToday";

vi.mock("./LazyJobRow", async () => ({ JobRow: (await import("./JobRow")).JobRow }));
vi.mock("./LazyJobLine", async () => ({ JobLine: (await import("./JobLine")).JobLine }));
vi.mock("./sheet/LazyFestival", () => ({ FestivalSuggestion: () => null }));
vi.mock("./sheet/NewJobButton", () => ({ NewJobButton: () => null }));

afterEach(cleanup);
const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("jobs.")));

describe("Today's 'Running now' in the open look (TODAY_OPEN)", () => {
  it("draws hairline rows with a bare category-coloured icon and no card, no icon tile", () => {
    const { container } = render(<JobsToday jobs={MOCK_JOBS} words={words} base="/app/tenants/t" actions={null} open />);
    const rows = container.querySelectorAll('[data-part="jobs-open"] [data-job]');
    expect(rows.length).toBe(MOCK_JOBS.length);
    for (const r of rows) expect(r.querySelector("svg[data-k]")).not.toBeNull();
    expect(container.querySelector('[data-part="jobs-open"]')?.className ?? "").not.toMatch(/rounded|border/);
    expect(container.innerHTML).not.toMatch(/bg-brand-bg/);
  });
  it("answer-calls is a call (blue), follow-ups a chat (green), visits violet, offers gold", () => {
    const { container } = render(<JobsToday jobs={MOCK_JOBS} words={words} base="/app/tenants/t" actions={null} open />);
    const k = (kind: string) => container.querySelector(`[data-job-kind="${kind}"] svg[data-k]`)?.getAttribute("data-k");
    expect(k("answer_calls")).toBe("call");
    expect(k("followups")).toBe("chat");
    expect(k("store_visits")).toBe("visit");
    expect(k("offers")).toBe("offer");
  });
  it("without the flag it is the old card of rows", () => {
    const { container } = render(<JobsToday jobs={MOCK_JOBS} words={words} base="/app/tenants/t" actions={null} />);
    expect(container.querySelector('[data-part="jobs-open"]')).toBeNull();
  });
  it("a switched-off job is folded under \"Off\"; a job that needs the owner stays in view (owner's audit, 9 Dec)", () => {
    const off = { ...MOCK_JOBS.find((j) => jobState(j) === "running")!, id: "77777777-7777-4777-8777-777777777777", enabled: false, status: "paused" as const };
    for (const open of [true, false]) {
      cleanup();
      const { container } = render(<JobsToday jobs={[...MOCK_JOBS, off]} words={words} base="/app/tenants/t" actions={null} open={open} />);
      const folded = container.querySelector('[data-part="jobs-ready"]') as HTMLElement;
      expect(folded.tagName).toBe("DETAILS");
      expect(folded.querySelector("summary")?.textContent).toBe("Off (1)");
      expect(folded.querySelectorAll("[data-job]")).toHaveLength(1);
      const needing = MOCK_JOBS.filter((j) => jobState(j) === "needs");
      expect(needing.length).toBeGreaterThan(0);
      for (const j of needing) expect(folded.querySelector(`[data-job="${j.id}"]`)).toBeNull();
    }
  });
  it("Review opens the list of what waits on Today, not the settings page (owner, 27 Dec 2026)", () => {
    const of = (kind: string, over = {}) => ({ ...MOCK_JOBS.find((j) => j.kind === kind)!, enabled: true, gate: null, gates: [], status: "waiting" as const, needsYou: 3, ...over });
    const { container } = render(<JobsToday jobs={[of("store_visits"), of("answer_calls")] as never} words={words} base="/app/tenants/t" actions={null} open />);
    const href = (kind: string) => container.querySelector(`[data-job-kind="${kind}"] [data-part="job-review"]`)?.getAttribute("href");
    expect(href("store_visits")).toBe("/app/tenants/t#visits-waiting");
    expect(href("answer_calls")).toBe("/app/tenants/t#needs-you");
    cleanup();
    const none = render(<JobsToday jobs={[of("store_visits", { needsYou: 0, status: "running" })] as never} words={words} base="/app/tenants/t" actions={null} open />);
    expect(none.container.querySelector('[data-part="job-review"]')).toBeNull();
  });
});
