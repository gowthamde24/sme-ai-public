import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const nav = vi.hoisted(() => ({ push: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: nav.push, replace: vi.fn(), refresh: vi.fn() }) }));
// the New job sheet's one read (the shop's own examples): nothing unless a test says
const sheet = vi.hoisted(() => ({ load: vi.fn<(tenantId: string) => Promise<unknown>>(async () => ({ ok: true, data: null })) }));
vi.mock("@/app/app/tenants/[tenantId]/jobs/sheet-actions", () => ({ loadNewJobSheetAction: sheet.load }));

import { appDict } from "@/i18n/app";
import { expectNoSentenceForm } from "../../../../../test/helpers/no-sentence-form";
import { mockDraft, type TellDraft } from "@/lib/jobs/tell";

import { TellAssistant, type TellActions } from "./TellAssistant";

afterEach(cleanup);
beforeEach(() => {
  nav.push.mockClear();
  sheet.load.mockClear();
});
const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => /^(jobs\.(tell|kind|f|opt|new)\.)/.test(k)));
const BASE = "/app/tenants/t";
const SAY = "Call everyone who asks about a saree and book a visit";

function acts(over: Partial<TellActions> = {}): TellActions {
  return {
    describe: vi.fn(async (input) => ({ ok: true as const, data: mockDraft(input.text, input.mode) })),
    turnOn: vi.fn(async () => ({ ok: true as const, data: { jobId: "11111111-1111-4111-8111-111111111111", waiting: false, saved: true } })),
    ...over,
  };
}
const type = (text: string) => fireEvent.change(screen.getByRole("textbox"), { target: { value: text } });
const goOn = async (a: TellActions, text = SAY) => {
  render(<TellAssistant words={words} base={BASE} actions={a} />);
  type(text);
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  await screen.findByText("Here is what it understood");
};

