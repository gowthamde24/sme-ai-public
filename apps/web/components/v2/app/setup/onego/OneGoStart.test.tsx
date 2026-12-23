import { act, cleanup as cleanupAll, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const postFile = vi.hoisted(() => vi.fn());
vi.mock("../../cc/post", () => ({ postFile }));

import { wordsFor } from "@/i18n/app-words";
import { FORBIDDEN_CLAIMS } from "@/i18n/strings/forbidden";
import app from "@/i18n/strings/app.json";
import { KNOWS_KEYS, parseKnows, type Knows } from "@/lib/api/assistant-knows";
import { parseSetupDraft, REFUSALS, type SetupDraft } from "@/lib/api/setup-draft";

import { MAX_SETUP_FILE_BYTES, ONEGO_WORDS, ORDER, type ConfirmOutcome, type DraftOutcome, type OneGoActions } from "./logic";
import { OneGoStart } from "./OneGoStart";

const LANGS = ["en", "te", "hi", "kn"] as const;
const BASE = "/app/tenants/t1";
const h = { open: "09:00", close: "19:00" };
const WEEK = { mon: h, tue: h, wed: h, thu: h, fri: h, sat: h, sun: null };
const ALL: Record<string, unknown> = {
  name: "Sri Silks", town: "Dharmavaram", address_line: "12, Main Road", hours: WEEK, items: [{ name: "Saree" }, { name: "Blouse" }],
  price_ranges: [{ name: "Saree", from_paise: 50_000, up_to_paise: 1_500_000 }], prices: [{ name: "Blouse", paise: 45_000 }], never_promise: ["same-day delivery"], call_back_person: "Ravi",
};
const draftOf = (answers: Record<string, unknown>, id = "d1"): SetupDraft => {
  const d = parseSetupDraft({ draft_id: id, answers: Object.entries(answers).map(([field, value]) => ({ field, value, words: `words of ${field}` })), missing: [] });
  if (!d) throw new Error("fixture");
  return d;
};
/** What the assistant knows: the given things with their data. */
const knowing = (data: Partial<Record<(typeof KNOWS_KEYS)[number], unknown>>): Knows => parseKnows({ available: true, reason: null, notes_fit: true, items: KNOWS_KEYS.map((key) => ({ key, known: key in data, summary: null, data: data[key] ?? null })) }) as Knows;
const KNOWS = knowing({ name_town: { name: "Sri Silks", town: "Dharmavaram" } });

function setup(answers: Record<string, unknown> = ALL, before: Knows | null = null) {
  const draft = vi.fn<OneGoActions["draft"]>(async () => ({ ok: true, draft: draftOf(answers) }));
  const confirm = vi.fn<OneGoActions["confirm"]>(async () => ({ ok: true, knows: KNOWS }));
  const knows = vi.fn<OneGoActions["knows"]>(async () => before);
  const onDone = vi.fn();
  render(<OneGoStart base={BASE} lang="en" words={wordsFor("en", ONEGO_WORDS)} actions={{ draft, confirm, knows }} onDone={onDone} />);
  return { draft, confirm, knows, onDone };
}
const press = (name: string | RegExp) => fireEvent.click(screen.getByRole("button", { name }));
const tell = async (text = "We are Sri Silks") => {
  fireEvent.change(screen.getByLabelText("About your business"), { target: { value: text } });
  press("Write down my answers");
  await review();
};
const review = () => waitFor(() => expect(document.querySelector('[data-part="onego-review"]')).not.toBeNull());
const row = (f: string) => document.querySelector(`li[data-field="${f}"]`) as HTMLElement;
const inRow = (f: string) => within(row(f));
const told = () => [...document.querySelectorAll('[data-part="told"] > li')].map((l) => l.getAttribute("data-field"));
const untold = () => [...document.querySelectorAll('[data-part="untold"] li[data-field]')].map((l) => l.getAttribute("data-field"));
const value = (f: string) => row(f).querySelector('[data-part="value"]')?.textContent;
const SAVE = "All correct, save";
const edit = (f: string, label: string, text: string) => {
  fireEvent.click(inRow(f).getByRole("button", { name: /^(Change|Add):/ }));
  fireEvent.change(inRow(f).getByLabelText(label), { target: { value: text } });
};
const useIt = (f: string) => fireEvent.click(inRow(f).getByRole("button", { name: "Use this answer" }));
beforeEach(() => postFile.mockReset());

describe("telling", () => {
  it("sends the text in the person's language; an empty box is refused here", async () => {
    const { draft } = setup();
    press("Write down my answers");
    expect(screen.getByRole("alert")).toHaveTextContent("Type or speak a few words first.");
    expect(draft).not.toHaveBeenCalled();
    await tell("  We are Sri Silks ");
    expect(draft).toHaveBeenCalledExactlyOnceWith({ text: "We are Sri Silks", language: "en" });
  });
  it("a refusal is said in words and the text stays", async () => {
    const { draft } = setup();
    for (const code of ["nothing_found", "model_unavailable", "rate_limited", "run_limit_reached", "waiting_for_whatsapp", "workspace_read_only", "signed_out"] as const) {
      draft.mockResolvedValueOnce({ ok: false, code });
      fireEvent.change(screen.getByLabelText("About your business"), { target: { value: "hmm" } });
      press("Write down my answers");
      await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent((app as Record<string, { en: string }>)[`og.err.${code}`].en));
      expect(screen.getByLabelText("About your business")).toHaveValue("hmm");
    }
    expect(screen.getByRole("link", { name: "Sign in again" })).toHaveAttribute("target", "_blank"); // beside this page, not in place of it
  });
  it("a double press asks for one draft; a call that breaks is said too", async () => {
    const { draft } = setup();
    let fail: (e: Error) => void = () => {};
    draft.mockReturnValueOnce(new Promise((_, no) => (fail = no)));
    fireEvent.change(screen.getByLabelText("About your business"), { target: { value: "x" } });
    press("Write down my answers");
    press("Write down my answers");
    expect(draft).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("status")).toHaveTextContent("Reading it");
    await act(async () => fail(new Error("offline")));
    expect(screen.getByRole("alert")).toHaveTextContent("That did not work.");
  });
  it("a file goes to our own route without its name; a refused one can be tried again", async () => {
    setup({ name: "Card Shop" });
    const pick = (f: File) => fireEvent.change(screen.getByLabelText("Photo of your price list or visiting card"), { target: { files: [f] } });
    pick(new File(["x"], "notes.exe"));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("We cannot read this kind of file."));
    pick(new File([new Uint8Array(MAX_SETUP_FILE_BYTES + 1)], "big.pdf"));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("This file is too big."));
    expect(postFile).not.toHaveBeenCalled();
    postFile.mockResolvedValueOnce({ ok: false, code: "vision_unavailable" });
    const card = new File(["photo"], "Lakshmi private.jpg", { type: "image/jpeg" });
    pick(card);
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("We cannot read photos"));
    postFile.mockResolvedValueOnce({ ok: true, data: draftOf({ name: "Card Shop" }) });
    press("Try this file again");
    await review();
    expect(postFile).toHaveBeenLastCalledWith(`${BASE}/setup-draft?ending=jpg&language=en`, card, "application/octet-stream");
    expect(value("name")).toBe("Card Shop");
    expect(inRow("name").getByText("We read: “words of name”")).toBeInTheDocument();
  });
  it("text typed and then a photo: the person says which one is read", async () => {
    const { draft } = setup({ name: "A" });
    const box = screen.getByLabelText("About your business");
    fireEvent.change(box, { target: { value: "typed" } });
    const pick = () => fireEvent.change(screen.getByLabelText("Photo of your price list or visiting card"), { target: { files: [new File(["p"], "a.pdf")] } });
    pick();
    await waitFor(() => expect(document.activeElement).toBe(screen.getByText(/We can read only one of them/)));
    expect([postFile.mock.calls.length, draft.mock.calls.length]).toEqual([0, 0]);
    postFile.mockResolvedValueOnce({ ok: false, code: "file_unreadable" });
    press("Use the photo or file");
    await screen.findByRole("alert");
    expect(box).toHaveValue("typed");
    pick();
    press("Use what I typed");
    await review();
    expect(draft).toHaveBeenCalledExactlyOnceWith({ text: "typed", language: "en" });
    expect(postFile).toHaveBeenCalledOnce();
  });
});

