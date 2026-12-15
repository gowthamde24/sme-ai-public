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
