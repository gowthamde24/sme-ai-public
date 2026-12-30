import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { NO_COUNTS } from "@/lib/nav-counts";

import { NavGroups } from "./NavGroups";
import { menuGroups, type PackFrame } from "./nav";
import { PageSkeleton, shapeOf } from "./robust/Skeleton";
import { SkeletonShapes } from "./robust/SkeletonShapes";
import { tapMark } from "./tap-mark";

const T = "22222222-2222-2222-2222-222222222222";
const PACK: PackFrame = { name: "Textiles", accent: "rose_silk", validated: true, coreTab: "quotes", modules: ["today", "enquiries", "quotes", "orders", "visits", "office", "contacts", "catalogue", "inbox", "reports", "integrations", "lead_finder"], labels: {} };

const html = document.documentElement;
const flags = () => ({ tapping: html.hasAttribute("data-tapping"), more: html.hasAttribute("data-tap-more") });

beforeEach(() => {
  window.history.replaceState({}, "", "/app/tenants/x/review");
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  for (const a of ["data-tapping", "data-tap-more"]) html.removeAttribute(a);
});

describe("a tapped row is marked at once and the mark goes when the page has changed (job fast-taps)", () => {
  const row = (inSheet = false) => {
    const a = document.createElement("a");
    if (inSheet) {
      const sheet = document.createElement("div");
      sheet.setAttribute("data-more-sheet", "");
      sheet.append(a);
      document.body.append(sheet);
    } else document.body.append(a);
    return a;
  };
  it("marks the row and the window, a row of the More sheet also More", () => {
    const a = row();
    act(() => tapMark(a));
    expect(a).toHaveAttribute("data-tapped");
    expect(flags()).toEqual({ tapping: true, more: false });
    const b = row(true);
    act(() => tapMark(b));
    expect(a).not.toHaveAttribute("data-tapped"); // (a new tap takes the mark over)
    expect(b).toHaveAttribute("data-tapped");
    expect(flags()).toEqual({ tapping: true, more: true });
  });
  it("goes when the page changed: arrived, or a redirect to another page", () => {
    vi.useFakeTimers();
    const a = row();
    tapMark(a);
    vi.advanceTimersByTime(200);
    expect(a).toHaveAttribute("data-tapped");
    window.history.pushState({}, "", "/app/tenants/x/elsewhere");
    vi.advanceTimersByTime(60);
    expect(a).not.toHaveAttribute("data-tapped");
    expect(flags()).toEqual({ tapping: false, more: false });
  });
  it("goes on Back or Forward (popstate), and after eight seconds when the page never came", () => {
    vi.useFakeTimers();
    const a = row();
    tapMark(a);
    window.dispatchEvent(new PopStateEvent("popstate"));
    expect(flags().tapping).toBe(false);
    tapMark(a);
    vi.advanceTimersByTime(7900);
    expect(flags().tapping).toBe(true);
    vi.advanceTimersByTime(300);
    expect(flags().tapping).toBe(false);
  });
  it("a plain click on the page's own row ends a mark that is still running (Calls, then back to the same page)", () => {
    render(<NavGroups groups={menuGroups("owner", PACK)} tenantId={T} activeItemId="m-quotes" counts={NO_COUNTS} />);
    const own = screen.getByRole("link", { name: "Quotes" }) as HTMLAnchorElement;
    const other = screen.getByRole("link", { name: "Catalogue" }) as HTMLAnchorElement;
    window.history.replaceState({}, "", new URL(own.href).pathname);
    fireEvent.click(other);
    expect(other).toHaveAttribute("data-tapped");
    fireEvent.click(own);
    expect(other).not.toHaveAttribute("data-tapped");
    expect(flags().tapping).toBe(false);
  });
  it("a click on a menu row marks it (the module listens for it itself), a click with a modifier key, or on the page already shown, does not", async () => {
    render(<NavGroups groups={menuGroups("owner", PACK)} tenantId={T} activeItemId="m-quotes" counts={NO_COUNTS} />);
    const link = screen.getByRole("link", { name: "Catalogue" }) as HTMLAnchorElement;
    fireEvent.click(link, { ctrlKey: true });
    await new Promise((r) => setTimeout(r, 50));
    expect(link).not.toHaveAttribute("data-tapped");
    window.history.replaceState({}, "", new URL(link.href).pathname);
    fireEvent.click(link); // (the page already shown)
    expect(link).not.toHaveAttribute("data-tapped");
    window.history.replaceState({}, "", "/app/tenants/x/review");
    fireEvent.click(link);
    await waitFor(() => expect(link).toHaveAttribute("data-tapped"));
    expect(screen.getByRole("link", { name: "Quotes" })).toHaveAttribute("aria-current", "page"); // (the page's own mark is still the page's: the stylesheet shows the tapped one)
  });
});

describe("the shaped skeletons", () => {
  it.each(["cards", "list", "split", "form"] as const)("%s: announced once as loading, drawn aria-hidden, never a second status", (shape) => {
    render(<PageSkeleton shape={shape}><SkeletonShapes /></PageSkeleton>);
    expect(screen.getAllByRole("status")).toHaveLength(1);
    expect(document.querySelector("[data-skeleton]")?.getAttribute("aria-busy")).toBe("true");
    expect(document.querySelector("[data-skeleton] [data-shape]")?.getAttribute("data-shape")).toBe(shape); // (the shapes are on the page; this attribute shows the one asked for)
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
