import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { wordsFor } from "@/i18n/app-words";
import type { Template } from "@/lib/api/whatsapp";

import { TemplatesList } from "./TemplatesList";
import type { TemplateActions } from "./wa-types";

// the form is a file of its own: here it is there at once (the real loading is checked below and in the build)
vi.mock("next/dynamic", async () => {
  const { NewTemplateForm } = await import("./NewTemplateForm");
  return { default: () => NewTemplateForm };
});
afterEach(cleanup);
const WORDS = wordsFor("en", ["wa.", "apierr.", "problem.", "today.lang."], ["dta.btn.working", "jobs.tb.s3.account", "jobs.tb.s3.today"]);
const ID = "99999999-9999-4999-8999-999999999999";
const tpl = (over: Partial<Template> = {}): Template => ({ id: ID, name: "order_ready", language: "en", purpose: "info", status: "draft", body: "Hello, {{1}}. Thank you for your order.", ...over }) as Template;
const acts = (over: Partial<TemplateActions> = {}): TemplateActions => ({
  create: vi.fn(async (input) => ({ ok: true as const, data: { templates: [tpl({ id: input.id, name: input.name, body: input.body })] } })),
  submitDrafts: vi.fn(),
  submitOne: vi.fn(async (id: string) => ({ ok: true as const, data: { templates: [tpl({ id, status: "submitted" })] } })),
  sync: vi.fn(),
  ...over,
});
const open = () => fireEvent.click(screen.getByRole("button", { name: "New template" }));
const type = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const save = () => fireEvent.click(screen.getByRole("button", { name: "Save draft" }));

const press = (name: string | RegExp) => fireEvent.click(screen.getByRole("button", { name }));
const box = () => screen.getByLabelText("Message") as HTMLTextAreaElement;
const preview = () => document.querySelector('[data-part="wa-bubble"]') as HTMLElement;
const sent = (a: TemplateActions) => (a.create as ReturnType<typeof vi.fn>).mock.calls[0][0];

describe.each([["plain rows", true], ["the table", false]])("New template (%s)", (_, plain) => {
  it("says what is wrong before anything is sent, one thing at a time, and never shows {{1}}", () => {
    const a = acts();
    const { container } = render(<TemplatesList plain={plain} words={WORDS} items={[tpl({ id: "1", name: "taken_name" })]} actions={a} />);
    open();
    save();
    expect(screen.getByText("Write at least 10 characters.")).toBeInTheDocument();
    type("Name", "Taken Name");
    expect(screen.getByLabelText("Name")).toHaveValue("taken_name");
    expect(screen.getByText(/already have a template with this name/)).toBeInTheDocument();
    type("Message", "Your order is ready today.");
    expect(screen.getByText("The customer's name is missing.")).toBeInTheDocument();
    save();
    expect(a.create).not.toHaveBeenCalled();
    expect(container.textContent).not.toContain("{{");
    expect(box().value).not.toContain("{{");
  });
});

