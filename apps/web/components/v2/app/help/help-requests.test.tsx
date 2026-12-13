import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), refresh: vi.fn() }) }));

import { appT } from "@/i18n/app";

import { HelpIndex } from "./HelpScreens";
import { HelpRequestList, HelpThread } from "./HelpRequests";

afterEach(cleanup);
const t = appT("en");
const base = "/app/tenants/t1";
const item = { id: "11111111-1111-4111-8111-111111111111", topic: "billing" as const, state: "answered" as const, createdAt: "2026-12-12T10:00:00Z", lastMessageAt: "2026-12-12T11:00:00Z" };

describe("Get help screens (docs/contracts/help-tickets.md)", () => {
  it("the help page offers 'Ask us a question' only when the page says so", () => {
    render(<HelpIndex t={t} base={base} lang="en" />);
    expect(document.querySelector('[data-part="help-ask"]')).toBeNull();
    cleanup();
    render(<HelpIndex t={t} base={base} lang="en" ask />);
    expect(screen.getByRole("link", { name: /Ask us a question/ })).toHaveAttribute("href", `${base}/help/requests`);
  });
  it("lists the questions with their topic and state, and has a form for a new one (topics from the contract)", () => {
    render(<HelpRequestList items={[item]} t={t} lang="en" base={base} action={vi.fn()} />);
    expect(screen.getByRole("link", { name: /Billing/ })).toHaveAttribute("href", `${base}/help/requests/${item.id}`);
    expect(screen.getByText("Answered")).toBeInTheDocument();
    expect(screen.getAllByRole("option").map((o) => o.textContent)).toEqual(["Calls", "WhatsApp messages", "Billing", "Setting up", "Something else"]);
    expect(screen.getByText("Up to 1,000 characters. Please do not write card, PAN or Aadhaar numbers.")).toBeInTheDocument();
    // works while a workspace is read-only: the send button does not carry the read-only mark
    expect(screen.getByRole("button", { name: "Send" }).className).not.toContain("write-ctl");
  });
  it("one question: the shop's words are 'You', ours are the team's; 'Write again' unless it is closed", () => {
    const messages = [{ id: "m1", from: "shop" as const, body: "Why was I charged twice?", at: item.createdAt }, { id: "m2", from: "stack19" as const, body: "Refunded today.", at: item.lastMessageAt }];
    render(<HelpThread ticket={{ ...item, messages }} t={t} lang="en" base={base} action={vi.fn()} />);
    expect(document.querySelector('[data-from="shop"]')).toHaveTextContent("You");
    expect(document.querySelector('[data-from="stack19"]')).toHaveTextContent("Stack19 team");
    expect(screen.getByRole("heading", { name: "Write again" })).toBeInTheDocument();
    cleanup();
    render(<HelpThread ticket={{ ...item, state: "closed", messages }} t={t} lang="en" base={base} action={vi.fn()} />);
    expect(screen.queryByRole("heading", { name: "Write again" })).toBeNull();
    expect(document.querySelector('[data-part="help-closed"]')).toHaveTextContent("This question is closed.");
  });
});
