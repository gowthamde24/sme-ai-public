import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import type { SheetLink } from "@/lib/lead-desk/imports/types";

import { SheetSteps } from "./SheetSteps";

afterEach(cleanup);
const actions = { read: vi.fn(), preview: vi.fn(), import: vi.fn(), createLink: vi.fn(), linkAct: vi.fn(), listLinks: vi.fn() } as never;
const link: SheetLink = { id: "l1", status: "active", source: "Sheet one", last_synced_at: "2026-12-04T10:00:00Z", last_row_count: 5, last_result: null, last_error: null, created_at: "2026-12-01T10:00:00Z", next_sync_at: null };
const show = (sheets: Parameters<typeof SheetSteps>[0]["sheets"]) => render(<SheetSteps words={appDict("en") as Record<string, string>} base="/app/tenants/T" role="owner" test={false} fileEndpoint="/f" actions={actions} sheets={sheets} />);

describe("SheetSteps", () => {
  it("when sheets cannot be linked it says so and leads to Add leads", () => {
    show(null);
    expect(screen.getByText(/We cannot link sheets right now/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Add leads from a file or a list" })).toHaveAttribute("href", "/app/tenants/T/import");
  });
  it("starts on step 1 (share by link, with the warning), Next opens step 2 and marks step 1 done; no share-with-address step", () => {
    show({ access: { modes: [] } as never, links: [] });
    expect(screen.getByText(/Anyone who has the link can read the sheet/)).toBeInTheDocument();
    expect(screen.queryByText(/service account address/i)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(document.querySelector('[data-step="1"]')?.getAttribute("data-state")).toBe("done");
    expect(document.querySelector('[data-step="2"]')?.getAttribute("data-state")).toBe("now");
    expect(screen.getByText(/We find the columns/)).toBeInTheDocument();
  });
  it("sheets already linked are listed first, with 'Add another sheet' to start the steps", () => {
    show({ access: { modes: [] } as never, links: [link] });
    expect(screen.getByRole("heading", { name: "Your sheets" })).toBeInTheDocument();
    expect(document.querySelector("[data-part=linked-sheets]")).not.toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Add another sheet" }));
    expect(document.querySelector("[data-part=linked-sheets]")).toBeNull();
    expect(screen.getByText("Share your sheet")).toBeInTheDocument();
  });
});
