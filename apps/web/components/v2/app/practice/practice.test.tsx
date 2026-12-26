import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { startMessage } from "@/lib/browser-voice/protocol";
import { firstEmployee, sentEmployee } from "@/lib/employees/practice-types";

import { PracticeSetup } from "./PracticeSetup";

afterEach(cleanup);
const MAIN = "11111111-1111-4111-8111-111111111111";
const PRIYA = "22222222-2222-4222-8222-222222222222";
const TWO = [{ id: PRIYA, name: "Priya", isDefault: false }, { id: MAIN, name: "Assistant", isDefault: true }];

describe("above a practice call", () => {
  it("always says that nothing is saved; the choice of employee only when there is more than one", () => {
    render(<PracticeSetup value={null} onChange={() => undefined} employees={[TWO[1]]} />);
    expect(screen.getByText("Practice: nothing is saved")).toBeInTheDocument();
    expect(screen.queryByRole("combobox")).toBeNull();
  });
  it("offers them by name, the main assistant first chosen and said to be it", () => {
    const onChange = vi.fn();
    render(<PracticeSetup value={firstEmployee(TWO)} onChange={onChange} employees={TWO} />);
    const box = screen.getByRole("combobox", { name: "Which AI employee answers" });
    expect(box).toHaveValue(MAIN);
    expect(screen.getByRole("option", { name: "Assistant (main assistant)" })).toBeInTheDocument();
    act(() => void fireEvent.change(box, { target: { value: PRIYA } }));
    expect(onChange).toHaveBeenCalledWith(PRIYA);
  });
});

describe("which id is sent", () => {
  it("none for the main assistant (an API from before the field still takes the call), the chosen one otherwise", () => {
    expect(sentEmployee(TWO, MAIN)).toBeNull();
    expect(sentEmployee(TWO, PRIYA)).toBe(PRIYA);
    expect(sentEmployee([], null)).toBeNull();
    expect(sentEmployee(TWO, "33333333-3333-4333-8333-333333333333")).toBeNull();
  });
});

describe("the start message of a practice call (C1's practice-call contract)", () => {
  it("is a practice_call with the chosen employee, and nothing a real call would not have", () => {
    expect(JSON.parse(startMessage("tok", "te", { mode: "practice_call", employeeId: PRIYA }))).toEqual({ type: "start", access_token: "tok", language: "te", mode: "practice_call", employee_id: PRIYA });
  });
  it("sends no employee when none is chosen or the id is not one, and never while dictating", () => {
    for (const [mode, employeeId] of [["practice_call", null], ["practice_call", "priya"], ["live", null], ["live", "priya"], ["dictate", PRIYA]] as const) {
      expect(JSON.parse(startMessage("tok", "en", { mode, employeeId }))).not.toHaveProperty("employee_id");
    }
  });
  it("live talk on the page of one AI employee names that employee (docs/contracts/employees.md: the server changes the employee of the page and no other)", () => {
    expect(JSON.parse(startMessage("tok", "en", { mode: "live", employeeId: PRIYA }))).toHaveProperty("employee_id", PRIYA);
  });
});