describe("the review page", () => {
  it("shows every answer in the fixed order with the owner's words; one button confirms each once, in that order, and the last screen follows", async () => {
    const { confirm, knows, onDone } = setup();
    await tell();
    expect(told()).toEqual([...ORDER]);
    await waitFor(() => expect(document.activeElement).toBe(screen.getByRole("heading", { level: 2 }))); // the heading takes the focus in an effect after the screen changes: wait for it (a direct read was flaky on CI)
    expect(ORDER.map(value)).toEqual(["Sri Silks", "Dharmavaram", "12, Main Road", "Mon–Sat 09:00–19:00Sun Closed", "SareeBlouse", "Saree ₹500 to ₹15,000", "Blouse ₹450", "same-day delivery", "Ravi"]);
    for (const f of ORDER) expect(inRow(f).getByText(`You said: “words of ${f}”`)).toBeInTheDocument();
    expect([...document.querySelectorAll('[data-part="look"] button')].map((x) => x.textContent)).toEqual(["Please check the prices", "Please check what you sell", "Please check the open days and hours"]);
    confirm.mockResolvedValue({ ok: true, knows: KNOWS });
    press(SAVE);
    await screen.findByText("Answers saved: 9");
    expect(confirm.mock.calls.map(([c]) => [c.draftId, c.field, c.value])).toEqual(ORDER.map((f) => ["d1", f, ALL[f]]));
    expect(document.querySelector('[data-part="knows-list"]')).not.toBeNull();
    expect(knows).toHaveBeenCalledOnce(); // before the review; the last confirm read it again itself
    press("Finish");
    expect(onDone).toHaveBeenCalledOnce();
  });
  it("sends the edited value, not the drafted one", async () => {
    const { confirm } = setup({ name: "Sri Silk" });
    await tell();
    edit("name", "Business name", "Sri Lakshmi Silks");
    await waitFor(() => expect(document.activeElement).toBe(screen.getByLabelText("Business name")));
    useIt("name");
    expect(value("name")).toBe("Sri Lakshmi Silks");
    expect(inRow("name").getByText("You wrote this. Not saved yet.")).toBeInTheDocument();
    expect(confirm).not.toHaveBeenCalled();
    press(SAVE);
    await screen.findByText("Answers saved: 1");
    expect(confirm).toHaveBeenCalledExactlyOnceWith({ draftId: "d1", field: "name", value: "Sri Lakshmi Silks" });
  });
  it("a double press sends once, and nothing can be changed while it saves", async () => {
    const { confirm } = setup({ name: "A" });
    await tell();
    let done: (o: ConfirmOutcome) => void = () => {};
    confirm.mockReturnValueOnce(new Promise((r) => (done = r)));
    const all = screen.getByRole("button", { name: SAVE });
    fireEvent.click(all);
    fireEvent.click(all);
    expect(row("name").dataset.state).toBe("saving");
    fireEvent.click(inRow("town").getByRole("button", { name: "Add: Town" }));
    expect(screen.queryByLabelText("Town")).toBeNull();
    expect(screen.queryByText(/Answers saved/)).toBeNull();
    await act(async () => done({ ok: true, knows: null }));
    await screen.findByText("Answers saved: 1");
    expect(confirm).toHaveBeenCalledTimes(1);
  });
  it("one refusal does not stop the others; Try again sends only what is not saved", async () => {
    const { confirm } = setup({ name: "A", town: "Hindupur", call_back_person: "Ravi" });
    await tell();
    edit("town", "Town", "Kadiri");
    useIt("town");
    confirm.mockImplementation(async ({ field }) => (field === "town" ? { ok: false, code: "failed" } : { ok: true, knows: KNOWS }));
    press(SAVE);
    expect(await screen.findByRole("alert")).toHaveTextContent("Not saved: Town.");
    expect(["name", "town", "call_back_person"].map((f) => row(f).dataset.state)).toEqual(["saved", "failed", "saved"]);
    expect(row("town")).toHaveTextContent("Not saved yet. That did not work.");
    expect(value("town")).toBe("Kadiri");
    confirm.mockClear().mockRejectedValueOnce(new Error("offline")).mockResolvedValue({ ok: true, knows: KNOWS });
    press("Try again");
    await waitFor(() => expect(screen.getByRole("button", { name: "Try again" })).toHaveAttribute("aria-disabled", "false"));
    expect(row("town").dataset.state).toBe("failed");
    press("Try again");
    await screen.findByText("Answers saved: 3");
    expect(confirm.mock.calls.map(([c]) => [c.field, c.value])).toEqual([["town", "Kadiri"], ["town", "Kadiri"]]);
  });
  it("an Admin on the owner's own field is told so, and can finish without it: the last screen names it", async () => {
    const { confirm } = setup({ name: "A" });
    await tell();
    expect(screen.queryByRole("button", { name: "Finish without these" })).toBeNull();
    confirm.mockResolvedValueOnce({ ok: false, code: "forbidden_field" });
    press(SAVE);
    await screen.findByRole("alert");
    expect(row("name")).toHaveTextContent("Only the owner can save this answer.");
    press("Finish without these");
    expect(await screen.findByText("Nothing was saved this time.")).toBeInTheDocument();
    expect(screen.getByText("Not saved: Business name")).toBeInTheDocument();
  });
  it("a signed-out person keeps the page and everything typed", async () => {
    const { confirm } = setup({ town: "Hindupur" });
    await tell();
    edit("town", "Town", "Kadiri");
    useIt("town");
    confirm.mockResolvedValueOnce({ ok: false, code: "signed_out" });
    press(SAVE);
    expect(await screen.findByRole("link", { name: "Sign in again" })).toHaveAttribute("href", `/login?next=${encodeURIComponent(BASE)}`);
    expect(value("town")).toBe("Kadiri");
  });
  it("typing that was not taken over blocks the button and is named; a box only opened does not", async () => {
    const { confirm } = setup({ name: "A" });
    await tell();
    fireEvent.click(inRow("town").getByRole("button"));
    edit("name", "Business name", "Typed");
    press(SAVE);
    expect(screen.getByRole("alert")).toHaveTextContent("You are still writing here: Business name.");
    expect(confirm).not.toHaveBeenCalled();
    expect(screen.getByLabelText("Business name")).toHaveValue("Typed");
    fireEvent.click(inRow("name").getByRole("button", { name: "Cancel" }));
    expect(value("name")).toBe("A");
    press(SAVE);
    await screen.findByText("Answers saved: 1");
    expect(confirm.mock.calls.map(([c]) => c.value)).toEqual(["A"]);
  });
  it("what was not told is in its own group; it can be added, and a wrong answer taken out", async () => {
    const { confirm } = setup({ call_back_person: "Ravi" });
    await tell();
    expect(untold()).toEqual(["name", "town", "address_line", "hours", "items", "price_ranges", "never_promise"]);
    expect(screen.queryByRole("button", { name: "Skip" })).toBeNull();
    fireEvent.click(inRow("town").getByRole("button", { name: "Add: Town" }));
    useIt("town");
    expect(screen.getByRole("alert")).toHaveTextContent("Write the answer first");
    fireEvent.change(screen.getByLabelText("Town"), { target: { value: "5" } });
    useIt("town");
    expect(screen.getByRole("alert")).toHaveTextContent("Write the full name of the town");
    fireEvent.change(screen.getByLabelText("Town"), { target: { value: "Kadiri" } });
    useIt("town");
    expect(told()).toEqual(["town", "call_back_person"]);
    fireEvent.click(inRow("call_back_person").getByRole("button", { name: /^Change/ }));
    fireEvent.click(inRow("call_back_person").getByRole("button", { name: "Do not save this one" }));
    expect(told()).toEqual(["town"]);
    press(SAVE);
    await screen.findByText("Answers saved: 1");
    expect(confirm.mock.calls.map(([c]) => c.field)).toEqual(["town"]);
  });
  it("an odd drafted answer is not sent; its row says what is wrong", async () => {
    const { confirm } = setup({ call_back_person: "98480 12345" });
    await tell();
    press(SAVE);
    await screen.findByRole("alert");
    expect(row("call_back_person")).toHaveTextContent("Write only the person's name");
    expect(confirm).not.toHaveBeenCalled();
  });
  it("what is known already is not shown, unless something new was said", async () => {
    const before = knowing({ name_town: { name: "Sri Silks", town: "Dharmavaram" }, hours: WEEK, never_promise: { count: 2 }, sells: { count: 4 } });
    const { confirm } = setup({ name: "sri silks", town: "Hindupur", hours: WEEK, never_promise: ["free delivery"] }, before);
    await tell();
    expect(told()).toEqual(["town", "never_promise"]);
    expect(row("town")).toHaveTextContent("Changes what is saved now");
    expect(row("never_promise")).toHaveTextContent("Adds to what is saved now");
    expect(untold()).toEqual(["address_line", "price_ranges"]); // who calls back is optional: never "not told yet"
    confirm.mockResolvedValueOnce({ ok: true, knows: KNOWS }).mockResolvedValueOnce({ ok: false, code: "too_many" });
    press(SAVE);
    await screen.findByRole("alert");
    expect(row("never_promise")).toHaveTextContent("Too many, keep the most important ones.");
  });
  it("who calls back: the business type's default is never a saved value, and 'owner' or 'team' is never taken for a told name", async () => {
    setup({ call_back_person: "Ravi" }, knowing({ call_back: { name: "owner", choice: "owner", saved: false } }));
    await tell();
    expect(told()).toContain("call_back_person");
    expect(row("call_back_person")).not.toHaveTextContent("Changes what is saved now");
    expect(row("call_back_person")).toHaveTextContent("If a customer asks for a person, who calls back");
    cleanupAll();
    setup({ call_back_person: "Owner" }, knowing({ call_back: { name: "owner", choice: "owner", saved: true } }));
    await tell();
    expect(told()).toContain("call_back_person"); // a person called "Owner" is not the owner choice
    cleanupAll();
    setup({ name: "A" }, knowing({ call_back: { name: "team", choice: "team", saved: false } }));
    await tell();
    expect(untold()).not.toContain("call_back_person");
  });
  it("nothing new and nothing missing: straight to the last screen", async () => {
    const { confirm } = setup({ name: "Sri Silks" }, knowing({ name_town: { name: "Sri Silks", town: "D" }, address_map: { address_set: true, map_set: true }, hours: WEEK, sells: { count: 1 }, prices: { count: 1 }, never_promise: { count: 1 }, call_back: { name: "Ravi" } }));
    fireEvent.change(screen.getByLabelText("About your business"), { target: { value: "x" } });
    press("Write down my answers");
    expect(await screen.findByText("All of this was already saved.")).toBeInTheDocument();
    expect(confirm).not.toHaveBeenCalled();
  });
  it("an expired draft goes back with the text; the typed answer comes back, the saved one is not asked again", async () => {
    const { draft, confirm } = setup({ name: "A", town: "Bukkapatnam" });
    await tell("my own words");
    edit("town", "Town", "Hindupur");
    useIt("town");
    confirm.mockResolvedValueOnce({ ok: true, knows: null }).mockResolvedValueOnce({ ok: false, code: "draft_expired" });
    press(SAVE);
    const box = await screen.findByLabelText("About your business");
    expect(box).toHaveValue("my own words");
    expect(screen.getByRole("alert")).toHaveTextContent("Too much time passed");
    await waitFor(() => expect(document.activeElement).toBe(screen.getByRole("heading", { level: 2 }))); // the heading takes the focus in an effect after the screen changes: wait for it (a direct read was flaky on CI)
    draft.mockResolvedValueOnce({ ok: true, draft: draftOf({ name: "A", town: "Bukkapatnam" }, "d2") } satisfies DraftOutcome);
    press("Write down my answers");
    await review();
    expect(told()).toEqual(["town"]);
    expect(value("town")).toBe("Hindupur");
    press(SAVE);
    await screen.findByText("Answers saved: 2");
    expect(confirm).toHaveBeenLastCalledWith({ draftId: "d2", field: "town", value: "Hindupur" });
  });
  it("hours: a day is closed or opened, a day without times is refused by name", async () => {
    const { confirm } = setup({ hours: WEEK });
    await tell();
    fireEvent.click(inRow("hours").getByRole("button", { name: /^Change/ }));
    const day = (d: string) => within(document.querySelector(`[data-day="${d}"]`) as HTMLElement);
    fireEvent.click(day("mon").getByLabelText("Closed"));
    expect(day("mon").queryByRole("combobox")).toBeNull();
    fireEvent.click(day("sun").getByLabelText("Closed"));
    useIt("hours");
    expect(screen.getByRole("alert")).toHaveTextContent("Sun: choose when you open");
    fireEvent.change(screen.getByLabelText("Sun: Opens"), { target: { value: "10:00" } });
    fireEvent.change(screen.getByLabelText("Sun: Closes"), { target: { value: "13:00" } });
    useIt("hours");
    press(SAVE);
    await screen.findByText("Answers saved: 1");
    expect(confirm).toHaveBeenCalledExactlyOnceWith({ draftId: "d1", field: "hours", value: { ...WEEK, mon: null, sun: { open: "10:00", close: "13:00" } } });
  });
  it("prices are typed in rupees and sent in paise; one amount in a mixed list is one price, shown and sent", async () => {
    const { confirm } = setup({ price_ranges: ALL.price_ranges });
    await tell();
    fireEvent.click(inRow("price_ranges").getByRole("button", { name: /^Change/ }));
    fireEvent.change(screen.getByLabelText("Up to, in rupees"), { target: { value: "Rs 20,000/-" } });
    press("Add one more");
    const last = within([...document.querySelectorAll("[data-row]")].at(-1) as HTMLElement);
    fireEvent.change(last.getByLabelText("Item"), { target: { value: "Blouse" } });
    fireEvent.change(last.getByLabelText("From, in rupees"), { target: { value: "౪౫౦" } });
    useIt("price_ranges");
    expect(value("price_ranges")).toBe("Saree ₹500 to ₹20,000Blouse ₹450");
    // the second half of the row fails: only that half goes again
    confirm.mockResolvedValueOnce({ ok: true, knows: null }).mockResolvedValueOnce({ ok: false, code: "failed" });
    press(SAVE);
    await screen.findByRole("alert");
    expect(row("price_ranges").dataset.state).toBe("failed");
    press("Try again");
    await screen.findByText("Answers saved: 1");
    const ranges = ["price_ranges", [{ name: "Saree", from_paise: 50_000, up_to_paise: 2_000_000 }]];
    expect(confirm.mock.calls.map(([c]) => [c.field, c.value])).toEqual([["prices", [{ name: "Blouse", paise: 45_000 }]], ranges, ranges]);
  });
});

