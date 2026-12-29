import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push }) }));

import { GuidedSetup, preloadGuidedWizard } from "./GuidedSetup";
import { readGuided, resetGuidedStore, writeGuided } from "./guided-store";
import { readLocal, resetSetupStore, writeLocal } from "./setup-store";
import { BASE, T, TALK, guided, guidedActions, words } from "./setup-test-kit";
import type { SetupActions, SetupFacts } from "./types";

function page(facts: SetupFacts = guided(), act: SetupActions = guidedActions(), missing: React.ReactNode = null, more: Partial<React.ComponentProps<typeof GuidedSetup>> = {}) {
  return render(<GuidedSetup tenantId={T} base={BASE} lang="en" facts={facts} words={words} actions={act} missing={missing} {...more} />);
}
const title = () => screen.getByRole("heading", { level: 1 }).textContent;
const click = (name: string | RegExp) => fireEvent.click(screen.getByRole("button", { name }));
const saveAndGo = async () => {
  await act(async () => click("Save and continue"));
};
/** The names question saves nothing by itself, so its button does not say "Save". */
const toPrices = async () => {
  await act(async () => click("Go on to the prices"));
};
/** Opens the page at one step, as if this device remembered it. */
function at(id: string, facts: SetupFacts = guided(), act: SetupActions = guidedActions(), extra: Record<string, unknown> = {}) {
  writeGuided(T, { at: id as never, ...extra });
  return page(facts, act);
}

// the wizard and the saree step are chunks of their own (the first script of /setup stays small); here they are ready, so the first render is complete
beforeAll(async () => {
  await preloadGuidedWizard();
  await (await import("./SetupWizard")).preloadSaree();
});
const reload = () => {
  resetSetupStore();
  resetGuidedStore();
};
beforeEach(() => {
  window.localStorage.clear();
  reload();
  push.mockClear();
});
afterEach(cleanup);

