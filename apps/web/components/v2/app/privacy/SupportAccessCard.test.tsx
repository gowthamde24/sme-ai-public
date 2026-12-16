import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";

import { SupportAccessCard } from "./SupportAccessCard";

const WORDS = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("sa.")));
afterEach(cleanup);

describe("Support visits in Settings > Privacy (owner, 15 Dec 2026)", () => {
  it("the Owner switches on Require my OK, then allows one visit for 30 minutes", async () => {
    const set = vi.fn(async (on: boolean) => ({ ok: true as const, access: { requireOk: on, approvedUntil: null } }));
    const until = new Date(Date.now() + 30 * 60_000).toISOString();
    const approve = vi.fn(async () => ({ ok: true as const, access: { requireOk: true, approvedUntil: until } }));
    render(<SupportAccessCard words={WORDS} initial={{ requireOk: false, approvedUntil: null }} owner locale="en-IN" now={Date.now()} set={set} approve={approve} />);
    expect(screen.getByText(/look at your account only to help you/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("checkbox", { name: "Require my OK before support views my account" }));
    await waitFor(() => expect(set).toHaveBeenCalledWith(true));
    fireEvent.click(await screen.findByRole("button", { name: "Allow one visit for 30 minutes" }));
    await waitFor(() => expect(approve).toHaveBeenCalled());
    expect(await screen.findByText(/^Allowed until /)).toBeInTheDocument();
  });
  it("other roles read the sentence only; the second factor is said in plain words", async () => {
    const { unmount } = render(<SupportAccessCard words={WORDS} initial={null} owner={false} locale="en-IN" now={0} set={vi.fn()} approve={vi.fn()} />);
    expect(screen.queryByRole("checkbox")).toBeNull();
    unmount();
    const set = vi.fn(async () => ({ ok: false as const, error: "step_up" as const }));
    render(<SupportAccessCard words={WORDS} initial={{ requireOk: false, approvedUntil: null }} owner locale="en-IN" now={0} set={set} approve={vi.fn()} />);
    fireEvent.click(screen.getByRole("checkbox"));
    expect(await screen.findByRole("alert")).toHaveTextContent("second code");
  });
});

describe("support asks first (C1's support-visit-requests)", () => {
  const REQ = { id: "44444444-4444-4444-8444-444444444444", reason: "Your WhatsApp templates are not sending; we want to check the setup.", requestedAt: "2026-12-16T04:00:00Z", expiresAt: "2026-12-17T04:00:00Z" };
  const NOW2 = Date.parse("2026-12-16T05:00:00Z");
  const on = { requireOk: true, approvedUntil: null };
  const words2 = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("sa.")));
  it("an open request shows the reason, when it was asked and when it ends by itself, with Allow for 30 minutes and Not now", () => {
    render(<SupportAccessCard words={words2} initial={on} owner locale="en-IN" now={NOW2} set={vi.fn()} approve={vi.fn()} requests={[REQ]} decide={vi.fn()} />);
    const r = document.querySelector('[data-part="visit-request"]') as HTMLElement;
    expect(r).toHaveTextContent("Stack19 support asks to look at your account");
    expect(r).toHaveTextContent("Reason: Your WhatsApp templates are not sending; we want to check the setup.");
    expect(r).toHaveTextContent("Asked 16 Dec, 9:30 am. If you do nothing, it ends by itself at 17 Dec, 9:30 am.");
    expect(screen.getByRole("button", { name: "Allow for 30 minutes" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Not now" })).toBeInTheDocument();
    expect(document.getElementById("support-visits")).not.toBeNull();
  });
  it("Allow: the visit is open until its time and the request leaves", async () => {
    const decide = vi.fn(async () => ({ ok: true as const, access: { requireOk: true, approvedUntil: "2026-12-16T05:30:00Z" } }));
    render(<SupportAccessCard words={words2} initial={on} owner locale="en-IN" now={NOW2} set={vi.fn()} approve={vi.fn()} requests={[REQ]} decide={decide} />);
    fireEvent.click(screen.getByRole("button", { name: "Allow for 30 minutes" }));
    await waitFor(() => expect(decide).toHaveBeenCalledWith(REQ.id, true));
    await waitFor(() => expect(document.querySelector('[data-part="visit-request"]')).toBeNull());
    expect(document.querySelector('[data-part="approved"]')).not.toBeNull();
  });
  it("Not now: the request leaves and the page says support will not look for it", async () => {
    const decide = vi.fn(async () => ({ ok: true as const, access: on }));
    render(<SupportAccessCard words={words2} initial={on} owner locale="en-IN" now={NOW2} set={vi.fn()} approve={vi.fn()} requests={[REQ]} decide={decide} />);
    fireEvent.click(screen.getByRole("button", { name: "Not now" }));
    await waitFor(() => expect(decide).toHaveBeenCalledWith(REQ.id, false));
    expect(await screen.findByText("Done. Support will not look at your account for this request.")).toBeInTheDocument();
  });
  it("a request that already ended says so; a second-factor refusal says what to do and keeps it", async () => {
    const gone = vi.fn(async () => ({ ok: false as const, error: "gone" as const }));
    const { unmount } = render(<SupportAccessCard words={words2} initial={on} owner locale="en-IN" now={NOW2} set={vi.fn()} approve={vi.fn()} requests={[REQ]} decide={gone} />);
    fireEvent.click(screen.getByRole("button", { name: "Not now" }));
    expect(await screen.findByText("That request has already ended.")).toBeInTheDocument();
    unmount();
    const step = vi.fn(async () => ({ ok: false as const, error: "step_up" as const }));
    render(<SupportAccessCard words={words2} initial={on} owner locale="en-IN" now={NOW2} set={vi.fn()} approve={vi.fn()} requests={[REQ]} decide={step} />);
    fireEvent.click(screen.getByRole("button", { name: "Allow for 30 minutes" }));
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(document.querySelector('[data-part="visit-request"]')).not.toBeNull();
  });
  it("an expired request, the switch off, or not the Owner: no request shown", () => {
    const { unmount } = render(<SupportAccessCard words={words2} initial={on} owner locale="en-IN" now={Date.parse("2026-12-18T00:00:00Z")} set={vi.fn()} approve={vi.fn()} requests={[REQ]} decide={vi.fn()} />);
    expect(document.querySelector('[data-part="visit-request"]')).toBeNull();
    unmount();
    const b = render(<SupportAccessCard words={words2} initial={{ requireOk: false, approvedUntil: null }} owner locale="en-IN" now={NOW2} set={vi.fn()} approve={vi.fn()} requests={[REQ]} decide={vi.fn()} />);
    expect(document.querySelector('[data-part="visit-request"]')).toBeNull();
    b.unmount();
    render(<SupportAccessCard words={words2} initial={on} owner={false} locale="en-IN" now={NOW2} set={vi.fn()} approve={vi.fn()} requests={[REQ]} decide={vi.fn()} />);
    expect(document.querySelector('[data-part="visit-request"]')).toBeNull();
  });
});