describe("in the guided setup (23 Dec)", () => {
  const mount = (answers: Record<string, unknown>, extra: { before?: Knows | null; profile?: { name: string; town: string } | null; onUnavailable?: () => void; itemsCut?: boolean; wire?: object; owner?: boolean } = {}) => {
    const d = parseSetupDraft({ draft_id: "d1", answers: Object.entries(answers).map(([field, value]) => ({ field, value, words: `words of ${field}` })), missing: [], ...(extra.itemsCut ? { items_cut: true } : {}), ...extra.wire });
    if (!d) throw new Error("fixture");
    const draft = vi.fn<OneGoActions["draft"]>(async () => ({ ok: true, draft: d }));
    const confirm = vi.fn<OneGoActions["confirm"]>(async () => ({ ok: true, knows: null }));
    const knows = vi.fn<OneGoActions["knows"]>(async () => extra.before ?? null);
    render(<OneGoStart base={BASE} lang="en" words={wordsFor("en", ONEGO_WORDS)} actions={{ draft, confirm, knows }} onDone={() => {}} profile={extra.profile ?? null} onUnavailable={extra.onUnavailable} owner={extra.owner} />);
    return { draft, confirm };
  };
  it("only the town missing: the name the page read is not asked again (the API knows 'name and town' only together); the town is", async () => {
    // the API's answer for a shop with a name and no town: name_town not known, no data
    const before = knowing({ hours: WEEK });
    mount({ name: "Sri Silks" }, { before, profile: { name: "Sri Silks", town: "" } });
    await tell();
    expect(told()).toEqual([]);
    expect(untold()).toContain("town");
    expect(untold()).not.toContain("name");
    cleanupAll();
    mount({ town: "Hindupur" }, { before, profile: { name: "Sri Silks", town: "" } });
    await tell();
    expect(told()).toEqual(["town"]);
    expect(untold()).not.toContain("name");
  });
  it("a name said differently from the page's still shows as a change", async () => {
    mount({ name: "Sri Lakshmi Silks" }, { profile: { name: "Sri Silks", town: "Dharmavaram" } });
    await tell();
    expect(told()).toEqual(["name"]);
    expect(row("name")).toHaveTextContent("Changes what is saved now");
  });
  it("an Admin's prices (C1 #1694: only the Owner sets an amount) get a plain sentence, the rest is saved, nothing breaks", async () => {
    const { confirm } = mount({ hours: WEEK, items: [{ name: "Saree" }], price_ranges: [{ name: "Saree", from_paise: 50_000, up_to_paise: 150_000 }, { name: "Blouse", from_paise: 45_000, up_to_paise: 45_000 }] });
    confirm.mockImplementation(async ({ field }) => (field === "prices" || field === "price_ranges" ? { ok: false, code: "forbidden_field" } : { ok: true, knows: null }));
    await tell();
    press(SAVE);
    await screen.findByRole("alert");
    expect(row("price_ranges")).toHaveTextContent("Only the owner can save this answer. Ask the owner to do it.");
    expect(row("hours").dataset.state).toBe("saved");
    expect(row("items").dataset.state).toBe("saved");
    // the mixed row stopped at its first half: the second was not sent after a refusal
    expect(confirm.mock.calls.map(([c]) => c.field)).toEqual(["hours", "items", "prices"]);
    press("Finish without these");
    expect(await screen.findByText("Answers saved: 2")).toBeInTheDocument();
  });
  it("a row whose prices all have one amount shows one price each and is sent as prices", async () => {
    const { confirm } = mount({ price_ranges: [{ name: "Saree", from_paise: 50_000, up_to_paise: 50_000 }] });
    await tell();
    expect(value("price_ranges")).toBe("Saree ₹500");
    expect(row("price_ranges")).not.toHaveTextContent(" to ");
    press(SAVE);
    await screen.findByText("Answers saved: 1");
    expect(confirm.mock.calls.map(([c]) => [c.field, c.value])).toEqual([["prices", [{ name: "Saree", paise: 50_000 }]]]);
  });
  it("items_cut: one short line says some things were left out; without it, nothing", async () => {
    mount({ items: [{ name: "Saree" }] }, { itemsCut: true });
    await tell();
    expect(document.querySelector('[data-part="items-cut"]')).toHaveTextContent("You named more than 50 things, so only the first 50 are here.");
    cleanupAll();
    mount({ items: [{ name: "Saree" }] });
    await tell();
    expect(document.querySelector('[data-part="items-cut"]')).toBeNull();
  });
  it("items_total (C1 #1709): with the cut, 'we kept the first 50 of {total}'; without it (an older API) the old line", async () => {
    mount({ items: [{ name: "Saree" }] }, { itemsCut: true, wire: { items_total: 73 } });
    await tell();
    expect(document.querySelector('[data-part="items-cut"]')).toHaveTextContent("We kept the first 50 of 73. You can add the rest later.");
    cleanupAll();
    mount({ items: [{ name: "Saree" }] }, { itemsCut: true, wire: { items_total: "73" } });
    await tell();
    expect(document.querySelector('[data-part="items-cut"]')).toHaveTextContent("You named more than 50 things");
  });
  it("owner_only (C1 #1709, an Admin): those rows say 'Only the owner can save this' before saving, have no Change or Add, and are never sent; the rest is saved", async () => {
    const { confirm } = mount({ name: "Sri Silks", hours: WEEK, price_ranges: [{ name: "Saree", from_paise: 50_000, up_to_paise: 150_000 }] }, { wire: { owner_only: ["name", "town", "address_line", "price_ranges", "prices", "never_promise", "call_back_person"] } });
    await tell();
    for (const f of ["name", "price_ranges"]) {
      expect(row(f).querySelector('[data-part="owner-only"]')).toHaveTextContent("Only the owner can save this answer.");
      expect(inRow(f).queryByRole("button", { name: /^(Change|Add):/ })).toBeNull();
    }
    expect(row("town").querySelector('[data-part="owner-only"]')).not.toBeNull(); // (untold, and the Owner's: no Add)
    expect(row("hours").querySelector('[data-part="owner-only"]')).toBeNull();
    press(SAVE);
    await screen.findByText("Answers saved: 1");
    expect(confirm.mock.calls.map(([c]) => c.field)).toEqual(["hours"]);
  });
  it("owner_only empty (the Owner) or missing (an older API): every row as before, a refusal is still the confirm's forbidden_field", async () => {
    const { confirm } = mount({ name: "Sri Silks", hours: WEEK }, { wire: { owner_only: [] } });
    await tell();
    expect(document.querySelector('[data-part="owner-only"]')).toBeNull();
    press(SAVE);
    await screen.findByText("Answers saved: 2");
    expect(confirm).toHaveBeenCalledTimes(2);
  });
  it("owner_only with ONLY the Owner's answers told (an Admin): nothing to send, and the last screen names them as not saved, as after a save", async () => {
    const { confirm } = mount({ name: "Sri Silks", price_ranges: [{ name: "Saree", from_paise: 50_000, up_to_paise: 150_000 }] }, { wire: { owner_only: ["name", "town", "address_line", "price_ranges", "prices", "never_promise", "call_back_person"] }, owner: false });
    await tell();
    press("Finish");
    await waitFor(() => expect(document.querySelector('[data-part="onego-done"]')).not.toBeNull());
    expect(confirm).not.toHaveBeenCalled();
    expect(screen.getByText(/^Not saved: /)).toHaveTextContent(/Not saved: .+, .+/);
  });
  it("items_skipped (C1 #1710): the last screen says some were left as they were (no number: one thing can be skipped as an item and as a price range), with a link to What you sell for the Owner only; none = no line", async () => {
    const { confirm } = mount({ items: [{ name: "Saree" }], price_ranges: [{ name: "Saree", from_paise: 50_000, up_to_paise: 150_000 }] });
    confirm.mockImplementation(async ({ field }) => ({ ok: true, knows: null, ...(field === "items" ? { skipped: 1 } : { skipped: 2 }) }));
    await tell();
    press(SAVE);
    const line = await waitFor(() => {
      const el = document.querySelector('[data-part="onego-skipped"]');
      expect(el).not.toBeNull();
      return el as HTMLElement;
    });
    expect(line).toHaveTextContent("Some items were already on your list, so we left them as they are. Change their prices in What you sell.");
    expect(line).not.toHaveTextContent(/\d/);
    expect(within(line).getByRole("link", { name: "Change their prices in What you sell." })).toHaveAttribute("href", `${BASE}/what-you-sell`);
    cleanupAll();
    // an Admin: the same line without "Change their prices" (only the Owner sets amounts)
    const admin = mount({ items: [{ name: "Saree" }] }, { owner: false });
    admin.confirm.mockResolvedValue({ ok: true, knows: null, skipped: 1 });
    await tell();
    press(SAVE);
    const adminLine = await waitFor(() => {
      const el = document.querySelector('[data-part="onego-skipped"]');
      expect(el).not.toBeNull();
      return el as HTMLElement;
    });
    expect(adminLine).toHaveTextContent(/^Some items were already on your list, so we left them as they are\.$/);
    expect(within(adminLine).queryByRole("link")).toBeNull();
    cleanupAll();
    mount({ items: [{ name: "Saree" }] });
    await tell();
    press(SAVE);
    await screen.findByText("Answers saved: 1");
    expect(document.querySelector('[data-part="onego-skipped"]')).toBeNull();
  });
  it("an API without the draft (unavailable) hands over to the page; with no page to tell, it is said here", async () => {
    const onUnavailable = vi.fn();
    const { draft } = mount({}, { onUnavailable });
    draft.mockResolvedValueOnce({ ok: false, code: "unavailable" });
    fireEvent.change(screen.getByLabelText("About your business"), { target: { value: "x" } });
    press("Write down my answers");
    await waitFor(() => expect(onUnavailable).toHaveBeenCalledOnce());
    expect(screen.queryByRole("alert")).toBeNull();
    cleanupAll();
    const second = mount({});
    second.draft.mockResolvedValueOnce({ ok: false, code: "unavailable" });
    fireEvent.change(screen.getByLabelText("About your business"), { target: { value: "x" } });
    press("Write down my answers");
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Telling it all in one go is not ready yet."));
  });
});

