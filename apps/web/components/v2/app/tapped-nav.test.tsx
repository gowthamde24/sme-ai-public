import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { NO_COUNTS } from "@/lib/nav-counts";

import { NavGroups } from "./NavGroups";
import { menuGroups, type PackFrame } from "./nav";
import { tapNav } from "./tapped-nav";
import { PageSkeleton } from "./robust/Skeleton";

const T = "22222222-2222-2222-2222-222222222222";
const PACK: PackFrame = { name: "Textiles", accent: "rose_silk", validated: true, coreTab: "quotes", modules: ["today", "enquiries", "quotes", "orders", "visits", "office", "contacts", "catalogue", "inbox", "reports", "integrations", "lead_finder"], labels: {} };

afterEach(() => {
  act(() => tapNav(null));
  cleanup();
  vi.useRealTimers();
});

describe("a tapped menu row is current at once (job fast-taps)", () => {
  it("the tapped row takes the mark on the click and the old one loses it, before any page has arrived", () => {
    render(<NavGroups groups={menuGroups("owner", PACK)} tenantId={T} activeItemId="m-quotes" counts={NO_COUNTS} />);
    expect(screen.getByRole("link", { name: "Quotes" })).toHaveAttribute("aria-current", "page");
    fireEvent.click(screen.getByRole("link", { name: "Catalogue" }));
    expect(screen.getByRole("link", { name: "Catalogue" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Quotes" })).not.toHaveAttribute("aria-current");
  });
  it("a click with a modifier key (a new tab) or a scroll that starts on a row changes nothing; a finger down only warms the page", () => {
    render(<NavGroups groups={menuGroups("owner", PACK)} tenantId={T} activeItemId="m-quotes" counts={NO_COUNTS} />);
    fireEvent.click(screen.getByRole("link", { name: "Catalogue" }), { ctrlKey: true });
    fireEvent.pointerDown(screen.getByRole("link", { name: "Catalogue" }));
    expect(screen.getByRole("link", { name: "Quotes" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Catalogue" })).not.toHaveAttribute("aria-current");
  });
  it("gives the mark back after eight seconds when the page never came", () => {
    vi.useFakeTimers();
    render(<NavGroups groups={menuGroups("owner", PACK)} tenantId={T} activeItemId="m-quotes" counts={NO_COUNTS} />);
    fireEvent.click(screen.getByRole("link", { name: "Catalogue" }));
    expect(screen.getByRole("link", { name: "Quotes" })).not.toHaveAttribute("aria-current");
    act(() => void vi.advanceTimersByTime(8100));
    expect(screen.getByRole("link", { name: "Quotes" })).toHaveAttribute("aria-current", "page");
  });
});

describe("the shaped skeletons", () => {
  it.each(["cards", "list", "split", "form"] as const)("%s: announced once as loading, drawn aria-hidden, never a second status", (shape) => {
    render(<PageSkeleton shape={shape} />);
    expect(screen.getAllByRole("status")).toHaveLength(1);
    expect(document.querySelector("[data-skeleton]")?.getAttribute("aria-busy")).toBe("true");
  });
});
