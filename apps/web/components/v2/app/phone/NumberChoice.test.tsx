import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import * as React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import type { NumberType, PickNumber, SearchResult } from "@/lib/phone-picker/types";
import { expectNoSentenceForm } from "../../../../test/helpers/no-sentence-form";

import { makeT } from "../words";
import { NumberChoice } from "./NumberChoice";

const WORDS = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("pick.")));
const t = makeT(WORDS);
const N = (n: string, type: NumberType = "mobile"): PickNumber => ({ number: n, display: `+91 ${n.slice(3, 8)} ${n.slice(8)}`, type });
const MOBILE: PickNumber[] = ["+919478612345", "+919429492465", "+919786000111", "+919400000007"].map((n) => N(n));
const LAND: PickNumber[] = ["+914012345678", "+918012345678"].map((n) => N(n, "landline"));
afterEach(cleanup);

/** The caller as the pages are: it keeps the picked number and what Next does. */
function Host({ search, price = "₹499", types, onNext = vi.fn(), canNext = true }: { search: (type: NumberType, prefix: string, page: number) => Promise<SearchResult>; price?: string | null; types?: readonly NumberType[]; onNext?: (n: PickNumber | null) => void; canNext?: boolean }) {
  const [picked, setPicked] = React.useState<PickNumber | null>(null);
  return <NumberChoice t={t} search={search} types={types} price={price} picked={picked} onPick={setPicked} nextLabel="Next" onNext={() => onNext(picked)} canNext={canNext} idPrefix="t" />;
}
const search = () =>
  vi.fn(async (type: NumberType, prefix: string): Promise<SearchResult> => {
    const all = type === "mobile" ? MOBILE : LAND;
    return { ok: true, numbers: all.filter((n) => n.number.slice(3).startsWith(prefix)), page: 1, more: false };
  });

