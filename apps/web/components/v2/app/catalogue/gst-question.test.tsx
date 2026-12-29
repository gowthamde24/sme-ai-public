import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import app from "@/i18n/strings/app.json";

import { GstQuestion, type GstOut } from "./GstQuestion";

afterEach(cleanup);
const words = new Proxy({} as Record<string, string>, { get: (_t, k: string) => k });
const result = (over: Record<string, unknown> = {}) => ({ ok: true as const, data: { preview: true, replaceAnswered: false, catalogue: 23, entries: 0, lists: 1, listPrices: 19, alreadyAnswered: 0, changed: null, ...over } }) as GstOut;
const show = (run: ReturnType<typeof vi.fn> = vi.fn(async () => result()), canSave = true) => render(<GstQuestion words={words} run={run as never} canSave={canSave} securityHref="/s" />);

describe("the shop's GST question", () => {
  it("offers the three answers; the rate field only for 'GST is added'; Preview needs an answer", () => {
    show();
    expect(screen.getByRole("button", { name: "pl.gst.preview" })).toBeDisabled();
    expect(screen.getAllByRole("radio")).toHaveLength(3);
    expect(screen.queryByLabelText("pl.gst.rate")).toBeNull();
    fireEvent.click(screen.getByLabelText("pl.gst.a.extra"));
    expect(screen.getByLabelText("pl.gst.rate")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "pl.gst.preview" })).toBeEnabled();
  });
  it("previews first (nothing written), says what it would set, and Save comes only after", async () => {
    const run = vi.fn(async (i: { preview: boolean }) => (i.preview ? result() : result({ preview: false, changed: { catalogue: 23, entries: 0, lists: 1 } })));
    show(run);
    fireEvent.click(screen.getByLabelText("pl.gst.a.included"));
    expect(screen.queryByRole("button", { name: "pl.gst.save" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "pl.gst.preview" }));
    await waitFor(() => expect(run).toHaveBeenCalledWith({ preview: true, answer: "included", rate: "", replaceAnswered: false }));
    expect(await screen.findByText("pl.gst.will")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "pl.gst.save" }));
    await waitFor(() => expect(run).toHaveBeenLastCalledWith({ preview: false, answer: "included", rate: "", replaceAnswered: false }));
    expect(await screen.findByText("pl.gst.saved")).toBeInTheDocument();
  });
  it("changing the answer after a preview takes Save away until a new preview", async () => {
    show();
    fireEvent.click(screen.getByLabelText("pl.gst.a.included"));
    fireEvent.click(screen.getByRole("button", { name: "pl.gst.preview" }));
    await screen.findByRole("button", { name: "pl.gst.save" });
    fireEvent.click(screen.getByLabelText("pl.gst.a.none"));
    expect(screen.queryByRole("button", { name: "pl.gst.save" })).toBeNull();
  });
  it("the box for the answers already given is unticked; ticking it asks again with replaceAnswered true", async () => {
    const run = vi.fn(async (i: { replaceAnswered: boolean }) => result({ alreadyAnswered: 4, replaceAnswered: i.replaceAnswered, catalogue: i.replaceAnswered ? 27 : 23 }));
    show(run as never);
    fireEvent.click(screen.getByLabelText("pl.gst.a.none"));
    fireEvent.click(screen.getByRole("button", { name: "pl.gst.preview" }));
    const box = (await screen.findByLabelText("pl.gst.already")) as HTMLInputElement;
    expect(box.checked).toBe(false);
    fireEvent.click(box);
    await waitFor(() => expect(run).toHaveBeenLastCalledWith({ preview: true, answer: "none", rate: "", replaceAnswered: true }));
    fireEvent.click(await screen.findByRole("button", { name: "pl.gst.save" }));
    await waitFor(() => expect(run).toHaveBeenLastCalledWith({ preview: false, answer: "none", rate: "", replaceAnswered: true }));
  });
  it("a refused rate is said in words and nothing is shown to save", async () => {
    const run = vi.fn(async () => ({ ok: false as const, error: "rate" as const }));
    show(run as never);
    fireEvent.click(screen.getByLabelText("pl.gst.a.extra"));
    fireEvent.change(screen.getByLabelText("pl.gst.rate"), { target: { value: "12.25" } });
    fireEvent.click(screen.getByRole("button", { name: "pl.gst.preview" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("pl.gst.err.rate");
    expect(screen.queryByRole("button", { name: "pl.gst.save" })).toBeNull();
  });
  it("is read only for anyone but the Owner", () => {
    show(vi.fn(), false);
    expect(screen.getByText("pl.gst.owner")).toBeInTheDocument();
    expect(screen.queryAllByRole("radio")).toHaveLength(0);
  });
  it("says one list and one item in the singular: '1 item, 1 list with 19 prices'", async () => {
    const en = Object.fromEntries(Object.entries(app as unknown as Record<string, Record<string, string>>).filter(([k]) => k.startsWith("pl.gst.")).map(([k, v]) => [k, v.en]));
    render(<GstQuestion words={en} run={vi.fn(async () => result({ catalogue: 1, lists: 1, listPrices: 19 })) as never} canSave securityHref="/s" />);
    fireEvent.click(screen.getByLabelText("Yes, GST is included in my prices"));
    fireEvent.click(screen.getByRole("button", { name: "See what it will change" }));
    expect(await screen.findByText("This will set GST for: 1 item, 1 list with 19 prices.")).toBeInTheDocument();
  });
  it("and the plural otherwise, with one price in a list said as one price", async () => {
    const en = Object.fromEntries(Object.entries(app as unknown as Record<string, Record<string, string>>).filter(([k]) => k.startsWith("pl.gst.")).map(([k, v]) => [k, v.en]));
    render(<GstQuestion words={en} run={vi.fn(async () => result({ catalogue: 23, lists: 2, listPrices: 1 })) as never} canSave securityHref="/s" />);
    fireEvent.click(screen.getByLabelText("We do not charge GST"));
    fireEvent.click(screen.getByRole("button", { name: "See what it will change" }));
    expect(await screen.findByText("This will set GST for: 23 items, 2 lists with 1 price.")).toBeInTheDocument();
  });
  it("the rate stands directly under 'GST is added on top', not under the last answer", () => {
    show();
    fireEvent.click(screen.getByLabelText("pl.gst.a.extra"));
    const radios = screen.getAllByRole("radio");
    const extraRow = radios[1].closest("label") as HTMLElement;
    expect(extraRow.nextElementSibling?.textContent).toContain("pl.gst.rate");
    expect(radios[2].closest("label")?.previousElementSibling).toBe(extraRow.nextElementSibling);
  });
  it("after the shop has answered, the card folds to one line with a Change button, and Change opens it again", async () => {
    show(vi.fn(async (i: { preview: boolean }) => (i.preview ? result() : result({ preview: false, changed: { catalogue: 23, entries: 0, lists: 1 } }))) as never);
    fireEvent.click(screen.getByLabelText("pl.gst.a.extra"));
    fireEvent.change(screen.getByLabelText("pl.gst.rate"), { target: { value: "5" } });
    fireEvent.click(screen.getByRole("button", { name: "pl.gst.preview" }));
    fireEvent.click(await screen.findByRole("button", { name: "pl.gst.save" }));
    expect(await screen.findByText(/pl\.gst\.sum\.extra/)).toBeInTheDocument();
    expect(document.querySelector('[data-folded="yes"]')).not.toBeNull();
    expect(screen.queryAllByRole("radio")).toHaveLength(0);
    fireEvent.click(screen.getByRole("button", { name: "pl.gst.change" }));
    expect(screen.getAllByRole("radio")).toHaveLength(3);
  });
});

describe("the lazy GST card", () => {
  it("stands a same-height card in until the real one has loaded, then shows the question", async () => {
    const { GstLazy } = await import("./GstLazy");
    const { container } = render(<GstLazy words={words} run={vi.fn() as never} canSave securityHref="/s" />);
    expect(container.querySelector('[data-part="gst-loading"]')).not.toBeNull();
    expect(await screen.findAllByRole("radio")).toHaveLength(3);
    expect(container.querySelector('[data-part="gst-loading"]')).toBeNull();
  });
});

/* ---- Review of 29 Dec 2026 (each of these fails on 95f5c724c) ---- */
const sum = (over: Record<string, unknown> = {}) => ({ included: 0, extra: 0, none: 0, notAnswered: 0, unclear: 0, answer: null, ...over });
describe("the GST card tells the truth (MUST 1)", () => {
  const nothingToDo = () => result({ catalogue: 0, entries: 0, lists: 0, listPrices: 0 });
  it("Save is NOT offered when the preview would change nothing", async () => {
    show(vi.fn(async () => nothingToDo()));
    fireEvent.click(screen.getByLabelText("pl.gst.a.extra"));
    fireEvent.change(screen.getByLabelText("pl.gst.rate"), { target: { value: "18" } });
    fireEvent.click(screen.getByRole("button", { name: "pl.gst.preview" }));
    expect(await screen.findByText("pl.gst.nothing.waiting")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "pl.gst.save" })).toBeNull();
  });
  it("the card folds only after a REAL change; a save that changed nothing says so and stays open", async () => {
    const run = vi.fn(async (i: { preview: boolean }) => (i.preview ? result() : result({ preview: false, changed: { catalogue: 0, entries: 0, lists: 0 } })));
    show(run as never);
    fireEvent.click(screen.getByLabelText("pl.gst.a.none"));
    fireEvent.click(screen.getByRole("button", { name: "pl.gst.preview" }));
    fireEvent.click(await screen.findByRole("button", { name: "pl.gst.save" }));
    expect(await screen.findByText("pl.gst.nochange")).toBeInTheDocument();
    expect(document.querySelector('[data-folded="yes"]')).toBeNull();
    expect(screen.getAllByRole("radio")).toHaveLength(3);
  });
  it("shows the SAVED answer from the API's read: everything the same = folded with that answer", () => {
    render(<GstQuestion words={words} run={vi.fn() as never} canSave securityHref="/s" summary={sum({ extra: 23, answer: { kind: "extra", gstBps: 1800 } }) as never} />);
    const folded = document.querySelector('[data-folded="yes"]') as HTMLElement;
    expect(folded).not.toBeNull();
    expect(folded.textContent).toContain("pl.gst.sum.extra");
  });
  it("shows the counts when the saved prices differ, and the question open", () => {
    render(<GstQuestion words={words} run={vi.fn() as never} canSave securityHref="/s" summary={sum({ included: 12, extra: 8, notAnswered: 3, answer: null }) as never} />);
    expect(document.querySelector('[data-folded="yes"]')).toBeNull();
    expect(screen.getByText("pl.gst.counts")).toBeInTheDocument();
  });
  it("a blank question is still blank when nothing is saved (no summary line)", () => {
    render(<GstQuestion words={words} run={vi.fn() as never} canSave securityHref="/s" summary={sum({ notAnswered: 23 }) as never} />);
    expect(screen.queryByText("pl.gst.counts")).toBeNull();
    expect(document.querySelector('[data-folded="yes"]')).toBeNull();
  });
});

