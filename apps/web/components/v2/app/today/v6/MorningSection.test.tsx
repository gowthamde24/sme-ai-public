import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { wordsFor } from "@/i18n/app-words";
import { parseMorning } from "@/lib/today-morning/types";

import { MorningSection, clockOf } from "./MorningSection";

afterEach(cleanup);
const W = wordsFor("en", ["tm."], []);
const BASE = "/app/tenants/t1";
const morning = (over: Record<string, unknown> = {}) => parseMorning({ status: { blockers: [] }, numbers: { calls_answered: { today: 4, yesterday: 6 }, calls_missed: { today: 0, yesterday: 1 }, new_enquiries: { today: 2, yesterday: 0 }, visits_booked: { today: 1, yesterday: 1 }, whatsapp_sent: { today: 0, yesterday: 0 }, whatsapp_waiting: 0 }, coming_up: [], heads_up: [], credits: { balance: 120 }, ...over })!;
const draw = (m = morning(), lang = "en") => render(<MorningSection morning={m} words={W} base={BASE} lang={lang} />);

describe("Today, the morning part", () => {
  it("number tiles with yesterday beside each; the WhatsApp tile only when it has something to say", () => {
    draw();
    const tiles = [...document.querySelectorAll("[data-number]")].map((e) => [e.getAttribute("data-number"), e.textContent]);
    expect(tiles).toEqual([["calls_answered", "4Calls answeredYesterday 6"], ["calls_missed", "0Calls missedYesterday 1"], ["new_enquiries", "2New enquiriesYesterday 0"], ["visits_booked", "1Visits bookedYesterday 1"]]);
    cleanup();
    draw(morning({ numbers: { calls_answered: { today: 1, yesterday: 0 }, whatsapp_sent: { today: 3, yesterday: 0 }, whatsapp_waiting: 2 } }));
    expect(document.querySelector('[data-number="whatsapp_sent"]')).toHaveTextContent("3WhatsApp sent");
    expect(screen.getByText("2 WhatsApp messages are waiting for your OK.")).toBeInTheDocument();
  });
  it("coming up: the kind, who and the time in India time; nothing booked says what will show up", () => {
    draw(morning({ coming_up: [{ at: "2026-12-09T10:30:00+05:30", kind: "visit", who: "Ramesh K" }, { at: "2026-12-09T15:00:00+05:30", kind: "callback", who: null }] }));
    const rows = [...document.querySelectorAll("[data-coming]")].map((e) => e.textContent);
    expect(rows).toEqual(["Visit · Ramesh K10:30 am", "Call back3:00 pm"]);
    cleanup();
    draw();
    expect(screen.getByText(/Nothing is booked for the rest of today/)).toBeInTheDocument();
    expect(clockOf("2026-12-09T04:30:00Z", "en")).toBe("10:00 am");
  });
  it("what is in the way, each with the button that fixes it; a blocker only Stack19 can end has no button; credits with Add credits", () => {
    draw(morning({ status: { blockers: [{ key: "needs_phone_number", ref: "phone_numbers" }, { key: "sending_stopped", ref: null }, { key: "no_team_member", ref: "ai_team" }] }, heads_up: [{ kind: "credits_low" }, { kind: "quiet_hours" }] }));
    const notes = within(document.querySelector('[data-part="morning-notes"]') as HTMLElement);
    expect(notes.getByRole("link", { name: "Open Phone numbers" })).toHaveAttribute("href", `${BASE}/phone-number`);
    expect(notes.getByRole("link", { name: "Open AI Team" })).toHaveAttribute("href", `${BASE}/ai-team`);
    expect(notes.getByText("Sending messages is switched off by Stack19 for now.").closest("li")?.querySelector("a")).toBeNull();
    expect(notes.getByRole("link", { name: "Add credits" })).toHaveAttribute("href", `${BASE}/billing`);
    expect(notes.getByText(/quiet hours/).closest("li")?.querySelector("a")).toBeNull();
    expect(document.querySelector('[data-part="morning-credits"]')).toHaveTextContent("120 credits left");
  });
  it("nothing to say draws nothing at all", () => {
    const { container } = draw(parseMorning({ status: {}, numbers: {}, coming_up: [], heads_up: [], credits: null })!);
    expect(container.querySelector('[data-part="morning"]')).toBeNull(); // an API with nothing to say (no numbers, nothing coming, no credits) leaves the page as it was
  });
});
