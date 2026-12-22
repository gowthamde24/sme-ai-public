import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push }) }));

import { GuidedSetup } from "./GuidedSetup";
import { SetupGate, preloadSetupWizard } from "./SetupGate";
import { PROMISE_LINE, stepsOf } from "./setup-logic";
import { readLocal, resetSetupStore, writeLocal } from "./setup-store";
import { BASE, T, guided, guidedActions, words } from "./setup-test-kit";
import type { SetupActions, SetupFacts } from "./types";

function page(facts: SetupFacts = guided(), act: SetupActions = guidedActions(), missing: React.ReactNode = null) {
  return render(<GuidedSetup tenantId={T} base={BASE} lang="en" facts={facts} words={words} actions={act} missing={missing} />);
}
const title = () => screen.getByRole("heading", { level: 1 }).textContent;
const click = (name: string | RegExp) => fireEvent.click(screen.getByRole("button", { name }));
const saveAndGo = async () => {
  await act(async () => click("Save and continue"));
};
/** Opens the page at one step, as if this device remembered it. */
function at(id: string, facts: SetupFacts = guided(), act: SetupActions = guidedActions(), extra: Record<string, unknown> = {}) {
  writeLocal(T, { at: id as never, step: stepsOf(facts).indexOf(id as never), ...extra });
  return page(facts, act);
}

beforeAll(() => preloadSetupWizard());
beforeEach(() => {
  window.localStorage.clear();
  resetSetupStore();
  push.mockClear();
});
afterEach(cleanup);