describe("'also change the ones already answered' (3) and a saved rate (4)", () => {
  const already = () => result({ alreadyAnswered: 4 });
  it("is unticked again for every new answer and every new rate", async () => {
    show(vi.fn(async () => already()));
    fireEvent.click(screen.getByLabelText("pl.gst.a.extra"));
    fireEvent.change(screen.getByLabelText("pl.gst.rate"), { target: { value: "18" } });
    fireEvent.click(screen.getByRole("button", { name: "pl.gst.preview" }));
    const box = (await screen.findByRole("checkbox")) as HTMLInputElement;
    fireEvent.click(box);
    await waitFor(() => expect((screen.getByRole("checkbox") as HTMLInputElement).checked).toBe(true));
    fireEvent.click(screen.getByLabelText("pl.gst.a.none")); // a new answer
    fireEvent.click(screen.getByRole("button", { name: "pl.gst.preview" }));
    expect(((await screen.findByRole("checkbox")) as HTMLInputElement).checked).toBe(false);
  });
  it("'Yes, included' has a rate field too ('needed for quotes')", () => {
    show();
    fireEvent.click(screen.getByLabelText("pl.gst.a.included"));
    expect(screen.getByLabelText("pl.gst.rate.quotes")).toBeInTheDocument();
  });
  it("'Yes, included' with the box ticked and no rate is refused here: a saved 5 % is never overwritten by nothing", async () => {
    const run = vi.fn(async () => already());
    show(run);
    fireEvent.click(screen.getByLabelText("pl.gst.a.included"));
    fireEvent.click(screen.getByRole("button", { name: "pl.gst.preview" }));
    fireEvent.click(await screen.findByRole("checkbox"));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("pl.gst.err.needs_rate"));
    expect(run).toHaveBeenCalledTimes(1); // only the first preview: the ticked one was never sent
  });
});

