import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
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