describe("guided setup v1: one plain question at a time", () => {
  it("asks the questions in order with a step count, and every question has Skip", () => {
    page();
    expect(title()).toBe("Welcome to Asha Silks");
    expect(screen.getAllByText("Step 1 of 9").length).toBeGreaterThan(0);
    click("Next");
    expect(title()).toBe("What is your shop called?");
    const seen: string[] = [];
    for (let i = 0; i < 6; i++) {
      seen.push(title() ?? "");
      click("Skip for now");
    }
    expect(seen).toEqual(["What is your shop called?", "Where is your shop?", "When are you open?", "What do you sell?", "What do they cost?", "What must your assistant never promise?"]);
    expect(title()).toBe("Try it: ask your assistant something");
    click("Next");
    expect(title()).toBe("Meet your assistant");
    click("Next");
    expect(title()).toBe("You're ready");
  });

  it("1. name and town save through Settings > Business's save, with the languages as they are", async () => {
    const act = guidedActions();
    at("name", guided(), act);
    expect(screen.getByLabelText("Shop name")).toHaveValue("Asha Salon");
    fireEvent.change(screen.getByLabelText("Shop name"), { target: { value: "  Asha Beauty  " } });
    fireEvent.change(screen.getByLabelText("Town or city"), { target: { value: "Guntur" } });
    await saveAndGo();
    expect(act.calls[0]).toEqual(["business", { name: "Asha Beauty", town: "Guntur", languages: ["te", "en"] }]);
    expect(title()).toBe("Where is your shop?");
    expect(readLocal(T).saved).toContain("name");
  });

  it("1. an empty name is refused in words and nothing is sent; a refusal of the API is shown and the step stays", async () => {
    const act = guidedActions({ saveBusiness: async () => ({ ok: false, error: "role" }) });
    at("name", guided(), act);
    fireEvent.change(screen.getByLabelText("Shop name"), { target: { value: " " } });
    await saveAndGo();
    expect(screen.getByRole("alert")).toHaveTextContent("Type the shop's name.");
    fireEvent.change(screen.getByLabelText("Shop name"), { target: { value: "Asha" } });
    await saveAndGo();
    expect(screen.getByRole("alert")).toHaveTextContent("You can't change this. Ask the owner.");
    expect(title()).toBe("What is your shop called?");
  });

  it("2. the address (Owner only) is sent with the name the name step just saved; a bad PIN code is refused first", async () => {
    const act = guidedActions();
    at("name", guided(), act);
    fireEvent.change(screen.getByLabelText("Shop name"), { target: { value: "Asha Beauty" } });
    await saveAndGo();
    fireEvent.change(screen.getByLabelText("Door number and street"), { target: { value: "12-4, Main Road" } });
    fireEvent.change(screen.getByLabelText("Area"), { target: { value: "Benz Circle" } });
    fireEvent.change(screen.getByLabelText("PIN code"), { target: { value: "052001" } });
    await saveAndGo();
    expect(screen.getByRole("alert")).toHaveTextContent("The PIN code is 6 digits");
    fireEvent.change(screen.getByLabelText("PIN code"), { target: { value: "520010" } });
    await saveAndGo();
    expect(act.calls[1]).toEqual(["business", { name: "Asha Beauty", town: "Vijayawada", languages: ["te", "en"], address_line: "12-4, Main Road", area: "Benz Circle", pincode: "520010" }]);
    expect(title()).toBe("When are you open?");
  });

  it("2. an Admin is never asked the address", () => {
    page(guided({ role: "admin" }));
    click("Next");
    click("Skip for now");
    expect(title()).toBe("When are you open?");
  });

  it("3. the hours step is the existing one and saves through the visits settings", async () => {
    const act = guidedActions();
    at("hours", guided(), act);
    await act2(() => click("Save the hours"));
    expect(await screen.findByText(/Hours saved/)).toBeInTheDocument();
    expect((act.saved[0] as unknown[])[0]).toBe("hours");
  });

  it("4 and 5. the names, one per line, then a price for each: saved through What you sell's save under the id made once", async () => {
    const act = guidedActions();
    at("sell", guided(), act);
    fireEvent.change(screen.getByLabelText("Names, one per line"), { target: { value: "Haircut\n\nFacial\nhaircut" } });
    await saveAndGo();
    expect(act.calls).toEqual([]); // nothing goes to the API before it has a price (the API refuses a service without one)
    expect(title()).toBe("What do they cost?");
    const names = readLocal(T).names;
    expect(names.map((n) => n.name)).toEqual(["Haircut", "Facial"]);
    fireEvent.change(screen.getByLabelText("Lowest price (₹): Haircut"), { target: { value: "150" } });
    fireEvent.change(screen.getByLabelText("Lowest price (₹): Facial"), { target: { value: "800" } });
    fireEvent.change(screen.getByLabelText("Highest price (₹), if it changes: Facial"), { target: { value: "1500" } });
    await saveAndGo();
    expect(act.calls).toEqual([
      ["entry", "services", null, { name: "Haircut", minutes: "", price: "150", priceFrom: false, booking: "any_day", place: "" }, { freshId: names[0].id }],
      ["entry", "services", null, { name: "Facial", minutes: "", price: "800", priceFrom: true, booking: "any_day", place: "" }, { freshId: names[1].id }],
    ]);
    expect(title()).toBe("What must your assistant never promise?");
    expect(readLocal(T).names.every((n) => n.saved)).toBe(true);
  });

  it("5. a row the API refuses keeps the step open with the sentence under it; a retry sends only that row, with the SAME id", async () => {
    let first = true;
    const act = guidedActions();
    const save: NonNullable<SetupActions["saveEntry"]> = async (style, id, form, extra) => {
      act.calls.push(["entry", style, id, form, extra]);
      if ((form as { name: string }).name === "Facial" && first) {
        first = false;
        return { ok: false, error: "Type a price between ₹1 and ₹10,00,000." };
      }
      return { ok: true, data: {} };
    };
    act.saveEntry = save;
    const names = [
      { name: "Haircut", id: "33333333-3333-4333-8333-333333333331", saved: false },
      { name: "Facial", id: "33333333-3333-4333-8333-333333333332", saved: false },
    ];
    at("prices", guided(), act, { names });
    fireEvent.change(screen.getByLabelText("Lowest price (₹): Haircut"), { target: { value: "150" } });
    fireEvent.change(screen.getByLabelText("Lowest price (₹): Facial"), { target: { value: "0" } });
    await saveAndGo();
    expect(screen.getByText("Type a price between ₹1 and ₹10,00,000.")).toBeInTheDocument();
    expect(screen.getAllByRole("alert").at(-1)).toHaveTextContent("Some rows were not saved.");
    expect(title()).toBe("What do they cost?");
    fireEvent.change(screen.getByLabelText("Lowest price (₹): Facial"), { target: { value: "800" } });
    await saveAndGo();
    expect(act.calls.map((c) => [(c[3] as { name: string }).name, (c[4] as { freshId: string }).freshId])).toEqual([
      ["Haircut", names[0].id],
      ["Facial", names[1].id],
      ["Facial", names[1].id],
    ]);
    expect(title()).toBe("What must your assistant never promise?");
  });

  it("5. a highest price below the lowest is caught before anything is sent; with no names the step says so", async () => {
    const act = guidedActions();
    at("prices", guided(), act, { names: [{ name: "Facial", id: "33333333-3333-4333-8333-333333333332", saved: false }] });
    fireEvent.change(screen.getByLabelText("Lowest price (₹): Facial"), { target: { value: "900" } });
    fireEvent.change(screen.getByLabelText("Highest price (₹), if it changes: Facial"), { target: { value: "500" } });
    await saveAndGo();
    expect(screen.getByRole("alert")).toHaveTextContent("Facial: the highest price is less than the lowest.");
    expect(act.calls).toEqual([]);
    cleanup();
    resetSetupStore();
    window.localStorage.clear();
    at("prices", guided(), act);
    expect(screen.getByText(/No names yet/)).toBeInTheDocument();
  });

  it("5. a course asks its batch beside the fee", () => {
    at("prices", guided({ sell: { style: "courses", catalogue: false } }), guidedActions(), { names: [{ name: "Spoken English", id: "33333333-3333-4333-8333-333333333333", saved: false }] });
    expect(screen.getByLabelText("Fee (₹): Spoken English")).toBeInTheDocument();
    expect(screen.getByLabelText("Batch or timing: Spoken English")).toBeInTheDocument();
    expect(screen.queryByText(/starting price/)).toBeNull();
  });

  it("6. the promises: every tick on to start, saved as lines of the assistant's never-say list, its own lines kept", async () => {
    const act = guidedActions();
    at("promises", guided(), act);
    const boxes = screen.getAllByRole("checkbox");
    expect(boxes).toHaveLength(4);
    for (const b of boxes) expect(b).toBeChecked();
    expect(screen.getByLabelText("Anything else it must never say? One per line")).toHaveValue("Talk about politics");
    fireEvent.click(screen.getByRole("checkbox", { name: "Free delivery or a free gift" }));
    await saveAndGo();
    expect(act.calls).toEqual([["neverSay", "22222222-2222-4222-8222-222222222222", { neverSay: [PROMISE_LINE.discount, PROMISE_LINE.date, PROMISE_LINE.refund, "Talk about politics"] }]]);
    expect(title()).toBe("Try it: ask your assistant something");
  });

  it("6. a refusal (a closed word) is said in words and the step stays", async () => {
    at("promises", guided(), guidedActions({ saveNeverSay: async () => ({ ok: false, error: "forbidden" }) }));
    await saveAndGo();
    expect(screen.getByRole("alert")).toHaveTextContent("You can't change this. Ask the owner.");
    expect(title()).toBe("What must your assistant never promise?");
  });

  it("8. try it: ONE question to the notes test, its answer shown; nothing is saved", async () => {
    const act = guidedActions({ ask: async (q) => (act.calls.push(["ask", q]), { ok: true, answer: "", handOver: true }) });
    at("ask", guided(), act);
    expect(screen.getByRole("button", { name: "Ask" })).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Your question"), { target: { value: "Do you give discounts?" } });
    await act2(() => click("Ask"));
    expect(act.calls).toEqual([["ask", "Do you give discounts?"]]);
    expect(screen.getByText("It would not answer this by itself: it would pass it to you.")).toBeInTheDocument();
  });
});

