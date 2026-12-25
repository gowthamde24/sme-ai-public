import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { parseResults } from "@/lib/api/employee-results";

import { EmployeeList } from "../EmployeeList";
import { ID, defaultEmployee, employee, show, words } from "./fixtures";

const MAIN = defaultEmployee().id;
const day = (calls: number, asked: number | null = 1, average: number | null = 80) => ({ calls_answered: calls, visits_booked: 3, call_backs: 2, not_answered: asked, average_seconds: average });
const of = (id: string, asked: number | null = 1) => ({ employee_id: id, is_default: id === MAIN, today: day(0, asked, null), days_7: day(12, asked), days_30: day(40, asked, 605) });
const team = parseResults({ employees: [of(MAIN), of(ID)] });
const row = (name: string) => within(screen.getByRole("row", { name: new RegExp(`^${name.replace(/[()]/g, "\\$&")}`) })).getAllByRole("cell").map((c) => c.textContent);

afterEach(() => {
  cleanup();
  vi.unstubAllEnvs();
  window.history.replaceState(null, "", "/");
});

describe("Results on an employee's page", () => {
  it("shows today, 7 days and 30 days; no calls has no average, not 0:00", async () => {
    show({ results: { of: team[ID], beside: true } });
    await screen.findByRole("heading", { name: "Results" });
    expect(screen.getAllByRole("columnheader").slice(1).map((h) => h.textContent)).toEqual(["Today", "7 days", "30 days"]);
    expect(row("Calls answered")).toEqual(["0", "12", "40"]);
    expect(row("Visits booked")).toEqual(["3", "3", "3"]);
    expect(row("Asked to be called back")).toEqual(["2", "2", "2"]);
    expect(row("Questions with no answer")).toEqual(["1", "1", "1"]);
    expect(row("Average length (min:sec)")).toEqual(["-No calls to measure", "1:20", "10:05"]);
  });
  it("leaves the questions out when their number is not told", async () => {
    show({ results: { of: parseResults({ employees: [of(ID, null)] })[ID], beside: true } });
    await screen.findByRole("heading", { name: "Results" });
    expect(screen.queryByText("Questions with no answer")).toBeNull();
  });
  it("a number of calls opens this employee's own list of calls and takes the focus there; the numbers without a list are not buttons, nor is a 0", async () => {
    const { a } = show({ results: { of: team[ID], beside: true } });
    const table = within(await screen.findByRole("table"));
    expect(table.getAllByRole("button").map((b) => b.getAttribute("aria-label"))).toEqual(["Calls answered, 7 days: 12. Open the list of calls.", "Calls answered, 30 days: 40. Open the list of calls."]);
    fireEvent.click(table.getAllByRole("button")[0]);
    expect(screen.getByRole("tab", { name: "Activity" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tab", { name: "Activity" })).toHaveFocus();
    await waitFor(() => expect(a.activity).toHaveBeenCalledTimes(1));
  });
  it("only the main assistant beside others says that it also has the calls with no employee noted", async () => {
    const note = /Calls with no employee noted/;
    show({ employee: defaultEmployee(), results: { of: team[MAIN], beside: true } });
    expect(await screen.findByText(note)).toBeInTheDocument();
    cleanup();
    show({ employee: defaultEmployee(), results: { of: team[MAIN], beside: false } });
    await screen.findByRole("heading", { name: "Results" });
    expect(screen.queryByText(note)).toBeNull();
    cleanup();
    show({ results: { of: team[ID], beside: true } });
    await screen.findByRole("heading", { name: "Results" });
    expect(screen.queryByText(note)).toBeNull();
  });
  it("says so when they could not be read, and shows nothing when the API does not have them", async () => {
    show({ results: { of: "unread", beside: true } });
    expect(await screen.findByText(/The results could not be read just now/)).toBeInTheDocument();
    expect(screen.queryByRole("table")).toBeNull();
    cleanup();
    show();
    await screen.findByRole("heading", { name: "Status" });
    expect(screen.queryByRole("heading", { name: "Results" })).toBeNull();
  });
});

describe("the older number of calls says what it is beside the results", () => {
  const card = (over: object) => {
    const days = { [ID]: { calls: 7, answered: 5, interested: 2, minutes: 11, last: [] } };
    vi.stubEnv("EMPLOYEES", "1");
    vi.stubEnv("EMPLOYEE_COPY", "1");
    render(<EmployeeList employees={[employee()]} limit={5} words={words} base="/b" actions={null} canAdd={false} days={days} {...over} />);
    return (document.querySelector('[data-part="emp-card"]') as HTMLElement).textContent ?? "";
  };
  it("on the AI Team page: once, on the line of the day; as before without results", () => {
    expect(card({ results: team })).toContain("All calls today, tests included: 7 · 5 answered · 2 interested · 11 min");
    expect(document.body).not.toHaveTextContent(/\d calls today/);
    cleanup();
    expect(card({ results: team, days: null })).toContain("All calls today, tests included: 3");
    cleanup();
    expect(card({ results: null })).toMatch(/3 calls today.*Today: 7 calls/);
  });
  it("on its own page", async () => {
    show({ results: { of: team[ID], beside: true } });
    expect(await screen.findByText("All calls today, tests included: 3")).toBeInTheDocument();
    expect(screen.queryByText("3 calls today")).toBeNull();
  });
});

describe("the AI Team page: one line for each employee", () => {
  beforeEach(() => vi.stubEnv("EMPLOYEES", "1"));
  const lines = (results: typeof team | null) => {
    render(<EmployeeList employees={[defaultEmployee(), employee()]} limit={5} words={words} base="/b" actions={null} canAdd={false} results={results} />);
    return [...document.querySelectorAll('[data-part="emp-card"]')].map((c) => c.querySelector('[data-part="emp-week"]')?.textContent ?? null);
  };
  it("its answered calls and their visits in 7 days", () => {
    vi.stubEnv("EMPLOYEE_COPY", "1");
    expect(lines(team)).toEqual(["Last 7 days: calls answered 12, visits booked 3", "Last 7 days: calls answered 12, visits booked 3"]);
  });
  it("without the copies only the main assistant has it, and without the numbers nobody", () => {
    vi.stubEnv("EMPLOYEE_COPY", "0");
    expect(lines(team)).toEqual(["Last 7 days: calls answered 12, visits booked 3", null]);
    cleanup();
    vi.stubEnv("EMPLOYEE_COPY", "1");
    expect(lines(null)).toEqual([null, null]);
  });
});
