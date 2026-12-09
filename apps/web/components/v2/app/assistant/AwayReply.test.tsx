import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import type { AwayReply as State } from "@/lib/away-reply/types";

import { AwayReply } from "./AwayReply";

afterEach(cleanup);
const words = appDict("en");
const STATE: State = { enabled: false, texts: { en: "We are closed, back at 9." }, defaults: { en: "E default", te: "T default", hi: "H default", kn: "K default" }, changedAt: null, sentToday: 0, dailyLimit: 200 };
const save = () => vi.fn(async (i: { enabled: boolean; texts: Record<string, string> }) => ({ ok: true as const, data: { ...STATE, enabled: i.enabled, texts: i.texts, sentToday: 3 } }));

describe("When the assistant is away", () => {
  it("one switch and one box per language; an empty box shows our own sentence as its placeholder; Hindi and Kannada say theirs is being checked", () => {
    render(<AwayReply words={words} initial={STATE} canEdit save={save()} securityHref="/s" />);
    expect(screen.getByRole("checkbox", { name: "Send this message when nobody can answer" })).not.toBeChecked();
    expect(screen.getByLabelText("Message in English")).toHaveValue("We are closed, back at 9.");
    expect(screen.getByLabelText("Message in తెలుగు")).toHaveAttribute("placeholder", "T default");
    expect(screen.getByLabelText("Message in हिन्दी")).toHaveAttribute("placeholder", "H default");
    expect(screen.getAllByText(/still being checked/)).toHaveLength(2);
    expect(screen.getByText(/once per customer in 12 hours and never contains a price/)).toBeInTheDocument();
  });
  it("Save sends the switch and the typed words, shows what the API answered and says Saved", async () => {
    const s = save();
    render(<AwayReply words={words} initial={STATE} canEdit save={s} securityHref="/s" />);
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.change(screen.getByLabelText("Message in తెలుగు"), { target: { value: "రేపు కలుద్దాం" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(s).toHaveBeenCalledTimes(1));
    expect(s.mock.calls[0][0]).toMatchObject({ enabled: true, texts: { te: "రేపు కలుద్దాం", en: "We are closed, back at 9." } });
    expect(await screen.findByRole("status")).toHaveTextContent("Saved.");
    expect(screen.getByText("Sent today: 3 of 200.")).toBeInTheDocument();
  });
  it("a refusal is said in words, with the way to Security for the second factor; nothing says Saved", async () => {
    const s = vi.fn(async () => ({ ok: false as const, error: "mfa" as const }));
    render(<AwayReply words={words} initial={STATE} canEdit save={s} securityHref="/app/security" />);
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("two-step code");
    expect(screen.getByRole("link", { name: "Open Security" })).toHaveAttribute("href", "/app/security");
    expect(screen.queryByText("Saved.")).toBeNull();
  });
  it("anyone but the Owner can read it but not change it", () => {
    render(<AwayReply words={words} initial={STATE} canEdit={false} save={save()} securityHref="/s" />);
    expect(screen.getByRole("checkbox")).toBeDisabled();
    expect(screen.getByLabelText("Message in English")).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Save" })).toBeNull();
    expect(screen.getByText("Only the Owner can turn this on or off.")).toBeInTheDocument();
  });
});
