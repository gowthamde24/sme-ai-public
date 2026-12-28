import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import app from "@/i18n/strings/app.json";

import { GstQuestion, type GstOut } from "./GstQuestion";

afterEach(cleanup);
const words = new Proxy({} as Record<string, string>, { get: (_t, k: string) => k });
const result = (over: Record<string, unknown> = {}) => ({ ok: true as const, data: { preview: true, replaceAnswered: false, catalogue: 23, entries: 0, lists: 1, listPrices: 19, alreadyAnswered: 0, changed: null, ...over } }) as GstOut;
const show = (run = vi.fn(async () => result()), canSave = true) => render(<GstQuestion words={words} run={run as never} canSave={canSave} securityHref="/s" />);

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
    const run = vi.fn(async () => result());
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
