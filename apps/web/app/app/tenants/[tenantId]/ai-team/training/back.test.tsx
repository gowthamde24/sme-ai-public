import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

vi.mock("../../my-assistant/view", () => ({ renderMyAssistant: async (_t: string, section: string) => <main>{section}</main> }));
vi.mock("@/i18n/get-lang", () => ({ getLang: async () => "en" }));

import TrainingPage from "./page";

const T = "22222222-2222-4222-8222-222222222222";
const J = "33333333-3333-4333-8333-333333333333";
const draw = async (query: Record<string, string>) => render(await TrainingPage({ params: Promise.resolve({ tenantId: T }), searchParams: Promise.resolve(query) } as never));
beforeEach(() => void vi.stubEnv("DESIGN_V6", "1"));
afterEach(() => {
  cleanup();
  vi.unstubAllEnvs();
});

it("opened from a team member's page: the way back to it above Voice & tone (owner, 24 Dec 2026)", async () => {
  await draw({ section: "voice", from: J, greeting: "te" });
  expect(screen.getByRole("link", { name: "← Back to the team member" })).toHaveAttribute("href", `/app/tenants/${T}/jobs/${J}`);
  expect(screen.getByRole("main")).toHaveTextContent("voice");
});
it("no 'from', or one that is not a team member's id: no such link", async () => {
  await draw({ section: "voice" });
  await draw({ section: "voice", from: "//evil.example" });
  expect(screen.queryByRole("link")).toBeNull();
});
