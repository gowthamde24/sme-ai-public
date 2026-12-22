import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@/app/staff/control-actions", () => ({ controlAction: vi.fn() }));
vi.mock("@/app/staff/actions", () => ({ openAccessAction: vi.fn(), askOwnerAction: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }), usePathname: () => "/staff" }));
vi.mock("next/dynamic", async () => { const m = await import("@/components/v2/app/staff/control-dialog"); return { default: () => m.ControlDialog }; });

import { ControlButton } from "@/components/v2/app/staff/ControlButton";
import { ReasonDialog } from "@/components/v2/app/staff/ReasonDialog";

const T = "00000000-0000-4000-8000-000000000001";
const LINE = "Every reason you type is shown to the business.";
afterEach(() => cleanup());

describe("staff are told the business reads their reason (planner, 19 Dec 2026)", () => {
  it("the reason box for opening a business says so", () => {
    render(<ReasonDialog tenantId={T} name="Meenakshi Silks" onClose={vi.fn()} />);
    expect(screen.getByText(LINE)).toBeInTheDocument();
  });

  it("a business's own action says so; a platform switch (no business) does not", () => {
    render(<ControlButton label="Add a number after a complaint" title="Add a number after a complaint" request={{ kind: "dnc_add", tenantId: T }} fields="phone" confirm="DO-NOT-CALL" />);
    fireEvent.click(screen.getByRole("button", { name: "Add a number after a complaint" }));
    expect(screen.getByRole("dialog")).toHaveTextContent(LINE);
    cleanup();
    render(<ControlButton label="Stop all WhatsApp sending" title="Stop all WhatsApp sending" request={{ kind: "outbox", enabled: false }} confirm="WHATSAPP-OFF" />);
    fireEvent.click(screen.getByRole("button", { name: "Stop all WhatsApp sending" }));
    expect(screen.getByRole("dialog")).not.toHaveTextContent(LINE);
  });
});