describe("New template: the blanks", () => {
  it("a button puts the customer's name where the caret is; the preview shows an example, the draft holds {{1}}", async () => {
    const a = acts();
    render(<TemplatesList plain words={WORDS} items={[]} actions={a} business="Asha Clinic" />);
    open();
    type("Message", "Hello , your report is ready.");
    box().focus();
    box().setSelectionRange(6, 6);
    fireEvent.select(box());
    press("Customer's name");
    expect(box()).toHaveValue("Hello [Customer's name], your report is ready.");
    expect(document.querySelectorAll('[data-part="blank-colours"] [data-blank="1"]')).toHaveLength(1);
    expect(preview()).toHaveTextContent("Hello Ravi, your report is ready.");
    expect(document.querySelector('[data-part="fix"]')).toBeNull();
    save();
    await waitFor(() => expect(a.create).toHaveBeenCalledTimes(1));
    expect(sent(a)).toEqual({ id: expect.stringMatching(/^[0-9a-f-]{36}$/), name: "my_message", language: "en", category: "utility", body: "Hello {{1}}, your report is ready." });
    expect(await screen.findByText(/Saved as a draft. Nothing has gone to WhatsApp yet/)).toBeInTheDocument();
    const row = document.querySelector('[data-tpl="my_message"]') as HTMLElement;
    expect(row).toHaveTextContent("Not sent yet");
    expect(row).toHaveTextContent("Hello Customer's name, your report is ready.");
    expect(a.submitOne).not.toHaveBeenCalled();
  });
  it("a box nobody touched gets the blank at the end; Backspace takes the whole blank; a pasted {{2}} becomes its word", () => {
    render(<TemplatesList plain words={WORDS} items={[]} actions={acts()} business="Asha Clinic" />);
    open();
    press("Customer's name");
    expect(box()).toHaveValue("[Customer's name]");
    fireEvent.keyDown(box(), { key: "Backspace" });
    expect([box().selectionStart, box().selectionEnd]).toEqual([0, "[Customer's name]".length]);
    // a phone keyboard sends no such key: its own delete breaks the word, and the rest goes with it
    fireEvent.input(box(), { target: { value: "[Customer's name", selectionStart: 16, selectionEnd: 16 } });
    expect(box()).toHaveValue("");
    type("Message", "Hello from {{2}} today");
    expect(box()).toHaveValue("Hello from [Your business name] today");
    expect(preview()).toHaveTextContent("Hello from Asha Clinic today");
  });
  it("the visit's day alone: one tap adds the business name, and the message is complete", () => {
    render(<TemplatesList plain words={WORDS} items={[]} actions={acts()} business="Asha Clinic" />);
    open();
    type("Message", "Hello {{1}}, see you on {{3}}");
    expect(screen.getByText("The visit day and time needs your business name too.")).toBeInTheDocument();
    press("Add your business name");
    expect(preview()).toHaveTextContent("Hello Ravi, see you on Sat 09 Jan, 05:30 PM. Asha Clinic looks forward to seeing you.");
    expect(document.querySelector('[data-part="fix"]')).toBeNull();
  });
  it.each([
    ["Your order is ready.", "Add customer's name", "Hello [Customer's name], Your order is ready."],
    ["{{1}}, your order is ready.", "Add “Hello”", "Hello [Customer's name], your order is ready."],
    ["Your order is ready, {{1}}", "Add “Thank you.”", "Your order is ready, [Customer's name]. Thank you."],
    ["Hello {{1}} {{2}} is open.", "Add a comma", "Hello [Customer's name], [Your business name] is open."],
    ["Hello {{1}}, your {{9}}order is ready.", "Remove it", "Hello [Customer's name], your order is ready."],
  ])("one tap repairs %s", (from, button, to) => {
    render(<TemplatesList plain words={WORDS} items={[]} actions={acts()} />);
    open();
    type("Message", from);
    press(button);
    expect(box()).toHaveValue(to);
    expect(document.querySelector('[data-part="fix"]')).toBeNull();
  });
});

