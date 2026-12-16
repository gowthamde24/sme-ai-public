import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import { parseHistory, sampleHistory } from "@/lib/phone-picker/history";
import type { PlannedNumber } from "@/lib/phone-picker/renewal";

vi.mock("next/link", () => ({ default: ({ href, children, ...p }: { href: string; children: React.ReactNode }) => <a href={href} {...p}>{children}</a> }));

import { MyNumbers } from "./MyNumbers";

const WORDS = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("ren.") || k.startsWith("pick.err.") || k.startsWith("pick.type.short.")));
const N: PlannedNumber = { id: "33333333-3333-4333-8333-333333333333", number: "+914071234567", display: "+91 40712 34567", type: "landline", lifecycle: "active", renewal: "on", renewsOn: "2027-01-15", endsOn: null, rentText: "₹499" };
afterEach(cleanup);

describe("Your numbers: renewing (owner, 15 Dec 2026)", () => {
  it("a renewing number says when and how much; Stop renewing explains first, then the number shows when it ends, with Keep this number and Get another number", async () => {
    const renew = vi.fn(async (_id: string, on: boolean) => ({ ok: true as const, number: on ? N : { ...N, lifecycle: "ending" as const, renewal: "off" as const, renewsOn: null, endsOn: "2027-01-14" } }));
    render(<MyNumbers words={WORDS} numbers={[N]} canAdd buyHref="/buy" owner locale="en-IN" renew={renew} />);
    expect(screen.getByText("Renews on 15 January 2027 · ₹499 from your credits")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Stop renewing" }));
    expect(screen.getByText(/It keeps answering calls until 15 January 2027, then it is released\./)).toBeInTheDocument();
    fireEvent.click(document.querySelector('[data-part="stop-now"]')!);
    await waitFor(() => expect(renew).toHaveBeenCalledWith(N.id, false));
    expect(await screen.findByText("Ends on 14 January 2027. It answers calls until then.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Get another number" })).toHaveAttribute("href", "/buy");
    fireEvent.click(screen.getByRole("button", { name: "Keep this number" }));
    await waitFor(() => expect(renew).toHaveBeenLastCalledWith(N.id, true));
    expect(await screen.findByText(/Renews on 15 January 2027/)).toBeInTheDocument();
  });
  it("not the Owner: no buttons; a refusal is said in plain words", async () => {
    const { unmount } = render(<MyNumbers words={WORDS} numbers={[N]} canAdd={false} buyHref="/buy" owner={false} locale="en-IN" renew={vi.fn()} />);
    expect(screen.queryByRole("button")).toBeNull();
    unmount();
    const renew = vi.fn(async () => ({ ok: false as const, error: "held" as const }));
    render(<MyNumbers words={WORDS} numbers={[N]} canAdd={false} buyHref="/buy" owner locale="en-IN" renew={renew} />);
    fireEvent.click(screen.getByRole("button", { name: "Stop renewing" }));
    fireEvent.click(document.querySelector('[data-part="stop-now"]')!);
    expect(await screen.findByRole("alert")).toHaveTextContent("Add credits first");
  });
});