describe("guided setup v1: skip, resume and the last screen", () => {
  it("Skip moves on and saves nothing; a saved question shows 'Saved' and Next when it is opened again", async () => {
    const act = guidedActions();
    at("name", guided(), act);
    click("Skip for now");
    expect(act.calls).toEqual([]);
    expect(readLocal(T).saved).toEqual([]);
    click("Back");
    await saveAndGo();
    click("Back");
    expect(screen.getByText("Saved. You can change it here, or go on.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Skip for now" })).toBeNull();
    expect(screen.getByRole("button", { name: "Next" })).toBeInTheDocument();
  });
  it("RESUME: closing the page on the prices question and coming back opens it again, with the names typed before", async () => {
    at("sell");
    fireEvent.change(screen.getByLabelText("Names, one per line"), { target: { value: "Haircut" } });
    await saveAndGo();
    cleanup();
    resetSetupStore(); // a reload
    page();
    expect(title()).toBe("What do they cost?");
    expect(screen.getByLabelText("Lowest price (₹): Haircut")).toBeInTheDocument();
  });
  it("'Set up later' goes back to Today and is remembered", () => {
    page();
    click("Set up later");
    expect(push).toHaveBeenCalledWith(BASE);
    expect(readLocal(T).state).toBe("skipped");
  });
  it("the last screen has ONE place for the 'knows / still missing' list, drawn only when given", () => {
    at("ready", guided(), guidedActions());
    expect(document.querySelector('[data-slot="gs-missing"]')).toBeNull();
    cleanup();
    page(guided(), guidedActions(), <p>still missing: prices</p>);
    expect(within(document.querySelector('[data-slot="gs-missing"]') as HTMLElement).getByText("still missing: prices")).toBeInTheDocument();
  });
  it("controls of the guided questions are 44 px or more, and the progress fits at 390 px (the dots share the row)", () => {
    at("prices", guided(), guidedActions(), { names: [{ name: "Facial", id: "33333333-3333-4333-8333-333333333332", saved: false }] });
    for (const b of screen.getAllByRole("button")) expect(b.className, b.textContent ?? "").toMatch(/min-h-11|size-11|min-h-12|size-12|h-11|h-12/);
    for (const i of screen.getAllByRole("textbox")) expect(i.className).toMatch(/min-h-12/);
    for (const li of screen.getByRole("list", { name: "Setup progress" }).querySelectorAll("li")) expect(li.className).toMatch(/flex-1/);
  });
});

describe("guided setup v1 inside the first-run setup on Today", () => {
  it("a textile shop (catalogue) still gets the saree step after the hours, and the checklist keeps its saree item", () => {
    const facts = guided({ sell: { style: "products", catalogue: true } });
    writeLocal(T, { at: "hours", step: stepsOf(facts).indexOf("hours") });
    render(
      <SetupGate tenantId={T} base={BASE} lang="en" facts={facts} words={words} actions={guidedActions()}>
        <div data-testid="today">Today</div>
      </SetupGate>,
    );
    expect(title()).toBe("When are you open?");
    click("Skip for now");
    expect(title()).toBe("Add your first saree");
    expect(document.querySelector('input[type="file"]')).not.toBeNull();
    expect(readLocal(T).at).toBe("saree");
  });
});

const act2 = (fn: () => void) => act(async () => fn());
