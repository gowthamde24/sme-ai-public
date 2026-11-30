import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { wordsFor } from "@/i18n/app-words";
import type { Template } from "@/lib/api/whatsapp";

import { TemplatesList } from "./TemplatesList";
import type { TemplateActions } from "./wa-types";

afterEach(cleanup);
const WORDS = wordsFor("en", ["wa.", "apierr.", "problem.", "today.lang."], ["dta.btn.working"]);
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

describe.each([["plain rows", true], ["the table", false]])("New template (%s)", (_, plain) => {
  it("says what is wrong before anything is sent", () => {
    const a = acts();
    render(<TemplatesList plain={plain} words={WORDS} items={[tpl({ id: "1", name: "taken_name" })]} actions={a} />);
    open();
    save();
    expect(screen.getByText("Give the template a name.")).toBeInTheDocument();
    expect(screen.getByText("Write at least 10 characters.")).toBeInTheDocument();
    type("Name", "Taken Name");
    expect(screen.getByLabelText("Name")).toHaveValue("taken_name");
    expect(screen.getByText(/already have a template with this name/)).toBeInTheDocument();
    type("Message", "Your order is ready today.");
    expect(screen.getByText("Add {{1}} where the changing words go.")).toBeInTheDocument();
    expect(a.create).not.toHaveBeenCalled();
  });
});

describe("New template: saving and submitting", () => {
  it("saves a draft with what was typed, adds its row and says nothing has gone to WhatsApp", async () => {
    const a = acts();
    render(<TemplatesList plain words={WORDS} items={[]} actions={a} />);
    open();
    type("Name", "order_ready");
    type("Message", "Hello, ");
    const box = screen.getByLabelText("Message") as HTMLTextAreaElement;
    box.setSelectionRange(7, 7);
    fireEvent.click(screen.getByRole("button", { name: "Add {{1}}" }));
    type("Message", `${box.value}. Thank you for your order.`);
    save();
    await waitFor(() => expect(a.create).toHaveBeenCalledTimes(1));
    expect(a.create).toHaveBeenCalledWith({ id: expect.stringMatching(/^[0-9a-f-]{36}$/), name: "order_ready", language: "en", category: "utility", body: "Hello, {{1}}. Thank you for your order." });
    expect(await screen.findByText(/Saved as a draft. Nothing has gone to WhatsApp yet/)).toBeInTheDocument();
    const row = document.querySelector('[data-tpl="order_ready"]') as HTMLElement;
    expect(row).toHaveTextContent("Not sent yet");
    expect(within(row).getByText("order_ready")).toBeInTheDocument();
    expect(within(row).getByText("Hello, {{1}}. Thank you for your order.")).toBeInTheDocument();
    expect(a.submitOne).not.toHaveBeenCalled();
  });
  it("keeps what was typed when the name turns out to be used", async () => {
    render(<TemplatesList plain words={WORDS} items={[]} actions={acts({ create: vi.fn(async () => ({ ok: false as const, kind: "other" as const, code: "name_used", error: "You already have a template with this name in this language. Choose another name." })) })} />);
    open();
    type("Name", "order_ready");
    type("Message", "Hello, {{1}}. Thank you for your order.");
    save();
    expect(await screen.findByRole("alert")).toHaveTextContent("Choose another name");
    expect(screen.getByLabelText("Name")).toHaveValue("order_ready");
    expect(screen.getByLabelText("Message")).toHaveValue("Hello, {{1}}. Thank you for your order.");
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