describe("step 1: say it", () => {
  it("is a box, a language, three boxed choices, Continue and a template link", () => {
    const { container } = render(<TellAssistant words={words} base={BASE} actions={acts()} />);
    expect(screen.getByRole("textbox")).toBeInTheDocument();
    expect(screen.getByLabelText("Language")).toHaveValue("any");
    expect(screen.getAllByRole("option").map((o) => o.textContent)).toEqual(["Any language", "English", "తెలుగు", "हिन्दी", "ಕನ್ನಡ"]);
    const modes = screen.getAllByRole("radio");
    expect(modes.map((m) => m.textContent)).toEqual(["New enquiries, right nowReacts the moment someone asks.", "A list of peopleWorks through people who said yes.", "Incoming callsAnswers when people call you."]);
    expect(modes.map((m) => m.getAttribute("aria-checked"))).toEqual(["true", "false", "false"]);
    expect(screen.getByRole("link", { name: "Start from a template" })).toHaveAttribute("href", `${BASE}/jobs?new=1`);
    expect(screen.getByRole("button", { name: "Continue" })).toBeEnabled();
    expectNoSentenceForm(container);
    expect(container.textContent).not.toMatch(/₹|price/i);
  });
  it("with nothing read of the shop's business type: one neutral line in the box, no examples to tap, nothing rotates", () => {
    vi.useFakeTimers();
    try {
      render(<TellAssistant words={words} base={BASE} actions={acts()} loadIdeas={async () => []} />);
      act(() => void vi.advanceTimersByTime(9000));
      expect(screen.getByRole("textbox").getAttribute("placeholder")).toBe(words["jobs.tell.ph.1"]);
      expect(screen.queryByRole("list", { name: "Try one of these" })).toBeNull();
      expect(document.body.textContent).not.toMatch(/saree|చీర/i);
    } finally {
      vi.useRealTimers();
    }
  });
  it("the shop's own examples fill the empty box in turn and can be tapped into it; words in the box keep still", async () => {
    vi.useFakeTimers();
    try {
      const mine = ["Call every new patient enquiry right away", "Remind patients the day before their visit"];
      render(<TellAssistant words={words} base={BASE} actions={acts()} loadIdeas={async () => mine} />);
      await act(async () => void (await vi.advanceTimersByTimeAsync(0)));
      const seen = [screen.getByRole("textbox").getAttribute("placeholder")];
      act(() => void vi.advanceTimersByTime(4500));
      seen.push(screen.getByRole("textbox").getAttribute("placeholder"));
      expect(seen).toEqual(mine);
      expect(screen.getAllByRole("button").filter((b) => b.hasAttribute("data-idea")).map((b) => b.textContent)).toEqual(mine);
      fireEvent.click(screen.getByRole("button", { name: mine[1] }));
      expect(screen.getByRole("textbox")).toHaveValue(mine[1]);
      expect(document.activeElement).toBe(screen.getByRole("textbox"));
      act(() => void vi.advanceTimersByTime(9000));
      expect(screen.getByRole("textbox")).toHaveValue(mine[1]);
    } finally {
      vi.useRealTimers();
    }
  });
  it("by default the examples are the shop's job templates read through the New job sheet (the tenant is the last part of the address): the shop's kind of jobs, in the person's language", async () => {
    const t = (over: object) => ({ id: "x", kind: "followups", goal: "bring_customers_back", popular: true, season: "none", ask: { en: "Ask patients how they feel" }, ...over });
    sheet.load.mockResolvedValueOnce({ ok: true, data: { lang: "te", data: { own: { pack: "p", status: "draft", version: 1, templates: [t({ ask: { en: "Ask patients how they feel", te: "పేషెంట్లు ఎలా ఉన్నారో అడగండి" } }), t({ kind: "custom", ask: { en: "Tell patients the report is ready" } })] } } } });
    render(<TellAssistant words={words} base="/app/tenants/tenant-1" actions={acts()} />);
    await screen.findByRole("list", { name: "Try one of these" });
    expect(sheet.load).toHaveBeenCalledWith("tenant-1");
    expect(screen.getAllByRole("button").filter((b) => b.hasAttribute("data-idea")).map((b) => b.textContent)).toEqual(["పేషెంట్లు ఎలా ఉన్నారో అడగండి"]); // the kind nothing starts is not offered
  });
  it("a refused or failed read leaves the neutral line, never an error", async () => {
    sheet.load.mockRejectedValueOnce(new Error("down"));
    render(<TellAssistant words={words} base={BASE} actions={acts()} />);
    await act(async () => void (await Promise.resolve()));
    expect(screen.getByRole("textbox").getAttribute("placeholder")).toBe(words["jobs.tell.ph.1"]);
    expect(screen.queryByRole("alert")).toBeNull();
  });
  it("too little written: one plain sentence and nothing is asked", () => {
    const a = acts();
    render(<TellAssistant words={words} base={BASE} actions={a} />);
    type("ab");
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Write a little more about what you want done (at least 3 letters).");
    expect(a.describe).not.toHaveBeenCalled();
  });
  it("the chosen mode and language go with the words", async () => {
    const a = acts();
    render(<TellAssistant words={words} base={BASE} actions={a} />);
    type(SAY);
    fireEvent.click(screen.getByRole("radio", { name: /Incoming calls/ }));
    fireEvent.change(screen.getByLabelText("Language"), { target: { value: "te" } });
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    await waitFor(() => expect(a.describe).toHaveBeenCalledWith({ text: SAY, language: "te", mode: "incoming" }));
  });
});

