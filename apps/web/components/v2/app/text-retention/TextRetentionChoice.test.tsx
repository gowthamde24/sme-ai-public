import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import type { TextRetention } from "@/lib/api/text-retention";

import { type SaveRetention, TextRetentionChoice } from "./TextRetentionChoice";

const W = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("sg.")));
const R = (days: TextRetention["days"]): TextRetention => ({ days, options: [30, 90, 180, 365] });
afterEach(cleanup);
const draw = (initial: TextRetention, save: SaveRetention = vi.fn(), canEdit = true) => render(<TextRetentionChoice words={W} initial={initial} canEdit={canEdit} save={save} />);
const radios = () => screen.getAllByRole("radio") as HTMLInputElement[];
const saveBtn = () => screen.getByRole("button", { name: /^Save/ });
const press = () => act(async () => void fireEvent.click(saveBtn()));

describe("How long call text is kept", () => {
  it("C1's honest line, five choices (keep, then 30, 90, 180, 365 days), the current one ticked, Save off until something changes", () => {
    draw(R(null));
    expect(screen.getByText(/Words said on calls are kept until you delete your workspace, unless you choose to delete them after 30, 90, 180 or 365 days\. Summaries and notes are not deleted\./)).toBeInTheDocument();
    expect(radios().map((r) => r.closest("label")?.textContent?.split(/(?=The usual)/)[0].trim())).toEqual(["Keep until I delete my workspace", "Delete after 30 days", "Delete after 90 days", "Delete after 180 days", "Delete after 365 days"]);
    expect(radios().map((r) => r.checked)).toEqual([true, false, false, false, false]);
    expect(saveBtn()).toBeDisabled();
    expect(screen.queryByRole("note")).toBeNull();
    expect(screen.queryByText("Recommended")).toBeNull(); // a shorter time is the owner's own call: no mark
    expect(screen.getByText("Only the words are deleted. The call, its summary, the answers it captured, the result, the length and the cost stay.")).toBeInTheDocument();
  });
  it("a current limit is ticked", () => {
    draw(R(180));
    expect(radios().map((r) => r.checked)).toEqual([false, false, false, true, false]);
  });
  it("a shorter time than now warns BEFORE the press (deleted within the hour, cannot be brought back) and the button says it deletes", () => {
    draw(R(null));
    fireEvent.click(radios()[2]);
    expect(screen.getByRole("note")).toHaveTextContent("Call text older than 90 days is deleted within the hour. It cannot be brought back");
    expect(screen.getByRole("button", { name: "Save and delete older call text" })).not.toBeDisabled();
  });
  it("a longer time or 'keep' does not warn: nothing more is deleted", () => {
    draw(R(30));
    fireEvent.click(radios()[3]);
    expect(screen.queryByRole("note")).toBeNull();
    fireEvent.click(radios()[0]);
    expect(screen.queryByRole("note")).toBeNull();
    expect(screen.getByRole("button", { name: "Save" })).not.toBeDisabled();
  });
  it("one press sends the chosen days once (null for keep) and says which choice is now in force", async () => {
    const save = vi.fn(async () => ({ ok: true as const, retention: R(90) }));
    draw(R(null), save);
    fireEvent.click(radios()[2]);
    await press();
    expect(save).toHaveBeenCalledTimes(1);
    expect(save).toHaveBeenCalledWith(90);
    expect(screen.getByRole("status")).toHaveTextContent("Saved. After 90 days.");
    save.mockResolvedValueOnce({ ok: true, retention: R(null) });
    fireEvent.click(radios()[0]);
    await press();
    expect(save).toHaveBeenLastCalledWith(null);
    expect(screen.getByRole("status")).toHaveTextContent("Saved. Until you delete your workspace.");
  });
  it("a failure has its own sentence; one that may have saved says pressing again is safe and never 'nothing was changed'", async () => {
    const save = vi.fn<SaveRetention>(async () => ({ ok: false, error: "mfa" }));
    draw(R(null), save);
    fireEvent.click(radios()[1]);
    await press();
    expect(screen.getByRole("alert")).toHaveTextContent("two-step code");
    save.mockResolvedValueOnce({ ok: false, error: "unconfirmed" });
    await press();
    expect(screen.getByRole("alert")).toHaveTextContent("Pressing Save again is safe");
    expect(screen.getByRole("alert").textContent).not.toMatch(/nothing was changed/i);
    save.mockRejectedValueOnce(new Error("lost"));
    await press();
    expect(screen.getByRole("alert")).toHaveTextContent("We could not confirm it was saved");
  });
  it("only the Owner can save: for anybody else the choices are read-only and there is no Save, only the sentence", () => {
    draw(R(90), vi.fn(), false);
    expect(radios().every((r) => r.disabled)).toBe(true);
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.getByText("Only the Owner can change this.")).toBeInTheDocument();
  });
});
