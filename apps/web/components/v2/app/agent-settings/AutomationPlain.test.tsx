import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { schedulerSettings } from "@/lib/api/scheduler-fixtures";
import { appDict } from "@/i18n/app";

import { AutomationSimple } from "./AutomationSimple";
import { WORDS } from "./agent-test-kit";

afterEach(cleanup);
const words = { ...WORDS, ...Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("auto.f.") || k.startsWith("set.f."))) };
const OUT = { platform_switch_on: true, auto_send_enabled: false, per_customer_daily_limit: 3, quiet_hours_start: 21, quiet_hours_end: 9 };
const saveSending = vi.fn(async () => ({ ok: true as const, message: "Limits stored." }));
const draw = (limit: number | null = 3) =>
  render(<AutomationSimple plain words={words} settings={{ ...OUT, per_customer_daily_limit: limit }} reminders={schedulerSettings()} actions={{ saveSending, saveQuietHours: vi.fn(), saveReminders: vi.fn() } as never} />);

describe("Settings > Limits without sentences (SETTINGS_OPEN)", () => {
  it("each choice is a labelled field; no sentence, no What-it-will-do label", () => {
    draw();
    expect(screen.getByLabelText("Most messages to one customer a day")).toBeInTheDocument();
    expect(screen.getByLabelText("Quiet from (India time)")).toBeInTheDocument();
    expect(screen.getByLabelText("Quiet until (India time)")).toBeInTheDocument();
    expect(screen.getByLabelText("Evening reminder to visitors")).toBeInTheDocument();
    expect(screen.queryByText(/At most/)).toBeNull();
    expect(screen.queryByText("What it will do:")).toBeNull();
  });
  it("Save wakes on a change, says 'You have unsaved changes.' and sends through the same action, then 'Saved.'", async () => {
    draw();
    const save = screen.getByRole("button", { name: "Save" });
    expect(save).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Most messages to one customer a day"), { target: { value: "5" } });
    expect(screen.getByText("You have unsaved changes.")).toBeInTheDocument();
    await act(async () => fireEvent.click(save));
    expect(saveSending).toHaveBeenCalledWith({ auto_send_enabled: false, per_customer_daily_limit: 5 });
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
  });

  const field = () => screen.getByLabelText<HTMLSelectElement>("Most messages to one customer a day");
  const shown = () => field().selectedOptions[0].textContent;
  const pick = (value: string) => fireEvent.change(field(), { target: { value } });
  const press = () => act(async () => fireEvent.click(screen.getByRole("button", { name: "Save" })));
  it.each([[37, "37"], [100000, "1,00,000"], [10, "10 (Recommended)"], [null, "No limit"]])("a saved %j shows as it is", (saved, words_) => {
    draw(saved);
    expect(shown()).toBe(words_);
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
  });
  it("No limit is saved as null, and a number can be chosen again afterwards", async () => {
    saveSending.mockClear();
    draw();
    pick("none");
    await press();
    expect(saveSending).toHaveBeenLastCalledWith({ auto_send_enabled: false, per_customer_daily_limit: null });
    pick("20");
    await press();
    expect(saveSending).toHaveBeenLastCalledWith({ auto_send_enabled: false, per_customer_daily_limit: 20 });
  });
  it("Own number opens a field; only a whole number from 1 can be saved, and it then stands in the list", async () => {
    saveSending.mockClear();
    draw(null);
    pick("own");
    const box = screen.getByLabelText("How many messages a day");
    expect(box).toHaveValue("");
    for (const bad of ["", "0", "2.5", "-4", "many"]) {
      fireEvent.change(box, { target: { value: bad } });
      expect(screen.getByText("Write a whole number, 1 or more.")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    }
    fireEvent.change(box, { target: { value: "75" } });
    await press();
    expect(saveSending).toHaveBeenCalledTimes(1);
    expect(saveSending).toHaveBeenCalledWith({ auto_send_enabled: false, per_customer_daily_limit: 75 });
    expect(screen.queryByLabelText("How many messages a day")).toBeNull();
    expect(shown()).toBe("75");
  });
  it("in a sentence, no limit reads as a sentence too", () => {
    render(<AutomationSimple words={words} settings={{ ...OUT, per_customer_daily_limit: null }} reminders={schedulerSettings()} actions={{ saveSending, saveQuietHours: vi.fn(), saveReminders: vi.fn() } as never} />);
    expect(screen.getByLabelText("… on messages to one customer a day")).toHaveValue("none");
  });
});