describe("step 2: the draft as plain labelled fields", () => {
  it("shows Name, Who, When, What it does, Language, what it asks first and the hours, and one neutral line: nothing is switched on yet", async () => {
    const a = acts();
    await goOn(a);
    expect(screen.getByLabelText("Name")).toHaveValue("Quick responder");
    for (const label of ["Who", "What it does", "Language of the call", "What it asks first"]) expect(screen.getAllByText(label).length).toBeGreaterThan(0);
    expect(screen.getByLabelText("When it calls a new enquiry")).toHaveValue("right_away");
    expect(screen.getByLabelText("Calls start at")).toBeInTheDocument();
    expect(screen.getByLabelText("Calls stop at")).toBeInTheDocument();
    expect(screen.getByText("Everyone who asks about your business")).toBeInTheDocument();
    expect(document.querySelector('[data-part="tell-nothing"]')).toHaveTextContent("Nothing is switched on yet. It starts only when you turn it on.");
    expect(screen.getByRole("button", { name: "Looks right? Turn it on" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Change" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Cancel" })).toHaveAttribute("href", `${BASE}/jobs`);
    expect(a.turnOn).not.toHaveBeenCalled();
  });
  it("a field the assistant could not tell is marked 'I could not tell', and the job cannot be turned on until it is chosen", async () => {
    await goOn(acts());
    const language = screen.getByLabelText("Language of the call");
    expect(language.closest("[data-field]")).toHaveAttribute("data-unclear");
    expect(language).toHaveValue("");
    expect(within(language as HTMLElement).getByRole("option", { name: "I could not tell" })).toBeInTheDocument();
    expect(screen.getByText("I could not tell this one. Please choose it.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Looks right? Turn it on" })).toBeDisabled();
    expect(screen.getByText("A few things were not clear from what you said: language of the call. Please choose them yourself.")).toBeInTheDocument();
    fireEvent.change(language, { target: { value: "te" } });
    expect(language.closest("[data-field]")).not.toHaveAttribute("data-unclear");
    expect(screen.getByRole("button", { name: "Looks right? Turn it on" })).toBeEnabled();
  });
  it("is plain labelled fields: no fill-in-the-blank sentence anywhere", async () => {
    const { container } = render(<TellAssistant words={words} base={BASE} actions={acts()} />);
    type(SAY);
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    await screen.findByText("Here is what it understood");
    expectNoSentenceForm(container);
  });
  it("Turn it on: the normal start with the kind, the name and only the choices the owner saw; then the job's own page", async () => {
    const a = acts();
    await goOn(a);
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Saree calls" } });
    fireEvent.change(screen.getByLabelText("Language of the call"), { target: { value: "te" } });
    fireEvent.click(screen.getByRole("button", { name: "Looks right? Turn it on" }));
    await waitFor(() => expect(a.turnOn).toHaveBeenCalledWith({ kind: "speed_to_lead", name: "Saree calls", settings: { when: "right_away", language: "te", thank_you_whatsapp: false } }));
    await waitFor(() => expect(nav.push).toHaveBeenCalledWith(`${BASE}/jobs/11111111-1111-4111-8111-111111111111?started=1`));
  });
  it("Change goes back to the words (kept); nothing was started", async () => {
    const a = acts();
    await goOn(a);
    fireEvent.click(screen.getByRole("button", { name: "Change" }));
    expect(screen.getByRole("textbox")).toHaveValue(SAY);
    expect(a.turnOn).not.toHaveBeenCalled();
  });
  it("when the Owner's OK comes first: one neutral line, the button stays off, nothing opens", async () => {
    const a = acts({ turnOn: vi.fn(async () => ({ ok: true as const, data: { jobId: null, waiting: true, href: "/app/tenants/t/visits", saved: true } })) });
    render(<TellAssistant words={words} base={BASE} actions={a} />);
    type("answer my calls when I am busy");
    fireEvent.click(screen.getByRole("radio", { name: /Incoming calls/ }));
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    await screen.findByText("Here is what it understood");
    fireEvent.click(screen.getByRole("button", { name: "Looks right? Turn it on" }));
    expect(await screen.findByText(/^It needs your OK first\./)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open it and give your OK" })).toHaveAttribute("href", "/app/tenants/t/visits"); // where the OK is really given
    expect(screen.getByRole("button", { name: "Looks right? Turn it on" })).toBeDisabled();
    expect(nav.push).not.toHaveBeenCalled();
  });
});

describe("refusals in plain words", () => {
  it("429 ai_limit: the day's describing is used up, one sentence, nothing else changes", async () => {
    const a = acts({ describe: vi.fn(async () => ({ ok: false as const, kind: "rate_limited" as const, code: "ai_limit", error: "That is enough describing for today. Try again tomorrow, or start from a template." })) });
    render(<TellAssistant words={words} base={BASE} actions={a} />);
    type(SAY);
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("That is enough describing for today. Try again tomorrow, or start from a template.");
    expect(screen.getByRole("textbox")).toHaveValue(SAY);
  });
  it("not understood: one sentence that says what to do", async () => {
    render(<TellAssistant words={words} base={BASE} actions={acts()} />);
    type("asdf asdf asdf");
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("I could not match that to a team member we have. Say it another way, or start from a template.");
  });
  it("a kind we do not start from a description (custom) reads as not understood", async () => {
    const odd: TellDraft = { understood: true, templateId: "x_y", kind: "custom", goal: null, fields: [], unclear: [], nearest: [], unclearWords: null };
    render(<TellAssistant words={words} base={BASE} actions={acts({ describe: vi.fn(async () => ({ ok: true as const, data: odd })) })} />);
    type(SAY);
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("I could not match that");
  });
  it("a refusal when turning on is one sentence under the fields, and the fields stay", async () => {
    const a = acts({ turnOn: vi.fn(async () => ({ ok: false as const, kind: "forbidden" as const, error: "You are not allowed to do that." })) });
    await goOn(a);
    fireEvent.change(screen.getByLabelText("Language of the call"), { target: { value: "en" } });
    fireEvent.click(screen.getByRole("button", { name: "Looks right? Turn it on" }));
    expect(await screen.findByText("You are not allowed to do that.")).toBeInTheDocument();
    expect(screen.getByLabelText("Language of the call")).toHaveValue("en");
    expect(nav.push).not.toHaveBeenCalled();
  });
});
