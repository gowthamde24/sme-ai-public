import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const read = { jobs: vi.fn(), employees: vi.fn(), calls: vi.fn() };
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), refresh: vi.fn() }), notFound: () => { throw new Error("404"); }, redirect: () => { throw new Error("redirect"); } }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ id: "u", accessToken: "tok", email: "a@b.test" }) }));
vi.mock("@/i18n/get-lang", () => ({ getLang: async () => "en" }));
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), fetchTenant: async () => ({ role: "sales" }) }));
vi.mock("@/lib/api/jobs", async (orig) => ({ ...(await orig<typeof import("@/lib/api/jobs")>()), readJobs: () => read.jobs() }));
vi.mock("@/lib/api/employees", async (orig) => ({ ...(await orig<typeof import("@/lib/api/employees")>()), getEmployees: () => read.employees() }));
vi.mock("@/lib/api/campaigns", async (orig) => ({ ...(await orig<typeof import("@/lib/api/campaigns")>()), getCallList: () => read.calls() }));
vi.mock("@/lib/ai-team/members", () => ({ getMembers: async () => null }));
vi.mock("@/lib/assistant-status/source", () => ({ readAssistantStatus: async () => null }));
vi.mock("@/lib/packs/read", () => ({ readPackCached: async () => ({ modules: ["campaigns"] }) }));

import { MOCK_PAGE_JOBS } from "@/lib/jobs/mock";

import JobsRoute from "./page";

const T = "22222222-2222-4222-8222-222222222222";
const draw = async () => render(await JobsRoute({ params: Promise.resolve({ tenantId: T }), searchParams: Promise.resolve({}) } as unknown as Parameters<typeof JobsRoute>[0]));
beforeEach(() => {
  vi.stubEnv("JOBS", "1");
  vi.stubEnv("EMPLOYEES", "1");
  read.jobs.mockResolvedValue(MOCK_PAGE_JOBS);
  read.employees.mockRejectedValue(new Error("no answer"));
  read.calls.mockResolvedValue({ items: [] });
});
afterEach(() => {
  cleanup();
  vi.unstubAllEnvs();
});

describe("the AI Team page when something could not be read (review of #1738)", () => {
  it("the jobs: 'could not be read just now' with 'Try again', never 'not ready for your workspace yet'; the call list stays reachable", async () => {
    read.jobs.mockResolvedValue(null);
    await draw();
    const box = document.querySelector('[data-part="jobs-na"]') as HTMLElement;
    expect(box).toHaveTextContent("The jobs could not be read just now.");
    expect(within(box).getByRole("button", { name: "Try again" })).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/not ready/);
    expect(screen.getByRole("link", { name: "Call list" })).toHaveAttribute("href", `/app/tenants/${T}/call-list`);
  });
  it("the assistant: the same, and the jobs below still show", async () => {
    await draw();
    const box = document.querySelector('[data-part="emp-na"]') as HTMLElement;
    expect(box).toHaveTextContent("Your assistant could not be read just now.");
    expect(within(box).getByRole("button", { name: "Try again" })).toBeInTheDocument();
    await vi.waitFor(() => expect(document.querySelectorAll("[data-job]").length).toBeGreaterThan(0)); // the rows are a chunk of their own
    expect(document.body.textContent).not.toMatch(/not ready/);
  });
  it("the call list: a small link while nobody is on it, and a failed read is said", async () => {
    await draw();
    expect(screen.getByRole("link", { name: "Call list" })).toBeInTheDocument();
    cleanup();
    read.calls.mockRejectedValue(new Error("no answer"));
    await draw();
    expect(document.querySelector('[data-part="calllist-link"]')).toHaveTextContent("Could not be read just now");
  });
});
