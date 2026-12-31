import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";

import { AssignPicker, type Assign } from "./AssignPicker";

const W = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("asg.")));
const EMPS = [{ id: "e1", name: "Anu", roleTitle: "Collections" }, { id: "e2", name: "Bala", roleTitle: null }];
afterEach(cleanup);
const draw = (assign: Assign, current?: string | null) => render(<AssignPicker words={W} employees={EMPS} assign={assign} current={current} />);
const choose = (v: string) => fireEvent.change(screen.getByLabelText("AI employee"), { target: { value: v } });
const press = () => act(async () => void fireEvent.click(screen.getByRole("button", { name: "Save" })));

describe("Who does it", () => {
  it("nothing is preselected, Save is off until a choice, and it says the page does not show who has it now", () => {
    draw(vi.fn());
    expect(screen.getByLabelText("AI employee")).toHaveValue("");
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    expect(screen.getByText(/does not show who does it now/)).toBeInTheDocument();
    expect(screen.getAllByRole("option").map((o) => o.textContent)).toEqual(["Choose", "The main assistant", "Anu · Collections", "Bala"]);
  });
  it("saving an employee sends its id once and says who will do it", async () => {
    const assign = vi.fn(async () => ({ ok: true as const, employeeId: "e1" }));
    draw(assign);
    choose("e1");
    await press();
    expect(assign).toHaveBeenCalledTimes(1);
    expect(assign).toHaveBeenCalledWith("e1");
    expect(screen.getByRole("status")).toHaveTextContent("Saved. Anu will do this.");
  });
  it("choosing the main assistant sends null (the default does it)", async () => {
    const assign = vi.fn(async () => ({ ok: true as const, employeeId: null }));
    draw(assign);
    choose("main");
    await press();
    expect(assign).toHaveBeenCalledWith(null);
    expect(screen.getByRole("status")).toHaveTextContent("Saved. The main assistant will do this.");
  });
  it("a refusal has its own sentence; a failure or a thrown error says it may not be saved and that pressing again is safe", async () => {
    const assign = vi.fn<Assign>(async () => ({ ok: false, error: "not_found" }));
    draw(assign);
    choose("e2");
    await press();
    expect(screen.getByRole("alert")).toHaveTextContent("This is finished, or that AI employee is not there any more.");
    assign.mockResolvedValueOnce({ ok: false, error: "unconfirmed" });
    await press();
    expect(screen.getByRole("alert")).toHaveTextContent("We could not confirm it was saved. Pressing Save again is safe");
    assign.mockResolvedValueOnce({ ok: false, error: "mfa_required" });
    await press();
    expect(screen.getByRole("alert")).toHaveTextContent("Nothing was changed. Enter your authenticator code first"); // (the real words of the picker: it was refused BEFORE anything was saved)
    expect(screen.getByRole("alert").textContent).not.toMatch(/could not confirm/i);
    assign.mockRejectedValueOnce(new Error("lost"));
    await press();
    expect(screen.getByRole("alert")).toHaveTextContent("We could not confirm it was saved.");
    expect(screen.getByRole("alert").textContent).not.toMatch(/nothing was changed/i);
    assign.mockResolvedValueOnce({ ok: true, employeeId: "e2" });
    await press();
    expect(screen.queryByRole("alert")).toBeNull();
  });
  it("when the page knows who has it, it says so and preselects it (an employee, or null = the main assistant)", () => {
    const first = draw(vi.fn(), "e2");
    expect(screen.getByLabelText("AI employee")).toHaveValue("e2");
    expect(screen.getByText("Now: Bala.")).toBeInTheDocument();
    expect(screen.queryByText(/does not show who does it now/)).toBeNull();
    first.unmount();
    draw(vi.fn(), null);
    expect(screen.getByLabelText("AI employee")).toHaveValue("main");
    expect(screen.getByText("Now: The main assistant.")).toBeInTheDocument();
  });
  it("an employee that is not in the list (paused or removed) is said as such, and nothing is preselected", () => {
    draw(vi.fn(), "gone-id");
    expect(screen.getByLabelText("AI employee")).toHaveValue("");
    expect(screen.getByText(/paused or removed/)).toBeInTheDocument();
  });
  it("after a save the Now line follows the choice", async () => {
    draw(vi.fn(async () => ({ ok: true as const, employeeId: "e1" })), null);
    choose("e1");
    await press();
    expect(screen.getByText("Now: Anu.")).toBeInTheDocument();
  });
});