describe("the words", () => {
  const og = Object.entries(app as unknown as Record<string, Record<string, string> & { status: Record<string, string> }>).filter(([k]) => k.startsWith("og."));
  it("every language draws all screens with no raw key", async () => {
    for (const lang of LANGS) {
      const w = wordsFor(lang, ONEGO_WORDS);
      const view = render(<OneGoStart base={BASE} lang={lang} words={w} actions={{ draft: async () => ({ ok: true, draft: draftOf(ALL) }), confirm: async () => ({ ok: true, knows: null }), knows: async () => null }} onDone={() => {}} />);
      const clean = () => expect(view.container.textContent, lang).not.toMatch(/\b(og|knows|sv6)\.[a-z]/);
      clean();
      fireEvent.change(screen.getByLabelText(w["og.tell.label"]), { target: { value: "x" } });
      press(w["og.tell.go"]);
      await review();
      clean();
      for (const f of ORDER) fireEvent.click(row(f).querySelector("[data-part=open]") as HTMLElement);
      clean();
      press(w["og.all"]);
      expect(await screen.findByText(w["og.done.unread"])).toBeInTheDocument();
      clean();
      view.unmount();
    }
  });
  it("each has four languages in its own script, the same placeholders, draft status, no brand name and no claim", () => {
    expect(og).toHaveLength(107);
    const script = { te: /[\u0c00-\u0c7f]/, hi: /[\u0900-\u097f]/, kn: /[\u0c80-\u0cff]/ };
    const holes = (s: string) => [...s.matchAll(/\{\w+\}/g)].map(String).sort();
    for (const [k, v] of og) {
      expect(v.status, k).toEqual({ te: "draft", hi: "draft", kn: "draft" });
      for (const l of ["te", "hi", "kn"] as const) {
        expect(holes(v[l]), `${k} ${l}`).toEqual(holes(v.en));
        expect(v[l], `${k} ${l}`).toMatch(script[l]);
        for (const other of ["te", "hi", "kn"] as const) if (other !== l) expect(v[l], `${k} ${l}`).not.toMatch(script[other]);
      }
      expect(v.kn.replace(/\{\w+\}/g, ""), k).not.toMatch(/[A-Za-z]/); // Kannada letters for every word
      expect(JSON.stringify(v), k).not.toMatch(/stack ?19|sme-?ai/i);
      for (const [re] of FORBIDDEN_CLAIMS) expect(v.en, k).not.toMatch(re);
    }
    for (const code of REFUSALS) expect(og.some(([k]) => k === `og.err.${code}`), code).toBe(true);
    for (const f of ORDER) expect(og.some(([k]) => k === `og.f.${f}`), f).toBe(true);
  });
});
