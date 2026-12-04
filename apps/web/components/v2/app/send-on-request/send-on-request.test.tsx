// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import { parseSendLog, parseSendSettings, sendPatchBody } from "@/lib/api/send-on-request";
import { SAMPLE_SEND_LOG, SAMPLE_SEND_SETTINGS } from "@/lib/send-on-request-sample";

import { makeT } from "../words";
import { SendLogList } from "./SendLogList";
import { SendSettingsForm } from "./SendSettingsForm";

afterEach(cleanup);
const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("so.")));
const settings = { ...SAMPLE_SEND_SETTINGS, types: { photos: false, catalogue: false, booking_details: false, quote: false } };
const wire = { types: { photos: { on: true } }, daily_limit_per_customer: 5, sending: { connected: false, reason: "sending_off" } };

describe("send on request: the API's answers (send-on-request.md)", () => {
  it("a type the answer does not name reads off; connected has no reason; a change is only what changed", () => {
    expect(parseSendSettings(wire)).toEqual({ types: { photos: true, catalogue: false, booking_details: false, quote: false }, dailyLimit: 5, sending: { connected: false, reason: "sending_off" } });
    expect(parseSendSettings({ ...wire, sending: { connected: true, reason: null } }).sending.reason).toBeNull();
    expect(sendPatchBody({ types: { quote: true } })).toEqual({ types: { quote: { on: true } } });
    expect(sendPatchBody({ dailyLimit: 3 })).toEqual({ daily_limit_per_customer: 3 });
    for (const bad of [{}, { dailyLimit: 0 }, { dailyLimit: 21 }, { types: { money: true } as never }]) expect(() => sendPatchBody(bad)).toThrow();
  });
  it("the log keeps going past one bad row, and a reason it does not know is not guessed", () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    const row = { id: "11111111-1111-4111-8111-111111111111", at: "2026-12-01T05:00:00Z", lead_id: "11111111-1111-4111-8111-111111111111", name: null, type: "quote", what: [], outcome: "not_sent", reason: "new_reason" };
    expect(parseSendLog({ items: [row, { id: "x" }], next_cursor: null }).items.map((r) => r.reason)).toEqual([null]);
  });
});

describe("the switches", () => {
  it("one tick and one plain line for each of the four; the screen shows what the API answered", async () => {
    const save = vi.fn(async () => ({ ok: true as const, data: { ...settings, types: { ...settings.types, quote: true } } }));
    render(<SendSettingsForm words={words} initial={settings} canChange save={save} />);
    expect(screen.getAllByRole("checkbox")).toHaveLength(4);
    expect(screen.getByText(/Made only from your saved prices/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("checkbox", { name: /A quote/ }));
    expect(save).toHaveBeenCalledWith({ types: { quote: true } });
    expect(await screen.findByRole("status")).toHaveTextContent("Saved.");
    expect(screen.getByRole("checkbox", { name: /A quote/ })).toBeChecked();
    expect(document.body.textContent).not.toMatch(/\bso\.[a-z_.]+/);
  });
  it("a refusal leaves the tick as it was and says why; without the Owner nothing can be changed", async () => {
    render(<SendSettingsForm words={words} initial={settings} canChange save={async () => ({ ok: false, error: "mfa" })} />);
    fireEvent.click(screen.getByRole("checkbox", { name: /Photos/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("authenticator code first");
    expect(screen.getByRole("checkbox", { name: /Photos/ })).not.toBeChecked();
    cleanup();
    render(<SendSettingsForm words={words} initial={settings} canChange={false} />);
    for (const c of screen.getAllByRole("checkbox")) expect(c).toBeDisabled();
    expect(screen.getByRole("combobox")).toBeDisabled();
    expect(screen.getByText("Only the Owner can change these.")).toBeInTheDocument();
  });
});

describe("what was asked for", () => {
  it("who, what, what happened and why; only a held one offers the draft", () => {
    render(<SendLogList log={SAMPLE_SEND_LOG} base="/app/tenants/T" lang="en" t={makeT(words)} cursor={null} path="/p" />);
    const rows = screen.getAllByRole("listitem");
    expect(rows[0]).toHaveTextContent(/Sample Person A.*Photos: Sample maroon saree.*Not sent.*WhatsApp sending is not connected/);
    expect(within(rows[0]).queryByRole("link", { name: "Open the draft in Chats" })).toBeNull();
    expect(rows[1]).toHaveTextContent(/No name yet.*A quote.*Asked you.*It is about money/);
    expect(within(rows[1]).getByRole("link", { name: "Open the draft in Chats" })).toHaveAttribute("href", "/app/tenants/T/chats/00000000-0000-4000-8000-000000000012");
  });
});
