import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";

import { QuestionsNotAnswered, langOfText, type QuestionActions, type ShownQuestion } from "./QuestionsNotAnswered";

afterEach(cleanup);

const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("na.") || k.startsWith("tt.practice.") || k === "mya.k.pricelist.go"));
const Q = (n: number, over: Partial<ShownQuestion> = {}): ShownQuestion => ({ id: `00000000-0000-4000-8000-00000000000${n}`, question: `Question ${n}?`, topic: null, times: 1, askedAt: "2026-12-24T10:20:00Z", sources: ["call"], aboutPrice: false, note: null, when: "24 Dec, 3:50 pm", ...over });
const draw = (items: ShownQuestion[], over: Partial<React.ComponentProps<typeof QuestionsNotAnswered>> = {}, act: Partial<QuestionActions> = {}) => {
  const actions = { answer: vi.fn<QuestionActions["answer"]>(async (_id, answer) => ({ ok: true, data: { question: "", answer, calls: "yes" } })), notNeeded: vi.fn<QuestionActions["notNeeded"]>(async () => ({ ok: true, data: null })), ...act };
  render(<QuestionsNotAnswered words={words} initial={items} actions={actions} practice={null} language="te" priceListHref="/p" {...over} />);
  return actions;
};

describe("Questions I couldn't answer", () => {
  it("shows the customer's words, where and when, how often, and why an answered one is back", () => {
    draw([Q(1, { times: 3, sources: ["call", "whatsapp"], note: "answer_gone" }), Q(2, { aboutPrice: true })]);
    expect(screen.getByText("“Question 1?”")).toBeInTheDocument();
    expect(screen.getByText("On calls and WhatsApp · 24 Dec, 3:50 pm · asked 3 times")).toBeInTheDocument();
    expect(screen.getByText(/no longer in your notes/)).toBeInTheDocument();
    expect(screen.getAllByText(/from your price list only/)).toHaveLength(1);
    expect(screen.queryByText(/^Try it/)).toBeNull();
  });
  it("Save sends the answer once, takes the question off and says it is in the notes", async () => {
    const a = draw([Q(1), Q(2)]);
    const box = screen.getAllByLabelText("Your answer")[0];
    expect(screen.getAllByRole("button", { name: "Save" })[0]).toBeDisabled();
    fireEvent.change(box, { target: { value: "Yes, behind the shop." } });
    fireEvent.click(screen.getAllByRole("button", { name: "Save" })[0]);
    await screen.findByText(/Saved in your notes: “Question 1\?”/);
    expect(a.answer).toHaveBeenCalledExactlyOnceWith(Q(1).id, "Yes, behind the shop.");
    expect(screen.queryByText("“Question 1?”")).toBeNull();
    expect(screen.getByText("“Question 2?”")).toBeInTheDocument();
    expect(screen.getByRole("heading")).toHaveFocus();
  });
  it("a price that calls leave out is said, with the way to the price list", async () => {
    draw([Q(1)], {}, { answer: vi.fn<QuestionActions["answer"]>(async () => ({ ok: true, data: { question: "", answer: "Rs 400", calls: "price_list" } })) });
    fireEvent.change(screen.getByLabelText("Your answer"), { target: { value: "400" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await screen.findByText(/put this price in your price list too/);
    expect(screen.getByRole("link")).toHaveAttribute("href", "/p");
  });
  it("a refusal keeps what was typed", async () => {
    draw([Q(1)], {}, { answer: vi.fn<QuestionActions["answer"]>(async () => ({ ok: false, error: "notes_full" })) });
    fireEvent.change(screen.getByLabelText("Your answer"), { target: { value: "Yes" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Your notes are full.");
    expect(screen.getByLabelText("Your answer")).toHaveValue("Yes");
  });
  it("Not needed takes it off; the empty list and a list that could not be read say so", async () => {
    const a = draw([Q(1)]);
    fireEvent.click(screen.getByRole("button", { name: "Not needed" }));
    await screen.findByText(/^No open questions/);
    expect(a.notNeeded).toHaveBeenCalledWith(Q(1).id);
    cleanup();
    draw([], { down: true });
    expect(screen.getByText(/couldn't be loaded/)).toBeInTheDocument();
    expect(screen.queryByText(/^No open questions/)).toBeNull();
  });
  it("Try it asks one customer line, in the language it is typed in, and shows the answer or the reason", async () => {
    const practice = vi.fn().mockResolvedValueOnce({ ok: true, data: { reply: "అవును, ఉంది.", ended: false, handover: false } }).mockResolvedValueOnce({ ok: false, error: "busy" });
    draw([], { practice });
    fireEvent.change(screen.getByLabelText(/^Try it/), { target: { value: " क्या पार्किंग है? " } });
    fireEvent.click(screen.getByRole("button", { name: "Ask" }));
    await screen.findByText(/అవును, ఉంది/);
    expect(practice).toHaveBeenCalledWith("hi", [{ who: "customer", text: "क्या पार्किंग है?" }], null);
    fireEvent.click(screen.getByRole("button", { name: "Ask" }));
    await waitFor(() => expect(screen.getByText(/a lot of practice this hour/)).toBeInTheDocument());
    expect([langOfText("పార్కింగ్", "en"), langOfText("ಪಾರ್ಕಿಂಗ್", "en"), langOfText("parking", "kn")]).toEqual(["te", "kn", "kn"]);
  });
});
