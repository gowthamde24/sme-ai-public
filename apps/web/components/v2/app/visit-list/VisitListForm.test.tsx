import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const router = vi.hoisted(() => ({ push: vi.fn(), refresh: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

import { appDict } from "@/i18n/app";

import { VisitListForm, type VisitActions } from "./VisitListForm";

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});
const words = appDict("en") as Record<string, string>;
const SETTINGS = { statement: "The API's own sentence.", statementLanguage: "en", statementVersion: "v1", maxPeople: 200, days: 7 };
const L = "33333333-3333-4333-8333-333333333333";
const draw = (over: Partial<VisitActions> = {}) => {
  const actions = { add: vi.fn(async () => ({ ok: true as const, data: { listId: L, added: 1, leftOut: [], callUntil: "2026-12-27" } })), plan: vi.fn(async () => ({ ok: true as const, data: { taskId: "t1" } })), ...over } as unknown as VisitActions & { add: ReturnType<typeof vi.fn>; plan: ReturnType<typeof vi.fn> };
  render(<VisitListForm words={words} lang="en" base="/app/tenants/x" settings={SETTINGS} today="2026-12-21" actions={actions} />);
  return actions;
};
const type = (label: string, value: string) => fireEvent.change(screen.getAllByLabelText(label).at(-1)!, { target: { value } });
const person = (day = "2026-12-20") => {
  type("Name", "Meena");
  type("Phone number", "9848022338");
  if (day) type("Day they came or spoke to you", day);
  type("What they asked", "bridal silk saree");
};
const press = (name: string) => act(async () => void fireEvent.click(screen.getByRole("button", { name })));
const tick = () => fireEvent.click(screen.getByRole("checkbox"));

describe("People who visited (RC-VISIT1)", () => {
  it("the sentence is the API's, the tick starts empty, no day is filled in, and nothing can be sent without the tick", () => {
    draw();
    expect(screen.getByRole("checkbox")).not.toBeChecked();
    expect(screen.getByText("The API's own sentence.")).toBeInTheDocument();
    expect(screen.getByLabelText("Day they came or spoke to you")).toHaveValue("");
    person();
    expect(screen.getByRole("button", { name: "Save the list" })).toBeDisabled();
    tick();
    expect(screen.getByRole("button", { name: "Save the list" })).toBeEnabled();
  });
  it("a person without a day is not sent: the row says what is missing", async () => {
    const a = draw();
    person("");
    tick();
    await press("Save the list");
    expect(a.add).not.toHaveBeenCalled();
    expect(document.querySelector('[data-part="row-problems"]')).toHaveTextContent("Choose the day.");
  });
  it("sends the people with the version and language that were shown; saving calls nobody, the plan is the next step", async () => {
    const a = draw();
    person();
    tick();
    await press("Save the list");
    expect(a.add).toHaveBeenCalledWith(expect.objectContaining({ confirmed: true, statementVersion: "v1", statementLanguage: "en", people: [{ name: "Meena", phone: "9848022338", visitedOn: "2026-12-20", askedAbout: "bridal silk saree" }] }));
    expect(screen.getByRole("status")).toHaveTextContent("Nobody is called yet.");
    await press("See the call plan");
    expect(a.plan).toHaveBeenCalledWith(L);
    expect(router.push).toHaveBeenCalledWith("/app/tenants/x/tasks/t1");
  });
  it("a lost answer is asked again with the SAME id; a changed list gets a new one", async () => {
    const a = draw({ add: vi.fn(async () => ({ ok: false as const, error: "down" as const })) });
    person();
    tick();
    await press("Save the list");
    await press("Save the list");
    type("Name", "Meena Rao");
    await press("Save the list");
    const ids = (a.add as ReturnType<typeof vi.fn>).mock.calls.map((c) => (c[0] as { listId: string }).listId);
    expect(ids[0]).toBe(ids[1]);
    expect(ids[2]).not.toBe(ids[0]);
  });
  it("everybody left out: the names with the reason, no plan; 'Correct these people' brings them back without the tick", async () => {
    draw({ add: vi.fn(async () => ({ ok: true as const, data: { listId: L, added: 0, leftOut: [{ row: 0, reason: "asked_about_not_allowed" }], callUntil: null } })) });
    person();
    tick();
    await press("Save the list");
    expect(document.querySelector('[data-part="visit-left-out"]')).toHaveTextContent("Meena: write only what they asked: no offer, price or link");
    expect(screen.queryByRole("button", { name: "See the call plan" })).toBeNull();
    await press("Correct these people");
    expect(screen.getByLabelText("Name")).toHaveValue("Meena");
    expect(screen.getByRole("checkbox")).not.toBeChecked();
  });
  it("the sentence changed meanwhile: the tick is taken away and the page is read again", async () => {
    draw({ add: vi.fn(async () => ({ ok: false as const, error: "changed" as const })) });
    person();
    tick();
    await press("Save the list");
    expect(screen.getByRole("alert")).toHaveTextContent("The sentence has changed.");
    expect(screen.getByRole("checkbox")).not.toBeChecked();
    expect(router.refresh).toHaveBeenCalled();
  });
  it("a pasted list fills the rows; the day that is missing is asked for, not guessed", async () => {
    draw();
    fireEvent.change(screen.getByLabelText(/^One person on each line/), { target: { value: "Ravi, 9848022339, 19/12, cotton saree\nAsha, 9848022330, kanchi pattu" } });
    await press("Fill the list below");
    expect(screen.getAllByLabelText("Name").map((x) => (x as HTMLInputElement).value)).toEqual(["Ravi", "Asha"]);
    expect(document.querySelectorAll('[data-part="row-problems"]')).toHaveLength(1);
  });
});
