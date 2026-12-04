import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import { backTarget } from "@/lib/nav/back-parent";

const nav = vi.hoisted(() => ({ path: "" as string | null }));
vi.mock("next/navigation", () => ({ usePathname: () => nav.path }));

import { BackTopLive } from "./BackTopLive";

afterEach(cleanup);
const BASE = "/app/tenants/T";
const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("bk.")));
const view = (initialPath: string | null) => <BackTopLive initialPath={initialPath} initial={backTarget(initialPath)} base={BASE} words={words} />;

describe("the back link follows the address bar (owner bug on production, 5 Dec 2026: 'Back to AI Team' stayed on Today)", () => {
  it("opened on a sub-page it shows the link; moving to Today (the workspace home) takes it away", () => {
    nav.path = `${BASE}/ai-team/training`;
    const { rerender } = render(view("/ai-team/training"));
    expect(screen.getByRole("link", { name: "Back to AI Team" })).toHaveAttribute("href", `${BASE}/ai-team`);
    nav.path = BASE; // Today: the layout is NOT rendered again, only the address changes
    rerender(view("/ai-team/training"));
    expect(screen.queryByRole("link")).toBeNull();
  });
  it("every top-level page the person can move to has no link, whatever page the layout first drew", () => {
    nav.path = `${BASE}/settings/business`;
    const { rerender } = render(view("/settings/business"));
    expect(screen.getByRole("link", { name: "Back to Settings" })).toBeInTheDocument();
    for (const top of ["", "/ai-team", "/my-assistant", "/leads", "/chats", "/performance", "/calls", "/campaigns", "/instant-leads", "/what-you-sell", "/connectors", "/phone-number", "/usage", "/billing", "/settings"]) {
      nav.path = BASE + top;
      rerender(view("/settings/business"));
      expect(screen.queryByRole("link"), top || "Today").toBeNull();
    }
  });
  it("opened on Today and moving to a sub-page, the link appears (the table loads then, not before)", async () => {
    nav.path = BASE;
    const { rerender } = render(view(null));
    expect(screen.queryByRole("link")).toBeNull();
    nav.path = `${BASE}/settings/business`;
    rerender(view(null));
    expect(await screen.findByRole("link", { name: "Back to Settings" })).toHaveAttribute("href", `${BASE}/settings`);
    nav.path = `${BASE}/leads`;
    rerender(view(null));
    await waitFor(() => expect(screen.queryByRole("link")).toBeNull());
  });
  it("coming back to the page the layout drew keeps its first-paint link; a query or a trailing slash makes no difference", async () => {
    nav.path = `${BASE}/jobs/new/`;
    render(view("/jobs/new?x=1"));
    expect(screen.getByRole("link", { name: "Back to AI Team" })).toBeInTheDocument();
    await act(async () => undefined);
  });
  it("outside a router (no address) the first paint stands", () => {
    nav.path = null;
    render(view("/calls/abc"));
    expect(screen.getByRole("link", { name: "Back to Calls" })).toBeInTheDocument();
  });
});