describe("guided setup v1: one plain question at a time", () => {
  it("asks the questions in order with a step count, and every question has Skip", () => {
    page();
    expect(title()).toBe("Welcome to Asha Silks");
    expect(screen.getAllByText("Step 1 of 10").length).toBeGreaterThan(0);
    click("Next");
    expect(title()).toBe("What is your business called?");
    const seen: string[] = [];
    for (let i = 0; i < 7; i++) {
      seen.push(title() ?? "");
      click("Skip for now");
    }
    expect(seen).toEqual(["What is your business called?", "Where is your business?", "When are you open?", "What do you sell?", "What do they cost?", "What must your assistant never say?", "If a customer asks to speak to a person, who should call back?"]);
    expect(title()).toBe("Try it: ask your assistant something");
    click("Next");
    expect(title()).toBe("Meet your assistant");
    click("Next");
    expect(title()).toBe("You're ready");
  });

  it("1. name and town save through Settings > Business's save, with the languages as they are", async () => {
    const act = guidedActions();
    at("name", guided(), act);
    expect(screen.getByLabelText("Business name")).toHaveValue("Asha Salon");
    fireEvent.change(screen.getByLabelText("Business name"), { target: { value: "  Asha Beauty  " } });
    fireEvent.change(screen.getByLabelText("Town or city"), { target: { value: "Guntur" } });
    await saveAndGo();
    expect(act.calls[0]).toEqual(["business", { name: "Asha Beauty", town: "Guntur", languages: ["te", "en"] }]);
    expect(title()).toBe("Where is your business?");
    expect(readGuided(T).saved).toContain("name");
  });

  it("1. an empty name is refused in words and nothing is sent; a refusal of the API is shown and the step stays", async () => {
    const act = guidedActions({ saveBusiness: async () => ({ ok: false, error: "role" }) });
    at("name", guided(), act);
    fireEvent.change(screen.getByLabelText("Business name"), { target: { value: " " } });
    await saveAndGo();
    expect(screen.getByRole("alert")).toHaveTextContent("Type the business's name.");
    fireEvent.change(screen.getByLabelText("Business name"), { target: { value: "Asha" } });
    await saveAndGo();
    expect(screen.getByRole("alert")).toHaveTextContent("You can't change this. Ask the owner.");
    expect(title()).toBe("What is your business called?");
  });

  it("2. the address (Owner only) is sent with the name the name step just saved; a bad PIN code is refused first", async () => {
    const act = guidedActions();
    at("name", guided(), act);
    fireEvent.change(screen.getByLabelText("Business name"), { target: { value: "Asha Beauty" } });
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
    await toPrices();
    expect(act.calls).toEqual([]); // nothing goes to the API before it has a price (the API refuses a service without one)
    expect(title()).toBe("What do they cost?");
    const names = readGuided(T).names;
    expect(names.map((n) => n.name)).toEqual(["Haircut", "Facial"]);
    fireEvent.change(screen.getByLabelText("Lowest price (₹): Haircut"), { target: { value: "150" } });
    fireEvent.change(screen.getByLabelText("Lowest price (₹): Facial"), { target: { value: "800" } });
    fireEvent.change(screen.getByLabelText("Highest price (₹), if it changes: Facial"), { target: { value: "1500" } });
    await saveAndGo();
    expect(act.calls).toEqual([
      ["entry", "services", null, { name: "Haircut", minutes: "", price: "150", priceFrom: false, booking: "any_day", place: "" }, { freshId: names[0].id }],
      ["entry", "services", null, { name: "Facial", minutes: "", price: "800", priceFrom: true, booking: "any_day", place: "" }, { freshId: names[1].id }],
    ]);
    expect(title()).toBe("What must your assistant never say?");
    expect(readGuided(T).names.every((n) => n.saved)).toBe(true);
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
    expect(title()).toBe("What must your assistant never say?");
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
    window.localStorage.clear();
    reload();
    at("prices", guided(), act);
    expect(screen.getByText(/No names yet/)).toBeInTheDocument();
  });

  it("5. a highest price that is typed but cannot be read is refused beside the field and nothing is sent (it used to be dropped and the lowest saved as a FIXED price)", async () => {
    for (const typed of ["15,00", "1500 only", "fifteen hundred"]) {
      const act = guidedActions();
      at("prices", guided(), act, { names: [{ name: "Facial", id: "33333333-3333-4333-8333-333333333332", saved: false }] });
      fireEvent.change(screen.getByLabelText("Lowest price (₹): Facial"), { target: { value: "500" } });
      fireEvent.change(screen.getByLabelText("Highest price (₹), if it changes: Facial"), { target: { value: typed } });
      expect(screen.getAllByRole("alert")[0], typed).toHaveTextContent(/cannot be read as a price|gs\.prices\.high\.unreadable/);
      await saveAndGo();
      expect(screen.getAllByRole("alert").map((a) => a.textContent).join(" "), typed).toMatch(/highest price for Facial cannot be read/i);
      expect(act.calls, typed).toEqual([]);
      cleanup();
      window.localStorage.clear();
      reload();
    }
  });

  it("5. an empty highest price is fine, and 'Rs 1,500' and '1,500/-' are read as prices", async () => {
    for (const typed of ["", "Rs 1,500", "1,500/-"]) {
      const act = guidedActions();
      at("prices", guided(), act, { names: [{ name: "Facial", id: "33333333-3333-4333-8333-333333333332", saved: false }] });
      fireEvent.change(screen.getByLabelText("Lowest price (₹): Facial"), { target: { value: "500" } });
      fireEvent.change(screen.getByLabelText("Highest price (₹), if it changes: Facial"), { target: { value: typed } });
      expect(screen.queryByText(/cannot be read as a price/), typed).toBeNull();
      cleanup();
      window.localStorage.clear();
      reload();
    }
  });

  it("5. a course asks its batch beside the fee", () => {
    at("prices", guided({ sell: { style: "courses", catalogue: false } }), guidedActions(), { names: [{ name: "Spoken English", id: "33333333-3333-4333-8333-333333333333", saved: false }] });
    expect(screen.getByLabelText("Fee (₹): Spoken English")).toBeInTheDocument();
    expect(screen.getByLabelText("Batch or timing: Spoken English")).toBeInTheDocument();
    expect(screen.queryByText(/starting price/)).toBeNull();
  });

  it("5. a price list asks once what its items are counted in; nothing is chosen for the owner, nothing is saved before", async () => {
    const act = guidedActions();
    const names = ["Cement", "White cement"].map((name, i) => ({ name, id: `33333333-3333-4333-8333-33333333333${i}`, saved: false }));
    at("prices", guided({ sell: { style: "pricelist", catalogue: false } }), act, { names });
    const unit = screen.getByLabelText("What are these counted in?") as HTMLSelectElement;
    expect(unit.selectedOptions[0].textContent).toBe("Choose");
    expect(screen.getAllByRole("combobox")).toHaveLength(1);
    for (const n of names) {
      fireEvent.change(screen.getByLabelText(`Price (₹): ${n.name}`), { target: { value: "380" } });
      fireEvent.change(screen.getByLabelText(`Smallest order: ${n.name}`), { target: { value: "10" } });
    }
    await saveAndGo();
    expect(screen.getByRole("alert")).toHaveTextContent("Choose what it is counted in");
    expect(act.calls).toEqual([]);
    fireEvent.change(unit, { target: { value: "bag" } });
    await saveAndGo();
    expect(act.calls.map((c) => (c[3] as { unit: string }).unit)).toEqual(["bag", "bag"]);
  });

  it("6. never say: the phrases already there are kept and shown; new ones, one per line, go into Voice & tone's WHOLE document", async () => {
    const act = guidedActions();
    at("promises", guided(), act);
    expect(screen.getByText("guaranteed delivery")).toBeInTheDocument();
    expect(screen.queryAllByRole("checkbox")).toHaveLength(0); // phrases, not sentence ticks
    expect(screen.getByLabelText("New phrases, one phrase per line")).toHaveAttribute("placeholder", "free delivery\nextra discount");
    fireEvent.change(screen.getByLabelText("New phrases, one phrase per line"), { target: { value: "free delivery\n\n extra discount " } });
    await saveAndGo();
    expect(act.calls).toEqual([["talk", { ...TALK, neverSay: ["guaranteed delivery", "free delivery", "extra discount"] }]]);
    expect(title()).toBe("If a customer asks to speak to a person, who should call back?");
  });

  describe("6. ready phrases to tap", () => {
    const IDEAS = { te: ["ఫ్రీ డెలివరీ", "ఎక్స్‌ట్రా డిస్కౌంట్", "మనీ బ్యాక్"], en: ["free delivery", "guaranteed delivery", "extra discount"] };
    const box = () => screen.getByLabelText("New phrases, one phrase per line");
    const chip = (name: string) => screen.getByRole("button", { name });

    it("none offered (an older page, a business with none): nothing new on the screen", () => {
      at("promises", guided(), guidedActions());
      expect(screen.queryByText("Tap a ready phrase to add it")).toBeNull();
      cleanup();
      at("promises", guided({ neverIdeas: {} }), guidedActions());
      expect(screen.queryByText("Tap a ready phrase to add it")).toBeNull();
    });

    it("the first language of the shop is shown first; a tap only puts the phrase in the box, a second tap takes it out, and nothing is sent", () => {
      const act = guidedActions();
      at("promises", guided({ neverIdeas: IDEAS }), act);
      expect(screen.getByText("Tap a ready phrase to add it")).toBeInTheDocument();
      expect(screen.getByRole("list", { name: "Tap a ready phrase to add it" })).toHaveAttribute("lang", "te");
      expect(screen.getAllByRole("listitem").map((l) => l.textContent).slice(-3)).toEqual(IDEAS.te);
      fireEvent.click(chip("ఫ్రీ డెలివరీ"));
      fireEvent.click(chip("మనీ బ్యాక్"));
      expect(box()).toHaveValue("ఫ్రీ డెలివరీ\nమనీ బ్యాక్");
      expect(chip("ఫ్రీ డెలివరీ")).toHaveAttribute("aria-pressed", "true");
      fireEvent.click(chip("ఫ్రీ డెలివరీ"));
      expect(box()).toHaveValue("మనీ బ్యాక్");
      expect(chip("ఫ్రీ డెలివరీ")).toHaveAttribute("aria-pressed", "false");
      expect(act.calls).toEqual([]);
    });

    it("the typed free text and the taps work together; Save sends both, once, in Voice & tone's WHOLE document; the saved ones are kept and no longer offered", async () => {
      const act = guidedActions();
      at("promises", guided({ neverIdeas: IDEAS }), act);
      fireEvent.change(box(), { target: { value: "my own phrase" } });
      fireEvent.click(chip("ఎక్స్‌ట్రా డిస్కౌంట్"));
      expect(box()).toHaveValue("my own phrase\nఎక్స్‌ట్రా డిస్కౌంట్");
      await saveAndGo();
      expect(act.calls).toEqual([["talk", { ...TALK, neverSay: ["guaranteed delivery", "my own phrase", "ఎక్స్‌ట్రా డిస్కౌంట్"] }]]);
    });

    it("a phrase already on the list is not offered again (the same words, any case)", () => {
      at("promises", guided({ neverIdeas: { en: IDEAS.en } }), guidedActions());
      expect(screen.queryByRole("button", { name: "guaranteed delivery" })).toBeNull();
      expect(chip("free delivery")).toBeInTheDocument();
      expect(screen.getByText("guaranteed delivery")).toBeInTheDocument(); // in the kept list only
    });

    it("more than one language: a choice of language, in each language's own letters, shows that language's phrases; one language has no choice", () => {
      at("promises", guided({ neverIdeas: IDEAS }), guidedActions());
      const langs = screen.getByRole("radiogroup", { name: "Language of the phrases" });
      expect(within(langs).getAllByRole("radio").map((r) => r.textContent)).toEqual(["తెలుగు", "English"]);
      fireEvent.click(within(langs).getByRole("radio", { name: "English" }));
      expect(screen.getByRole("list", { name: "Tap a ready phrase to add it" })).toHaveAttribute("lang", "en");
      expect(chip("free delivery")).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "ఫ్రీ డెలివరీ" })).toBeNull();
      cleanup();
      at("promises", guided({ neverIdeas: { hi: ["फ्री डिलीवरी", "मनी बैक"] } }), guidedActions());
      expect(screen.queryByRole("radiogroup")).toBeNull();
      expect(chip("फ्री डिलीवरी")).toBeInTheDocument();
    });

    it("when the list is full (20 with the box), an untapped phrase is off; a tapped one can still be taken out", () => {
      const full = { ...TALK, neverSay: Array.from({ length: 19 }, (_, i) => `phrase ${i}`) };
      at("promises", guided({ talk: { training: full }, neverIdeas: IDEAS }), guidedActions());
      fireEvent.click(chip("ఫ్రీ డెలివరీ"));
      expect(chip("మనీ బ్యాక్")).toBeDisabled();
      expect(chip("ఫ్రీ డెలివరీ")).toBeEnabled();
      fireEvent.click(chip("ఫ్రీ డెలివరీ"));
      expect(chip("మనీ బ్యాక్")).toBeEnabled();
    });

    it("a refused save keeps the taps in the box (nothing is lost)", async () => {
      at("promises", guided({ neverIdeas: IDEAS }), guidedActions({ saveTalk: async () => ({ ok: false, error: "price_or_promise" }) }));
      fireEvent.click(chip("ఫ్రీ డెలివరీ"));
      await saveAndGo();
      expect(screen.getByRole("alert")).toBeInTheDocument();
      expect(box()).toHaveValue("ఫ్రీ డెలివరీ");
      expect(chip("ఫ్రీ డెలివరీ")).toHaveAttribute("aria-pressed", "true");
    });
  });

  it("6. a repeated or too short phrase is refused in words before anything is sent; the API's refusals are said in words", async () => {
    const act = guidedActions({ saveTalk: async () => ({ ok: false, error: "price_or_promise" }) });
    at("promises", guided(), act);
    fireEvent.change(screen.getByLabelText("New phrases, one phrase per line"), { target: { value: "Guaranteed  delivery!" } });
    await saveAndGo();
    expect(screen.getByRole("alert")).toHaveTextContent("This phrase is already on the list.");
    fireEvent.change(screen.getByLabelText("New phrases, one phrase per line"), { target: { value: "x" } });
    await saveAndGo();
    expect(screen.getByRole("alert")).toHaveTextContent("Something here was not accepted.");
    fireEvent.change(screen.getByLabelText("New phrases, one phrase per line"), { target: { value: "50 off" } });
    await saveAndGo();
    expect(screen.getByRole("alert")).toHaveTextContent("Leave out amounts, percentages and promises");
    expect(title()).toBe("What must your assistant never say?");
  });

  it("6. more than 20 phrases with the kept ones is refused; the second factor is asked for in words", async () => {
    const full = { ...TALK, neverSay: Array.from({ length: 20 }, (_, i) => `phrase ${i}`) };
    at("promises", guided({ talk: { training: full } }), guidedActions({ saveTalk: async () => ({ ok: false, error: "mfa" }) }));
    fireEvent.change(screen.getByLabelText("New phrases, one phrase per line"), { target: { value: "one more" } });
    await saveAndGo();
    expect(screen.getByRole("alert")).toHaveTextContent("The list can have at most 20 phrases.");
    cleanup();
    at("promises", guided(), guidedActions({ saveTalk: async () => ({ ok: false, error: "mfa" }) }));
    await saveAndGo();
    expect(screen.getByRole("alert")).toHaveTextContent("second check");
  });

  it("7. optional: 'if a customer asks for a person, who calls back'; order Our team / The owner / A name; skipping saves nothing; never a question that a person must call every customer", () => {
    const act = guidedActions();
    at("callback", guided({ callback: { value: "owner", name: null, saved: false } }), act);
    expect(title()).toBe("If a customer asks to speak to a person, who should call back?");
    expect(screen.getByText(/This is only for a customer who asks for a person. You can skip it./)).toBeInTheDocument();
    expect(screen.getAllByRole("radio").map((r) => r.closest("label")?.textContent)).toEqual(["Our team", "The owner", "A name"]);
    expect(document.body.textContent).not.toMatch(/Who calls the customer back|check with/);
    click("Skip for now");
    expect(act.calls).toEqual([]);
    expect(title()).toBe("Try it: ask your assistant something");
  });

  it("7. it starts on what the API says: the business type's default (saved false), a saved choice, or nothing when it says nothing", () => {
    at("callback", guided({ callback: { value: "owner", name: null, saved: false } }));
    expect(screen.getByRole("radio", { name: "The owner" })).toBeChecked();
    expect(screen.getByRole("radio", { name: "Our team" })).not.toBeChecked();
    cleanup();
    at("callback", guided({ callback: { value: "team", name: null, saved: false } }));
    expect(screen.getByRole("radio", { name: "Our team" })).toBeChecked();
    cleanup();
    at("callback", guided({ callback: { value: "name", name: "Ravi", saved: true } }));
    expect(screen.getByRole("radio", { name: "A name" })).toBeChecked();
    expect(screen.getByLabelText("Name to say (up to 40 characters)")).toHaveValue("Ravi");
    cleanup();
    at("callback", guided({ callback: { value: null, name: null } }));
    for (const r of screen.getAllByRole("radio")) expect(r).not.toBeChecked();
  });

  it("7. Save with nothing new stores nothing: the loaded choice unchanged (saved or the default), the same name, or nothing chosen", async () => {
    for (const callback of [{ value: "owner", name: null, saved: false }, { value: "team", name: null, saved: true }, { value: "name", name: "Ravi", saved: true }, { value: null, name: null }] as const) {
      const act = guidedActions();
      at("callback", guided({ callback }), act);
      if (callback.value === "name") fireEvent.change(screen.getByLabelText("Name to say (up to 40 characters)"), { target: { value: " Ravi " } });
      await saveAndGo();
      expect(act.calls, JSON.stringify(callback)).toEqual([]);
      expect(title()).toBe("Try it: ask your assistant something");
      cleanup();
      reload();
    }
  });

  it("7. who calls back: our team, the owner, or a name, saved with Voice & tone's own save", async () => {
    const act = guidedActions();
    at("callback", guided(), act);
    fireEvent.click(screen.getByRole("radio", { name: "A name" }));
    fireEvent.change(screen.getByLabelText("Name to say (up to 40 characters)"), { target: { value: "Ravi 2" } });
    await saveAndGo();
    expect(screen.getByRole("alert")).toHaveTextContent("Numbers are not accepted.");
    expect(act.calls).toEqual([]);
    fireEvent.change(screen.getByLabelText("Name to say (up to 40 characters)"), { target: { value: " Ravi " } });
    await saveAndGo();
    expect(act.calls).toEqual([["followUp", { followUp: { value: "name", name: "Ravi" } }]]);
    expect(title()).toBe("Try it: ask your assistant something");
  });

  it("7. the team is saved without a name (a change from the owner); a refusal is said in words", async () => {
    const act = guidedActions();
    at("callback", guided(), act);
    fireEvent.click(screen.getByRole("radio", { name: "Our team" }));
    await saveAndGo();
    expect(act.calls).toEqual([["followUp", { followUp: { value: "team" } }]]);
    cleanup();
    at("callback", guided(), guidedActions({ saveFollowUp: async () => ({ ok: false, error: "forbidden" }) }));
    fireEvent.click(screen.getByRole("radio", { name: "Our team" }));
    await saveAndGo();
    expect(screen.getByRole("alert")).toHaveTextContent("You can't change this.");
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
    expect(readGuided(T).saved).toEqual([]);
    click("Back");
    await saveAndGo();
    click("Back");
    expect(screen.getByText("Saved. You can change it here, or go on.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Skip for now" })).toBeNull();
    expect(screen.getByRole("button", { name: "Next" })).toBeInTheDocument();
  });
  it("the names question never says 'Saved' while the names are only on this device; it says what saves them; once every one has its price it is saved (first-day walk, 25 Dec 2026)", async () => {
    at("sell");
    fireEvent.change(screen.getByLabelText("Names, one per line"), { target: { value: "Haircut" } });
    await toPrices();
    click("Back");
    expect(screen.queryByText(/^Saved/)).toBeNull();
    expect(screen.getByText("A name is saved only when it has a price. Add the prices on the next screen.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Next" })).toBeNull(); // one way on: the button that takes the names along
    await toPrices();
    fireEvent.change(screen.getByLabelText("Lowest price (₹): Haircut"), { target: { value: "150" } });
    await saveAndGo();
    click("Back");
    click("Back");
    expect(title()).toBe("What do you sell?");
    expect(screen.getByText("Saved. You can change it here, or go on.")).toBeInTheDocument();
  });
  it("the last screen has the way to the four ticks while the shop is not open for real customers, and nothing when it is open", () => {
    writeGuided(T, { at: "ready" });
    page(guided(), guidedActions(), null, { door: <a href="https://shop.test/ticks">Open it for my real customers</a> });
    expect(within(document.querySelector('[data-step="ready"]') as HTMLElement).getByRole("link", { name: "Open it for my real customers" })).toHaveAttribute("href", "https://shop.test/ticks");
    cleanup();
    writeGuided(T, { at: "ready" });
    page();
    expect(screen.queryByRole("link", { name: "Open it for my real customers" })).toBeNull();
  });
  it("RESUME: closing the page on the prices question and coming back opens it again, with the names typed before", async () => {
    at("sell");
    fireEvent.change(screen.getByLabelText("Names, one per line"), { target: { value: "Haircut" } });
    await toPrices();
    cleanup();
    reload(); // a reload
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
  it("?q= opens that question (Today's checklist), whatever this device remembers", () => {
    writeGuided(T, { at: "hours" });
    page(guided(), guidedActions(), null, { q: "promises" });
    expect(title()).toBe("What must your assistant never say?");
  });
  it("opening it again after finishing keeps 'done' (it is not new again) and moving tells Today only once", async () => {
    const mark = vi.fn(async () => ({ ok: true }));
    writeLocal(T, { state: "done", step: 0 });
    page(guided(), guidedActions(), null, { progress: "done", mark });
    expect(title()).toBe("Welcome to Asha Silks");
    click("Next");
    click("Skip for now");
    expect(title()).toBe("Where is your business?");
    expect(readLocal(T).state).toBe("done");
    expect(mark).not.toHaveBeenCalled(); // already done: never "started" again
  });
  it("a new Owner: the first move tells Today 'started' once; the last screen tells 'done'; 'Set up later' tells 'skipped'", () => {
    const mark = vi.fn(async () => ({ ok: true }));
    page(guided(), guidedActions(), null, { mark });
    click("Next");
    click("Skip for now");
    expect(mark.mock.calls).toEqual([["started"]]);
    expect(readLocal(T).state).toBe("new");
    click("Set up later");
    expect(mark.mock.calls).toEqual([["started"], ["skipped"]]);
    cleanup();
    reload();
    window.localStorage.clear();
    const mark2 = vi.fn(async () => ({ ok: true }));
    at("ready", guided(), guidedActions());
    cleanup();
    page(guided(), guidedActions(), null, { mark: mark2, q: "ready" });
    fireEvent.click(screen.getByRole("link", { name: "Go to Today" }));
    expect(mark2).toHaveBeenCalledWith("done");
    expect(readLocal(T).state).toBe("done");
  });
  it("the first screen has ONE place for the 'one go' start (OneGoStart), drawn only when given", () => {
    page();
    expect(document.querySelector('[data-slot="onego-start"]')).toBeNull();
    cleanup();
    page(guided(), guidedActions(), null, { start: <p>one go</p> });
    expect(within(document.querySelector('[data-slot="onego-start"]') as HTMLElement).getByText("one go")).toBeInTheDocument();
  });
  it("controls of the guided questions are 44 px or more, and the progress fits at 390 px (the dots share the row)", () => {
    at("prices", guided(), guidedActions(), { names: [{ name: "Facial", id: "33333333-3333-4333-8333-333333333332", saved: false }] });
    for (const b of screen.getAllByRole("button")) expect(b.className, b.textContent ?? "").toMatch(/min-h-11|size-11|min-h-12|size-12|h-11|h-12/);
    for (const i of screen.getAllByRole("textbox")) expect(i.className).toMatch(/min-h-12/);
    for (const li of screen.getByRole("list", { name: "Setup progress" }).querySelectorAll("li")) expect(li.className).toMatch(/flex-1/);
  });
});

describe("guided setup v1: a textile shop", () => {
  it("a catalogue shop still gets the saree step after the hours (its own chunk), and the first-run setup's memory hears about it", () => {
    const facts = guided({ sell: { style: "products", catalogue: true } });
    at("hours", facts);
    expect(title()).toBe("When are you open?");
    click("Skip for now");
    expect(title()).toBe("Add your first saree");
    expect(document.querySelector('input[type="file"]')).not.toBeNull();
    expect(readGuided(T).at).toBe("saree");
  });
  it("the first-run setup on Today keeps its own memory: the guided questions never change its step", async () => {
    const act = guidedActions();
    at("name", guided(), act);
    await saveAndGo();
    expect(readLocal(T).step).toBe(0);
    expect(readLocal(T).state).toBe("new");
  });
});

const act2 = (fn: () => void) => act(async () => fn());
