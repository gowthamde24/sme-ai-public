import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, refresh: vi.fn() }), usePathname: () => "/", useSearchParams: () => new URLSearchParams() }));

import { appDict } from "@/i18n/app";
import { fetchLead } from "@/lib/api/crm";

import { TestLeadBar } from "./TestLeadBar";

const W = appDict("en") as Record<string, string>;
afterEach(() => {
  cleanup();
  push.mockReset();
});

describe("a test lead (C1's is_test)", () => {
  it("says it is a test lead and, for the owner and the admin, removes it (archives it) and goes back to the list", async () => {
    const remove = vi.fn(async () => ({ ok: true }) as const);
    render(<TestLeadBar words={W} canRemove remove={remove} backHref="/app/tenants/t/lead-desk" />);
    expect(screen.getByText("Test lead")).toBeInTheDocument();
    expect(screen.getByText("Made by a Test button. It is not a real customer.")).toBeInTheDocument();
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Remove test lead" })));
    expect(remove).toHaveBeenCalled();
    expect(push).toHaveBeenCalledWith("/app/tenants/t/lead-desk");
  });
  it("Sales sees the note and no button; a failure says so and stays", async () => {
    render(<TestLeadBar words={W} canRemove={false} remove={vi.fn()} backHref="/x" />);
    expect(screen.queryByRole("button")).toBeNull();
    cleanup();
    render(<TestLeadBar words={W} canRemove remove={vi.fn(async () => ({ ok: false, error: "down" }) as const)} backHref="/x" />);
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Remove test lead" })));
    expect(await screen.findByRole("alert")).toHaveTextContent("We could not remove it just now.");
    expect(push).not.toHaveBeenCalled();
  });
  it("the lead reads is_test only when it is exactly true", async () => {
    const T = "11111111-1111-4111-8111-111111111111";
    const L = "22222222-2222-4222-8222-222222222222";
    const row = { id: L, company_id: null, status: "new", source: null, created_via: "manual", created_at: "2026-12-01T00:00:00Z" };
    const stub = (body: unknown) => vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } })));
    stub({ ...row, is_test: true });
    expect((await fetchLead("tok", T, L)).is_test).toBe(true);
    stub({ ...row, is_test: "yes" });
    expect("is_test" in (await fetchLead("tok", T, L))).toBe(false);
    stub(row);
    expect("is_test" in (await fetchLead("tok", T, L))).toBe(false);
    vi.unstubAllGlobals();
  });
});