describe("each number's history (NUMBER_HISTORY, C1's #1499)", () => {
  const n0 = { id: "00000000-0000-4000-8000-0000000000a1", number: "+914071234567", display: "+91 40 7123 4567", type: "landline" as const, lifecycle: "active" as const, renewal: "on" as const, renewsOn: "2027-01-15", endsOn: null, rentText: "₹499" };
  const words2 = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("hist.") || k.startsWith("ren.") || k.startsWith("pick.")));
  it("folded under the number: bought on, rent paid until, the calls in counts, the last call, all as Indian days", () => {
    render(<MyNumbers words={words2} numbers={[n0]} canAdd={false} buyHref="/x" owner locale="en-IN" renew={vi.fn()} history={{ [n0.id]: sampleHistory() }} />);
    const part = document.querySelector('[data-part="number-history"]') as HTMLElement;
    expect(part.tagName).toBe("DETAILS");
    expect(within(part).getByText("History")).toBeInTheDocument();
    expect(part).toHaveTextContent("Bought on 15 November 2026");
    expect(part).toHaveTextContent("Rent ₹499 a month · paid until 14 January 2027");
    expect(part).toHaveTextContent("42 calls · 37 answered · 18 in the last 30 days");
    expect(part).toHaveTextContent("30 incoming · 12 outgoing");
    expect(part).toHaveTextContent("Last call 15 December 2026");
  });
  it("an India-evening moment is that Indian day, not the day before (UTC)", () => {
    const h = { ...sampleHistory(), boughtOn: "2026-12-15T20:00:00Z" }; // 01:30 on 16 Dec in India
    render(<MyNumbers words={words2} numbers={[n0]} canAdd={false} buyHref="/x" owner locale="en-IN" renew={vi.fn()} history={{ [n0.id]: h }} />);
    expect(document.querySelector('[data-part="bought"]')).toHaveTextContent("Bought on 16 December 2026");
  });
  it("rent due shows until when it keeps working; on hold says so; no calls says 'No calls yet.'", () => {
    const grace = { ...sampleHistory(), rent: { status: "grace" as const, pricePaise: 49900, paidUntil: "2026-12-14T23:59:59+05:30", graceUntil: "2026-12-21T23:59:59+05:30" }, calls: { total: 0, answered: 0, last30: 0, inbound: 0, outbound: 0, lastAt: null } };
    const { unmount } = render(<MyNumbers words={words2} numbers={[n0]} canAdd={false} buyHref="/x" owner locale="en-IN" renew={vi.fn()} history={{ [n0.id]: grace }} />);
    expect(document.querySelector('[data-part="rent"]')).toHaveTextContent("Rent due: paid until 14 December 2026. It keeps working until 21 December 2026.");
    expect(document.querySelector('[data-part="calls"]')).toHaveTextContent("No calls yet.");
    expect(document.querySelector('[data-part="calls-dir"]')).toBeNull();
    unmount();
    render(<MyNumbers words={words2} numbers={[n0]} canAdd={false} buyHref="/x" owner locale="en-IN" renew={vi.fn()} history={{ [n0.id]: { ...grace, rent: { ...grace.rent, status: "held" as const } } }} />);
    expect(document.querySelector('[data-part="rent"]')).toHaveTextContent("On hold: the rent was not paid.");
  });
  it("no history for a number (not read, or the switch off): no History section", () => {
    render(<MyNumbers words={words2} numbers={[n0]} canAdd={false} buyHref="/x" owner locale="en-IN" renew={vi.fn()} />);
    expect(document.querySelector('[data-part="number-history"]')).toBeNull();
  });
});

describe("parseHistory", () => {
  it("reads C1's answer and refuses a broken one", () => {
    const h = parseHistory({ id: "x", number: "+914071234567", display: "x", bought_on: "2026-11-15T05:00:00Z", rent: { status: "active", price_paise: 49900, paid_until: "2027-01-14T18:29:59Z" }, calls: { total: 3, answered: 2, last_30_days: 1, inbound: 2, outbound: 1, last_at: null } });
    expect(h?.rent?.pricePaise).toBe(49900);
    expect(h?.calls).toEqual({ total: 3, answered: 2, last30: 1, inbound: 2, outbound: 1, lastAt: null });
    expect(parseHistory({ bought_on: "nope" })).toBeNull();
    expect(parseHistory({ bought_on: "2026-11-15T05:00:00Z", rent: null })?.rent).toBeNull();
    expect(parseHistory({ bought_on: "2026-11-15T05:00:00Z", rent: { status: "weird", price_paise: 1, paid_until: "2027-01-14T18:29:59Z" } })?.rent).toBeNull();
    expect(parseHistory(null)).toBeNull();
  });
});