/* ---- Third look, 29 Dec 2026 (fails on 012a76f31) ---- */
describe("the card folds only when EVERY price has the answer (1)", () => {
  const saved = (already: number) => vi.fn(async (i: { preview: boolean }) => (i.preview ? result({ alreadyAnswered: already }) : result({ preview: false, alreadyAnswered: already, changed: { catalogue: 5, entries: 0, lists: 0 } })));
  const doIt = async (run: ReturnType<typeof vi.fn>) => {
    show(run);
    fireEvent.click(screen.getByLabelText("pl.gst.a.extra"));
    fireEvent.change(screen.getByLabelText("pl.gst.rate"), { target: { value: "18" } });
    fireEvent.click(screen.getByRole("button", { name: "pl.gst.preview" }));
    fireEvent.click(await screen.findByRole("button", { name: "pl.gst.save" }));
    await screen.findByText("pl.gst.saved");
  };
  it("10 prices already said 'included', 5 were open, the box was not ticked: the card does NOT fold to 'on top 18 %' for the whole shop", async () => {
    await doIt(saved(10));
    expect(document.querySelector('[data-folded="yes"]')).toBeNull();
  });
  it("nothing had an answer of its own: it folds", async () => {
    await doIt(saved(0));
    expect(document.querySelector('[data-folded="yes"]')).not.toBeNull();
  });
  it("with the page's read the card follows the NEXT read: mixed prices = open with the counts; every price the same = folded (also after a change under More)", () => {
    const mixed = sum({ included: 10, extra: 5, answer: null });
    const same = sum({ extra: 15, answer: { kind: "extra", gstBps: 1800 } });
    const view = render(<GstQuestion words={words} run={vi.fn() as never} canSave securityHref="/s" summary={mixed as never} />);
    expect(document.querySelector('[data-folded="yes"]')).toBeNull();
    expect(screen.getByText("pl.gst.counts")).toBeInTheDocument();
    view.rerender(<GstQuestion words={words} run={vi.fn() as never} canSave securityHref="/s" summary={same as never} />);
    expect(document.querySelector('[data-folded="yes"]')).not.toBeNull();
    view.rerender(<GstQuestion words={words} run={vi.fn() as never} canSave securityHref="/s" summary={mixed as never} />);
    expect(document.querySelector('[data-folded="yes"]')).toBeNull();
  });
});
