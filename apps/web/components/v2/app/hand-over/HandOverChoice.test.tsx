import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import type { HandOver } from "@/lib/api/hand-over";

import { HandOverChoice, isMobile, type SaveHandOver } from "./HandOverChoice";

const W = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("sg.")));
const OFF: HandOver = { available: true, enabled: false, phone: null, days: [1, 2, 3, 4, 5, 6], from: 600, to: 1140 };
afterEach(cleanup);
const draw = (initial: HandOver = OFF, save: SaveHandOver = vi.fn(), canEdit = true) => render(<HandOverChoice words={W} lang="en" initial={initial} canEdit={canEdit} save={save} />);
const sure = () => act(async () => void fireEvent.click(screen.getByRole("button", { name: "Yes, save" })));
const press = () => act(async () => void fireEvent.click(screen.getByRole("button", { name: "Save" })));
const pick = (name: RegExp) => fireEvent.click(screen.getByRole("radio", { name }));

describe("When a caller asks for a person", () => {
  it("calling back is the usual; the number, days and hours appear only with 'Connect them to my phone', with the honest line", () => {
    draw();
    expect(screen.getByRole("radio", { name: /We call them back/ })).toBeChecked();
    expect(screen.queryByLabelText("Your mobile number")).toBeNull();
    pick(/Connect them to my phone/);
    expect(screen.getByLabelText("Your mobile number")).toHaveValue("");
    expect(screen.getAllByRole("checkbox").map((c) => (c as HTMLInputElement).checked)).toEqual([true, true, true, true, true, true, false]);
    expect(screen.getByLabelText("From")).toHaveValue("600");
    expect(screen.getByLabelText("Until")).toHaveValue("1140");
    expect(screen.getByText(/We cannot see whether somebody picked up/)).toBeInTheDocument();
  });
  it("nothing is sent without a mobile number, a day and an end after the start, and it says which", async () => {
    const save = vi.fn();
    draw(OFF, save);
    pick(/Connect them/);
    await press();
    expect(screen.getByRole("alert")).toHaveTextContent("Indian mobile number with ten digits");
    fireEvent.change(screen.getByLabelText("Your mobile number"), { target: { value: "90000 00011" } });
    for (const box of screen.getAllByRole("checkbox").slice(0, 6)) fireEvent.click(box);
    await press();
    expect(screen.getByRole("alert")).toHaveTextContent("at least one day");
    fireEvent.click(screen.getAllByRole("checkbox")[6]);
    fireEvent.change(screen.getByLabelText("From"), { target: { value: "1200" } });
    await press();
    expect(screen.getByRole("alert")).toHaveTextContent("The end must be after the start");
    expect(save).not.toHaveBeenCalled();
  });
  it("one press saves everything and says what is now in force", async () => {
    const save = vi.fn<SaveHandOver>(async (v) => ({ ok: true, setting: { ...v, available: true, phone: "+919000000011" } }));
    draw(OFF, save);
    pick(/Connect them/);
    fireEvent.change(screen.getByLabelText("Your mobile number"), { target: { value: "90000 00011" } });
    await press();
    expect(save).not.toHaveBeenCalled();
    await sure();
    expect(save).toHaveBeenCalledExactlyOnceWith({ enabled: true, phone: "90000 00011", days: [1, 2, 3, 4, 5, 6], from: 600, to: 1140 });
    expect(screen.getByRole("status")).toHaveTextContent("we try to connect callers to your phone");
    expect(screen.getByLabelText("Your mobile number")).toHaveValue("+919000000011");
  });
  it("a new number is shown once more before it is saved; changing it, or other hours for the same number, does not ask twice", async () => {
    const save = vi.fn<SaveHandOver>(async (v) => ({ ok: true, setting: { ...v, available: true, phone: "+919000000012" } }));
    draw({ ...OFF, enabled: true, phone: "+919000000011" }, save);
    const box = () => screen.getByLabelText("Your mobile number");
    fireEvent.change(box(), { target: { value: "0 90000-00013" } });
    await press();
    expect(screen.getByText("+91 90000 00013")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Yes, save" })).toHaveFocus();
    expect(screen.queryByRole("button", { name: "Save" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Change the number" }));
    expect(box()).toHaveFocus();
    expect(screen.queryByText("+91 90000 00013")).toBeNull();
    await press();
    fireEvent.change(box(), { target: { value: "9000000012" } });
    expect(screen.queryByRole("button", { name: "Yes, save" })).toBeNull();
    await press();
    expect(screen.getByText("+91 90000 00012")).toBeInTheDocument();
    expect(save).not.toHaveBeenCalled();
    await sure();
    expect(save).toHaveBeenCalledTimes(1);
    fireEvent.change(screen.getByLabelText("From"), { target: { value: "660" } });
    await press();
    expect(save).toHaveBeenCalledTimes(2);
    pick(/We call them back/);
    await press();
    expect(save).toHaveBeenCalledTimes(3);
  });
  it("says that the phone may not forward its calls to the assistant", () => {
    draw({ ...OFF, enabled: true, phone: "+919000000011" });
    expect(screen.getByLabelText("Your mobile number")).toHaveAccessibleDescription(/Do not use a phone that forwards its calls to your assistant/);
  });
  it("turning it off works with a half-typed number, which is not saved", async () => {
    const save = vi.fn<SaveHandOver>(async (v) => ({ ok: true, setting: { ...v, available: true } }));
    draw({ ...OFF, enabled: true, phone: "+919000000011" }, save);
    fireEvent.change(screen.getByLabelText("Your mobile number"), { target: { value: "90" } });
    pick(/We call them back/);
    await press();
    expect(save).toHaveBeenCalledWith({ enabled: false, phone: null, days: OFF.days, from: 600, to: 1140 });
    expect(screen.getByRole("status")).toHaveTextContent("are called back");
  });
  it("the assistant's own number, and a lost answer, each have their sentence", async () => {
    const save = vi.fn<SaveHandOver>(async () => ({ ok: false, error: "own_line" }));
    draw({ ...OFF, enabled: true, phone: "+919000000011" }, save);
    await press();
    expect(screen.getByRole("alert")).toHaveTextContent("Your assistant answers this number");
    save.mockResolvedValueOnce({ ok: false, error: "not_possible" });
    await press();
    expect(screen.getByRole("alert")).toHaveTextContent("Callers cannot be connected to this number. Give your own mobile number.");
    save.mockRejectedValueOnce(new Error("lost"));
    await press();
    expect(screen.getByRole("alert")).toHaveTextContent("Pressing Save again is safe");
  });
  it("an Admin reads it and cannot save", () => {
    draw({ ...OFF, enabled: true, phone: "+919000000011" }, vi.fn(), false);
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.getByLabelText("Your mobile number")).toBeDisabled();
    expect(screen.getByText("Only the Owner can change this.")).toBeInTheDocument();
  });
  it("knows an Indian mobile number as people write it", () => {
    for (const ok of ["9000000011", "+91 90000 00011", "09000000011", "91-90000-00011"]) expect(isMobile(ok), ok).toBe(true);
    for (const no of ["", "12345", "04045903172", "+491701234567", "5000000011"]) expect(isMobile(no), no).toBe(false);
  });
});