describe("New template: the ready examples", () => {
  it("a tap fills the box, the kind and a free name; the language follows; an offer is saved as marketing", async () => {
    const a = acts();
    render(<TemplatesList plain words={WORDS} items={[tpl({ name: "my_offer", language: "te" })]} actions={a} business="Asha Clinic" />);
    open();
    press("New arrivals or an offer");
    expect(screen.getByRole("radio", { name: /News or an offer/ })).toBeChecked();
    expect(screen.getByLabelText("Name")).toHaveValue("my_offer");
    type("Language", "te");
    expect(box().value).toMatch(/^నమస్తే \[Customer's name\] గారు/);
    expect(screen.getByLabelText("Name")).toHaveValue("my_offer_2");
    save();
    await waitFor(() => expect(a.create).toHaveBeenCalledTimes(1));
    expect(sent(a)).toMatchObject({ name: "my_offer_2", language: "te", category: "marketing", body: expect.stringContaining("నమస్తే {{1}} గారు, {{2}} లో") });
  });
  it("the person's own words come back after an example took their place", () => {
    render(<TemplatesList plain words={WORDS} items={[]} actions={acts()} />);
    open();
    type("Message", "My own words");
    press("Closed on a day");
    expect(screen.getByText("Change the day to yours before you save.")).toBeInTheDocument();
    press("Bring back my text");
    expect(box()).toHaveValue("My own words");
    expect(screen.queryByRole("button", { name: "Bring back my text" })).toBeNull();
  });
  it("own words that speak of an offer are proposed as an offer, and the person decides", () => {
    render(<TemplatesList plain words={WORDS} items={[]} actions={acts()} />);
    open();
    type("Message", "Hello {{1}}, 20% off this week.");
    expect(screen.getByRole("radio", { name: /News or an offer/ })).toBeChecked();
    fireEvent.click(screen.getByRole("radio", { name: /Information, not an offer/ }));
    expect(screen.getByRole("radio", { name: /Information, not an offer/ })).toBeChecked();
  });
  it("in Telugu the form starts in Telugu and every word is there", () => {
    const te = wordsFor("te", ["wa.", "apierr.", "problem.", "today.lang."], ["dta.btn.working", "jobs.tb.s3.account", "jobs.tb.s3.today"]);
    const { container } = render(<TemplatesList plain words={te} items={[]} actions={acts()} business="Asha Clinic" lang="te" />);
    fireEvent.click(document.querySelector('[data-part="new-template"]') as HTMLElement);
    fireEvent.click(document.querySelector('[data-example="visit"]') as HTMLElement);
    expect(preview()).toHaveTextContent("నమస్తే Ravi గారు, Asha Clinic లో మీ విజిట్ టైమ్: Sat 09 Jan, 05:30 PM.");
    expect(container.textContent).not.toMatch(/wa\.tpl\.|jobs\.tb\.|\{\{/);
  });
});

describe("New template: saving and submitting", () => {
  it("keeps what was typed when the name turns out to be used", async () => {
    render(<TemplatesList plain words={WORDS} items={[]} actions={acts({ create: vi.fn(async () => ({ ok: false as const, kind: "other" as const, code: "name_used", error: "You already have a template with this name in this language. Choose another name." })) })} />);
    open();
    type("Name", "order_ready");
    type("Message", "Hello, {{1}}. Thank you for your order.");
    save();
    expect(await screen.findByRole("alert")).toHaveTextContent("Choose another name");
    expect(screen.getByLabelText("Name")).toHaveValue("order_ready");
    expect(box()).toHaveValue("Hello, [Customer's name]. Thank you for your order.");
  });
  it("Submit to WhatsApp asks first, sends only that message, and shows it is waiting", async () => {
    const a = acts();
    render(<TemplatesList plain words={WORDS} items={[tpl(), tpl({ id: "2", name: "other_one" })]} actions={a} />);
    const row = () => document.querySelector('[data-tpl="order_ready"]') as HTMLElement;
    fireEvent.click(within(row()).getByRole("button", { name: "Submit to WhatsApp" }));
    expect(within(row()).getByText(/Send "Order ready" to WhatsApp for review\?/)).toBeInTheDocument();
    expect(a.submitOne).not.toHaveBeenCalled();
    fireEvent.click(within(within(row()).getByRole("group")).getByRole("button", { name: /Send|Submit/ }));
    await waitFor(() => expect(row()).toHaveTextContent("Waiting for WhatsApp"));
    expect(a.submitOne).toHaveBeenCalledExactlyOnceWith(ID);
    expect(within(row()).queryByRole("button", { name: "Submit to WhatsApp" })).toBeNull();
  });
  it("shows WhatsApp's own reason when it refuses", async () => {
    render(<TemplatesList plain words={WORDS} items={[tpl()]} actions={acts({ submitOne: vi.fn(async () => ({ ok: false as const, kind: "other" as const, code: "whatsapp_refused", error: "WhatsApp already has a template with this name. WhatsApp says: name exists" })) })} />);
    fireEvent.click(screen.getByRole("button", { name: "Submit to WhatsApp" }));
    fireEvent.click(within(screen.getByRole("group")).getByRole("button", { name: /Send|Submit/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("WhatsApp says: name exists");
  });
});

describe("New template: opening and closing", () => {
  it("'Not now' keeps what was typed for the next time; a saved form starts empty again", async () => {
    render(<TemplatesList plain words={WORDS} items={[]} actions={acts()} />);
    expect(document.querySelector('[data-part="new-template-form"]')).toBeNull();
    open();
    type("Message", "Hello {{1}}, your order is ready.");
    press("Not now");
    expect(box()).not.toBeVisible();
    open();
    expect(box()).toBeVisible();
    expect(box()).toHaveValue("Hello [Customer's name], your order is ready.");
    save();
    await screen.findByText(/Saved as a draft/);
    open();
    expect(box()).toHaveValue("");
  });
  it("opened with the page (?new=1): the form is there without a press", () => {
    render(<TemplatesList plain words={WORDS} items={[]} actions={acts()} startOpen />);
    expect(box()).toBeVisible();
    expect(screen.queryByRole("button", { name: "New template" })).toBeNull();
  });
});
