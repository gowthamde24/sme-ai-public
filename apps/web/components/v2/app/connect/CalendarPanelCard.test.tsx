import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import { sampleData } from "@/lib/commerce-notify/sample";

import type { CommerceActions } from "../connectors-commerce/actions";
import { CalendarPanelCard } from "./CalendarPanelCard";

describe("Calendly / Cal.com in the side panel", () => {
  it("shows the calendar's own card already open (its lazy chunk arrives a moment after)", async () => {
    const calendar = sampleData().calendars!.items.find((c) => c.kind === "calendly")!;
    const actions = new Proxy({}, { get: () => vi.fn() }) as unknown as CommerceActions;
    render(<CalendarPanelCard calendar={calendar} words={appDict("en") as Record<string, string>} actions={actions} />);
    expect(await screen.findByRole("heading", { name: /Calendly/ })).toBeInTheDocument();
    expect(document.querySelector("[aria-expanded='false']")).toBeNull();
  });
});
