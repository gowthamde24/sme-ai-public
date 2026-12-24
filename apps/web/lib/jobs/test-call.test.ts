import { afterEach, describe, expect, it, vi } from "vitest";

import type { JobDetail } from "./detail";
import type { JobPlan } from "./plan";
import { detailForScreen, planForScreen } from "./test-call";

afterEach(() => vi.unstubAllEnvs());
const plan = (channel: string) => ({ testAvailable: true, says: [{ channel }] }) as unknown as JobPlan;
const detail = (test: string) => ({ test }) as unknown as JobDetail;

describe("the test-call buttons of a plan and of a job's page follow TEST_CALL_BUTTONS", () => {
  it("hidden without it; a test message is no call and stays", () => {
    vi.stubEnv("TEST_CALL_SCREENS", "1");
    vi.stubEnv("TEST_CALL_BUTTONS", "");
    expect(planForScreen(plan("call")).testAvailable).toBe(false);
    expect(planForScreen(plan("whatsapp")).testAvailable).toBe(true);
    expect(detailForScreen(detail("call")).test).toBeNull();
    expect(detailForScreen(detail("whatsapp")).test).toBe("whatsapp");
  });
  it("there with it", () => {
    vi.stubEnv("TEST_CALL_SCREENS", "1");
    vi.stubEnv("TEST_CALL_BUTTONS", "1");
    expect(planForScreen(plan("call")).testAvailable).toBe(true);
    expect(detailForScreen(detail("call")).test).toBe("call");
  });
});
