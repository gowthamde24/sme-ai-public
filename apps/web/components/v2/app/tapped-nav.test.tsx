import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { NO_COUNTS } from "@/lib/nav-counts";

let here = "/app/tenants/x/review";
vi.mock("next/navigation", () => ({ usePathname: () => here }));

import { NavGroups } from "./NavGroups";
import { menuGroups, type PackFrame } from "./nav";
import { tapNav, useTappedNav } from "./tapped-nav";
import { PageSkeleton } from "./robust/Skeleton";
import { shapeOf } from "./robust/RouteSkeleton";

const T = "22222222-2222-2222-2222-222222222222";
const PACK: PackFrame = { name: "Textiles", accent: "rose_silk", validated: true, coreTab: "quotes", modules: ["today", "enquiries", "quotes", "orders", "visits", "office", "contacts", "catalogue", "inbox", "reports", "integrations", "lead_finder"], labels: {} };

beforeEach(() => {
  here = "/app/tenants/x/review";
  window.history.replaceState({}, "", here);
});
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

function Probe({ at }: { at: string }) {
  return <p data-testid="tapped">{useTappedNav(at) ?? "none"}</p>;
}

describe("the tapped row ends when the window's page changes (job fast-taps, review of 93ceb3806)", () => {
  it("the page arrived: cleared", () => {
    const { rerender } = render(<Probe at="/a" />);
    act(() => tapNav("/b?x=1", "/a"));
    expect(screen.getByTestId("tapped")).toHaveTextContent("/b?x=1");
    rerender(<Probe at="/b" />);
    expect(screen.getByTestId("tapped")).toHaveTextContent("none");
  });
  it("a redirect took the window to a third page: cleared at once, not after eight seconds", () => {
    const { rerender } = render(<Probe at="/a" />);
    act(() => tapNav("/b", "/a"));
    rerender(<Probe at="/c" />);
    expect(screen.getByTestId("tapped")).toHaveTextContent("none");
  });
  it("Back or Forward (popstate): cleared", () => {
    render(<Probe at="/a" />);
    act(() => tapNav("/b", "/a"));
    expect(screen.getByTestId("tapped")).toHaveTextContent("/b");
    act(() => void window.dispatchEvent(new PopStateEvent("popstate")));
    expect(screen.getByTestId("tapped")).toHaveTextContent("none");
  });
  it("a tap on the page already shown is no tap", () => {
    render(<Probe at="/a" />);
    act(() => tapNav("/a?tab=x", "/a"));
    expect(screen.getByTestId("tapped")).toHaveTextContent("none");
  });
});

describe("the frame of the workspace's one boundary takes its shape from the address", () => {
  const W = "/app/tenants/22222222-2222-4222-8222-222222222222";
  it.each([
    ["/calls", "split"], ["/calls/123", "split"], ["/chats", "split"], ["/chats/456", "split"],
    ["/review", "list"], ["/lead-desk", "list"], ["/visits", "list"], ["/outbox", "list"], ["/visits/", "list"],
    ["/settings", "form"], ["/my-assistant", "form"], ["/phone-number", "form"], ["/billing", "form"],
    ["/settings/calls/hand-over", "cards"], ["/billing/invoices/INV-1", "cards"], ["/report/abc", "cards"], ["/report", "cards"], ["/performance", "cards"], ["/callsign", "cards"], ["", "cards"],
  ] as const)("%s is %s", (rest, shape) => {
    expect(shapeOf(`${W}${rest}`)).toBe(shape);
  });
  it("no address: the general frame", () => {
    expect(shapeOf(null)).toBe("cards");
  });
});
