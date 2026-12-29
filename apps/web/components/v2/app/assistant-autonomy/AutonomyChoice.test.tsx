import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import type { Autonomy } from "@/lib/api/autonomy";

import { AutonomyChoice, type SaveAutonomy } from "./AutonomyChoice";

const W = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("sg.")));
const A = (level: Autonomy["level"], over: Partial<Autonomy> = {}): Autonomy => ({ level, autoReply: level !== "ask_all" && level !== "custom", bookVisits: level === "routine_and_visits" || level === "custom", saved: true, ...over });
afterEach(cleanup);
const draw = (initial: Autonomy, save: SaveAutonomy = vi.fn(), canEdit = true) => render(<AutonomyChoice words={W} initial={initial} canEdit={canEdit} save={save} rulesHref="/rules" setupHref="/setup" />);
const press = () => act(async () => void fireEvent.click(screen.getByRole("button", { name: "Save" })));
const radios = () => screen.getAllByRole("radio");

describe("What it may do on its own: three choices and ONE Save", () => {
  it("the three choices in the planner's words and order, the usual one marked Recommended, the current one ticked, Save off until something changes", () => {
    draw(A("routine"));
    expect(radios().map((r) => r.closest("label")?.textContent?.replace(/Recommended/, "").split(/(?<=[a-z])(?=It |Nothing)/)[0].trim())).toEqual(["Answer routine questions", "Ask me about everything", "Answer, and book visits by itself"]);
    expect(screen.getByText("Recommended")).toBeInTheDocument();
    expect(radios().map((r) => (r as HTMLInputElement).checked)).toEqual([true, false, false]);
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    expect(screen.getByText("Nothing goes out without your OK.")).toBeInTheDocument();
    expect(screen.getByText("It also books visits, on calls and on WhatsApp; a last price, a discount, promises and complaints still wait for you.")).toBeInTheDocument();
  });
  it("one press sends the chosen level once and says which choice is now in force", async () => {
    const save = vi.fn(async () => ({ ok: true as const, autonomy: A("routine_and_visits") }));
    draw(A("routine"), save);
    fireEvent.click(radios()[2]);
    expect(screen.getByRole("button", { name: "Save" })).not.toBeDisabled();
    await press();
    expect(save).toHaveBeenCalledTimes(1);
    expect(save).toHaveBeenCalledWith("routine_and_visits");
    expect(screen.getByRole("status")).toHaveTextContent("Saved. Answer, and book visits by itself.");
  });
  it("custom (replies off, visits booked): said as it is, NO choice ticked, never 'nothing goes out without your OK' as the state; Save needs a pick", () => {
    draw(A("custom", { autoReply: false, bookVisits: true }));
    expect(radios().every((r) => !(r as HTMLInputElement).checked)).toBe(true);
    const note = document.querySelector('[data-part="autonomy-custom"]') as HTMLElement;
    expect(note).toHaveTextContent("A mix of your own.");
    expect(note).toHaveTextContent("It asks you before replying on WhatsApp, but books visits on calls by itself.");
    expect(note).toHaveTextContent("Pick one of the three to change it.");
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
  });
  it("each failure has its own plain sentence; an unconfirmed one says it may have been saved and that pressing again is safe", async () => {
    const save = vi.fn<SaveAutonomy>(async () => ({ ok: false, error: "mfa" }));
    draw(A("routine"), save);
    fireEvent.click(radios()[1]);
    await press();
    expect(screen.getByRole("alert")).toHaveTextContent("Saving this needs your two-step code first");
    save.mockResolvedValueOnce({ ok: false, error: "not_saved" });
    await press();
    expect(screen.getByRole("alert")).toHaveTextContent("have not been saved yet, so nothing was changed");
    expect(screen.getByRole("link", { name: "Set up my assistant" })).toHaveAttribute("href", "/setup"); // the dead end has a way out (9 Dec 2026)
    save.mockResolvedValueOnce({ ok: false, error: "unconfirmed" });
    await press();
    expect(screen.getByRole("alert")).toHaveTextContent("We could not confirm it was saved. Pressing Save again is safe");
    expect(screen.getByRole("alert").textContent).not.toMatch(/nothing was changed/i);
    save.mockRejectedValueOnce(new Error("lost"));
    await press();
    expect(screen.getByRole("alert")).toHaveTextContent("We could not confirm it was saved.");
  });
  it("only the Owner changes it: for anybody else the choices are read-only and there is no Save", () => {
    draw(A("ask_all"), vi.fn(), false);
    expect(radios().every((r) => (r as HTMLInputElement).disabled)).toBe(true);
    expect(screen.queryByRole("button", { name: "Save" })).toBeNull();
    expect(screen.getByText("Only the Owner can change this.")).toBeInTheDocument();
  });
});
