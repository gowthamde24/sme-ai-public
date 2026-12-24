import { afterEach, describe, expect, it, vi } from "vitest";

const redirect = vi.fn((to: string) => {
  throw new Error(`redirect ${to}`);
});
vi.mock("next/navigation", () => ({ redirect: (to: string) => redirect(to), notFound: () => { throw new Error("404"); } }));

import { testCallButtons } from "@/lib/screens/flag";

import EmployeesRoute from "./page";

afterEach(() => vi.unstubAllEnvs());
const T = "11111111-1111-4111-8111-111111111111";
const open = (tenantId: string) => EmployeesRoute({ params: Promise.resolve({ tenantId }), searchParams: Promise.resolve({}) } as never);

describe("the old AI employees address (owner, 23 Dec 2026: one AI Team page)", () => {
  it("opens the AI Team page of the same workspace", async () => {
    await expect(open(T)).rejects.toThrow(`redirect /app/tenants/${T}/jobs`);
    await expect(open("not-a-workspace")).rejects.toThrow("404");
  });
});

describe("the test-call buttons (hidden for launch)", () => {
  it("are off by default, and need both flags", () => {
    vi.stubEnv("TEST_CALL_SCREENS", "1");
    vi.stubEnv("TEST_CALL_BUTTONS", "");
    expect(testCallButtons()).toBe(false);
    vi.stubEnv("TEST_CALL_BUTTONS", "1");
    expect(testCallButtons()).toBe(true);
    vi.stubEnv("TEST_CALL_SCREENS", "");
    expect(testCallButtons()).toBe(false);
  });
});