describe("Choose a number", () => {
  it("only landline in stock: \"Tell me when mobile numbers are available\" can be ticked (NUMBER_RENEWAL; C1: told once, then it turns itself off)", async () => {
    const s = vi.fn(async (type: NumberType): Promise<SearchResult> => ({ ok: true, numbers: type === "mobile" ? [] : LAND, page: 1, more: false }));
    const set = vi.fn(async () => true);
    render(<NumberChoice t={t} search={s} price="₹499" picked={null} onPick={vi.fn()} nextLabel="Next" onNext={vi.fn()} idPrefix="sa" stockAlert={{ on: false, set }} />);
    const box = await screen.findByRole("checkbox", { name: "Tell me when mobile numbers are available" });
    expect(box).not.toBeChecked();
    fireEvent.click(box);
    await waitFor(() => expect(set).toHaveBeenCalledWith(true));
    await waitFor(() => expect(box).toBeChecked());
  });
  it("out of stock (owner, 15 Dec 2026; C1: an empty list, never an error): mobile empty and landline in stock says so and opens Landline; both empty says try again later; Refresh asks again", async () => {
    let mobile: PickNumber[] = [];
    let land: PickNumber[] = LAND;
    const s = vi.fn(async (type: NumberType): Promise<SearchResult> => ({ ok: true, numbers: type === "mobile" ? mobile : land, page: 1, more: false }));
    render(<Host search={s} />);
    expect(await screen.findByText("Mobile numbers are not available right now. Landline numbers are, and work the same for your calls.")).toBeInTheDocument();
    expect(s).toHaveBeenCalledWith("landline", "", 1); // asked quietly
    expect(screen.getByText("Numbers come and go during the day. If you do not see one you like, refresh in a little while.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "See landline numbers" }));
    await screen.findByText("+91 40123 45678");
    expect(screen.getAllByRole("tab")[1]).toHaveAttribute("aria-selected", "true");
    land = [];
    fireEvent.click(screen.getByRole("tab", { name: "Mobile" }));
    expect(await screen.findByText("No numbers are available right now. Please try again in a little while.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "See landline numbers" })).toBeNull();
    mobile = MOBILE;
    const before = s.mock.calls.length;
    fireEvent.click(screen.getByRole("button", { name: "Refresh the list" }));
    await screen.findByText("+91 94786 12345");
    expect(s.mock.calls.length).toBeGreaterThan(before);
  });
  it("has the tabs Mobile | Landline (Mobile first and open), the digits box, rows with OUR price, and one Next that waits for a pick", async () => {
    const s = search();
    const { container } = render(<Host search={s} />);
    await screen.findByText("+91 94786 12345");
    const tabs = screen.getAllByRole("tab");
    expect(tabs.map((x) => x.textContent)).toEqual(["Mobile", "Landline"]);
    expect(tabs[0]).toHaveAttribute("aria-selected", "true");
    expect(s).toHaveBeenCalledWith("mobile", "", 1);
    expect(screen.getByRole("searchbox", { name: "Search digits, e.g. 786" })).toHaveAttribute("placeholder", "Search digits, e.g. 786");
    expect(screen.getAllByText("Mobile · ₹499 a month, from your credits")).toHaveLength(4);
    expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();
    expect(container.innerHTML).not.toMatch(/rounded-(full|xl|2xl)/); // sharp corners, no pills
    expectNoSentenceForm(container);
  });

  it("a price that is null still says the rent comes from the credits (never 'included in your plan'); the Landline tab is not drawn when only Mobile is offered", async () => {
    render(<Host search={search()} price={null} types={["mobile"]} />);
    await screen.findByText("+91 94786 12345");
    expect(screen.getAllByText("Mobile · monthly rent from your credits")).toHaveLength(4);
    expect(screen.queryByRole("tab")).toBeNull();
  });

  it("the Landline tab asks the server for landline numbers and lists them with their own type in the row", async () => {
    const s = search();
    render(<Host search={s} />);
    await screen.findByText("+91 94786 12345");
    fireEvent.click(screen.getByRole("tab", { name: "Landline" }));
    await waitFor(() => expect(s).toHaveBeenCalledWith("landline", "", 1));
    await screen.findByText("+91 40123 45678");
    expect(screen.getByRole("tab", { name: "Landline" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getAllByText("Landline · ₹499 a month, from your credits")).toHaveLength(2);
    expect(screen.queryByText("+91 94786 12345")).toBeNull();
  });

  it("the arrow keys move between the tabs (the tab in hand is the only tab stop)", async () => {
    const s = search();
    render(<Host search={s} />);
    await screen.findByText("+91 94786 12345");
    const [mobile, landline] = screen.getAllByRole("tab");
    expect(mobile).toHaveAttribute("tabindex", "0");
    expect(landline).toHaveAttribute("tabindex", "-1");
    fireEvent.keyDown(mobile, { key: "ArrowRight" });
    await waitFor(() => expect(s).toHaveBeenCalledWith("landline", "", 1));
    expect(screen.getByRole("tab", { name: "Landline" })).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(screen.getByRole("tab", { name: "Landline" }), { key: "ArrowLeft" });
    expect(screen.getByRole("tab", { name: "Mobile" })).toHaveAttribute("aria-selected", "true");
  });

  it("typing digits filters the listed numbers to those that CONTAIN them (786 finds 94786..., 97860...); no digits, no filter; letters are dropped", async () => {
    render(<Host search={search()} />);
    await screen.findByText("+91 94786 12345");
    const box = screen.getByRole("searchbox");
    fireEvent.change(box, { target: { value: "78a6" } });
    expect(box).toHaveValue("786");
    expect(screen.getAllByRole("radio")).toHaveLength(2);
    expect(screen.getByText("+91 94786 12345")).toBeInTheDocument();
    expect(screen.getByText("+91 97860 00111")).toBeInTheDocument();
    expect(screen.queryByText("+91 94294 92465")).toBeNull();
    fireEvent.change(box, { target: { value: "" } });
    expect(screen.getAllByRole("radio")).toHaveLength(4);
  });

  it("when nothing on the list has the digits it says so and offers to ask the server for numbers that start with them", async () => {
    const s = search();
    render(<Host search={s} />);
    await screen.findByText("+91 94786 12345");
    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "55" } });
    expect(screen.getByText("No number has these digits. Try fewer digits.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Look for more numbers with these digits" }));
    await waitFor(() => expect(s).toHaveBeenLastCalledWith("mobile", "55", 1));
    // emptying the box brings the plain list back
    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "" } });
    await waitFor(() => expect(s).toHaveBeenLastCalledWith("mobile", "", 1));
    await screen.findByText("+91 94786 12345");
  });

  it("the numbers are ONE real radio group: 44 px rows, one pick at a time, the arrow keys are the browser's; Next hands on the picked number", async () => {
    const onNext = vi.fn();
    const { container } = render(<Host search={search()} onNext={onNext} />);
    await screen.findByText("+91 94786 12345");
    const group = screen.getByRole("group", { name: "Numbers you can use" });
    const radios = within(group).getAllByRole("radio");
    expect(new Set(radios.map((r) => r.getAttribute("name"))).size).toBe(1);
    for (const row of container.querySelectorAll("[data-number]")) expect(row.className).toContain("min-h-11");
    expect(radios.every((r) => !(r as HTMLInputElement).checked)).toBe(true);
    fireEvent.click(radios[2]);
    expect(radios[2]).toBeChecked();
    fireEvent.click(radios[1]);
    expect(radios[1]).toBeChecked();
    expect(radios[2]).not.toBeChecked();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(onNext).toHaveBeenCalledWith(expect.objectContaining({ number: "+919429492465" }));
  });

  it("an Admin can look but not take: no Next, the sentence instead", async () => {
    render(<Host search={search()} canNext={false} />);
    await screen.findByText("+91 94786 12345");
    expect(screen.queryByRole("button", { name: "Next" })).toBeNull();
    expect(screen.getByText("Only the owner can pick the number.")).toBeInTheDocument();
  });

  it("shows six at a time and the rest with 'Show more numbers'", async () => {
    const many = Array.from({ length: 9 }, (_, i) => N(`+9194000000${String(10 + i)}`));
    await act(async () => {
      render(<Host search={vi.fn(async () => ({ ok: true as const, numbers: many, page: 1, more: false }))} />);
    });
    await screen.findByText("+91 94000 00010");
    expect(screen.getAllByRole("radio")).toHaveLength(6);
    fireEvent.click(screen.getByRole("button", { name: "Show more numbers" }));
    expect(screen.getAllByRole("radio")).toHaveLength(9);
  });
});

describe("the words", () => {
  it("the same Choose a number reads in Telugu, Hindi and Kannada with the price in the row", async () => {
    for (const lang of ["te", "hi", "kn"] as const) {
      const w = Object.fromEntries(Object.entries(appDict(lang) as Record<string, string>).filter(([k]) => k.startsWith("pick.")));
      render(<NumberChoice t={makeT(w)} search={search()} price="₹499" picked={null} onPick={() => undefined} nextLabel={w["pick.next"]} onNext={() => undefined} idPrefix={lang} />);
      await screen.findByText("+91 94786 12345");
      expect(screen.getByRole("searchbox")).toHaveAttribute("placeholder", w["pick.q"]);
      expect(screen.getAllByText(w["pick.row"].replace("{type}", w["pick.type.short.mobile"]).replace("{price}", "₹499")).length).toBeGreaterThan(0);
      cleanup();
    }
  });
});
