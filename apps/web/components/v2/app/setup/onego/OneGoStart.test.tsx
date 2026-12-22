import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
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
const KNOWS = parseKnows({ available: true, reason: null, notes_fit: true, items: KNOWS_KEYS.map((key) => ({ key, known: key === "name_town", summary: null, data: key === "name_town" ? { name: "Sri Silks", town: "Dharmavaram" } : null })) }) as Knows;

function setup(answers: Record<string, unknown> = ALL, lang: (typeof LANGS)[number] = "en") {
  const draft = vi.fn<OneGoActions["draft"]>(async () => ({ ok: true, draft: draftOf(answers) }));
  const confirm = vi.fn<OneGoActions["confirm"]>(async () => ({ ok: true, knows: KNOWS }));
  const knows = vi.fn<OneGoActions["knows"]>(async () => KNOWS);
  const onDone = vi.fn();
  render(<OneGoStart base={BASE} lang={lang} words={wordsFor(lang, ONEGO_WORDS)} actions={{ draft, confirm, knows }} onDone={onDone} />);
  return { draft, confirm, knows, onDone };
}
const press = (name: string | RegExp) => fireEvent.click(screen.getByRole("button", { name }));
const tell = async (text = "We are Sri Silks") => {
  fireEvent.change(screen.getByLabelText("About your business"), { target: { value: text } });
  press("Write down my answers");
  await waitFor(() => expect(document.querySelector('[data-part="onego-ask"]')).not.toBeNull());
};
const field = () => document.querySelector('[data-part="onego-ask"]')?.getAttribute("data-field");
const at = (f: string) => waitFor(() => expect(field()).toBe(f));
const value = () => document.querySelector('[data-part="value"]')?.textContent;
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
    for (const code of ["nothing_found", "model_unavailable", "rate_limited"] as const) {
      draft.mockResolvedValueOnce({ ok: false, code });
      fireEvent.change(screen.getByLabelText("About your business"), { target: { value: "hmm" } });
      press("Write down my answers");
      await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent((app as Record<string, { en: string }>)[`og.err.${code}`].en));
      expect(screen.getByLabelText("About your business")).toHaveValue("hmm");
    }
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
    await at("name");
    expect(postFile).toHaveBeenLastCalledWith(`${BASE}/setup-draft?ending=jpg&language=en`, card, "application/octet-stream");
    expect(value()).toBe("Card Shop");
  });
});

describe("confirming", () => {
  it("asks one field at a time in the fixed order, both price kinds, the focus on each question, and ends with what the assistant knows", async () => {
    const { confirm, knows, onDone } = setup();
    await tell();
    const seen: string[] = [];
    for (const f of ORDER) {
      await at(f);
      seen.push(`${f}: ${value()}`);
      expect(document.activeElement).toBe(screen.getByRole("heading", { level: 2 }));
      expect(screen.getByText(`You said: “words of ${f}”`)).toBeInTheDocument();
      press("Yes, correct");
    }
    await screen.findByText("Answers saved: 9");
    expect(seen).toEqual(["name: Sri Silks", "town: Dharmavaram", "address_line: 12, Main Road", "hours: Mon–Sat 09:00–19:00Sun Closed", "items: SareeBlouse", "price_ranges: Saree: ₹500 to ₹15,000", "prices: Blouse: ₹450", "never_promise: same-day delivery", "call_back_person: Ravi"]);
    expect(confirm.mock.calls.map(([c]) => [c.draftId, c.field, c.value])).toEqual(ORDER.map((f) => ["d1", f, ALL[f]]));
    expect(document.querySelector('[data-part="knows-list"]')).not.toBeNull();
    expect(knows).not.toHaveBeenCalled(); // the last confirm read it already
    press("Finish");
    expect(onDone).toHaveBeenCalledOnce();
  });
  it("sends the edited value, not the drafted one", async () => {
    const { confirm } = setup({ name: "Sri Silk" });
    await tell();
    press("Change");
    const box = screen.getByLabelText("Business name");
    expect(box).toHaveValue("Sri Silk");
    await waitFor(() => expect(document.activeElement).toBe(box));
    fireEvent.change(box, { target: { value: "Sri Lakshmi Silks" } });
    press("Save");
    await at("town");
    expect(confirm).toHaveBeenCalledExactlyOnceWith({ draftId: "d1", field: "name", value: "Sri Lakshmi Silks" });
    expect(screen.getByRole("status")).toHaveTextContent("Saved: Business name");
  });
  it("a double press confirms once, also on Save", async () => {
    const { confirm } = setup({ name: "A", town: "B" });
    await tell();
    let done: (o: ConfirmOutcome) => void = () => {};
    confirm.mockReturnValueOnce(new Promise((r) => (done = r)));
    const yes = screen.getByRole("button", { name: "Yes, correct" });
    fireEvent.click(yes);
    fireEvent.click(yes);
    expect(field()).toBe("name"); // not on before the answer
    expect(screen.getByRole("status")).toBeEmptyDOMElement();
    await act(async () => done({ ok: true, knows: null }));
    await at("town");
    expect(confirm).toHaveBeenCalledTimes(1);
    press("Change");
    const form = screen.getByLabelText("Town").closest("form") as HTMLFormElement;
    fireEvent.submit(form);
    fireEvent.submit(form);
    await at("address_line");
    expect(confirm).toHaveBeenCalledTimes(2);
  });
  it("a failure keeps what was typed, says it is not saved, and lets the person try again or skip", async () => {
    const { confirm } = setup({ name: "A" });
    await tell();
    press("Change");
    fireEvent.change(screen.getByLabelText("Business name"), { target: { value: "Typed Name" } });
    confirm.mockResolvedValueOnce({ ok: false, code: "failed" });
    press("Save");
    expect(await screen.findByRole("alert")).toHaveTextContent("Not saved yet. That did not work.");
    expect(screen.getByLabelText("Business name")).toHaveValue("Typed Name");
    confirm.mockRejectedValueOnce(new Error("offline"));
    press("Save");
    await waitFor(() => expect(confirm).toHaveBeenCalledTimes(2));
    expect(await screen.findByRole("alert")).toHaveTextContent("Not saved yet.");
    expect(field()).toBe("name");
    press("Skip");
    await at("town");
  });
  it("an Admin on the owner's own field is told so and can go on", async () => {
    const { confirm } = setup({ name: "A" });
    await tell();
    expect(screen.queryByRole("button", { name: "Skip" })).toBeNull();
    confirm.mockResolvedValueOnce({ ok: false, code: "forbidden_field" });
    press("Yes, correct");
    expect(await screen.findByRole("alert")).toHaveTextContent("Only the owner can save this answer.");
    press("Skip");
    await at("town");
  });
  it("an expired draft goes back with the text; the typed answer comes back, the saved one is not asked again", async () => {
    const { draft, confirm } = setup({ name: "A", town: "B" });
    await tell("my own words");
    press("Yes, correct");
    await at("town");
    press("Change");
    fireEvent.change(screen.getByLabelText("Town"), { target: { value: "Hindupur" } });
    confirm.mockResolvedValueOnce({ ok: false, code: "draft_expired" });
    press("Save");
    const box = await screen.findByLabelText("About your business");
    expect(box).toHaveValue("my own words");
    expect(screen.getByRole("alert")).toHaveTextContent("Too much time passed");
    expect(document.activeElement).toBe(screen.getByRole("heading", { level: 2 }));
    draft.mockResolvedValueOnce({ ok: true, draft: draftOf({ name: "A", town: "B" }, "d2") } satisfies DraftOutcome);
    press("Write down my answers");
    await at("town");
    expect(screen.getByLabelText("Town")).toHaveValue("Hindupur");
    press("Save");
    await at("address_line");
    expect(confirm).toHaveBeenLastCalledWith({ draftId: "d2", field: "town", value: "Hindupur" });
  });
  it("a field not told says so, and is filled in or skipped; nothing saved is said at the end", async () => {
    const { confirm, knows } = setup({ call_back_person: "Ravi" });
    await tell();
    expect(field()).toBe("name");
    expect(screen.getByText("You did not tell us this yet.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Yes, correct" })).toBeNull();
    press("Fill it in");
    press("Save");
    expect(screen.getByRole("alert")).toHaveTextContent("Write the answer first, or skip it.");
    for (const f of ["name", "town", "address_line", "hours", "items", "price_ranges", "never_promise"]) {
      await at(f);
      press("Skip");
    }
    await at("call_back_person");
    press("Change");
    press("Skip");
    expect(await screen.findByText("Nothing was saved this time.")).toBeInTheDocument();
    expect(confirm).not.toHaveBeenCalled();
    await waitFor(() => expect(document.querySelector('[data-part="knows-list"]')).not.toBeNull());
    expect(knows).toHaveBeenCalledOnce();
  });
  it("hours: a day is closed or opened, a day without times is refused by name", async () => {
    const { confirm } = setup({ hours: WEEK });
    await tell();
    for (const f of ["name", "town", "address_line"]) { await at(f); press("Skip"); }
    await at("hours");
    press("Change");
    const day = (d: string) => within(document.querySelector(`[data-day="${d}"]`) as HTMLElement);
    fireEvent.click(day("mon").getByLabelText("Closed"));
    expect(day("mon").queryByRole("combobox")).toBeNull();
    fireEvent.click(day("sun").getByLabelText("Closed"));
    press("Save");
    expect(screen.getByRole("alert")).toHaveTextContent("Sun: choose when you open");
    fireEvent.change(screen.getByLabelText("Sun: Opens"), { target: { value: "10:00" } });
    fireEvent.change(screen.getByLabelText("Sun: Closes"), { target: { value: "13:00" } });
    press("Save");
    await at("items");
    expect(confirm).toHaveBeenCalledExactlyOnceWith({ draftId: "d1", field: "hours", value: { ...WEEK, mon: null, sun: { open: "10:00", close: "13:00" } } });
  });
  it("prices are typed in rupees and sent in paise", async () => {
    const { confirm } = setup({ price_ranges: ALL.price_ranges });
    await tell();
    for (const f of ["name", "town", "address_line", "hours", "items"]) { await at(f); press("Skip"); }
    await at("price_ranges");
    press("Change");
    fireEvent.change(screen.getByLabelText("Up to, in rupees"), { target: { value: "20,000" } });
    press("Add one more");
    const last = within([...document.querySelectorAll("[data-row]")].at(-1) as HTMLElement);
    fireEvent.change(last.getByLabelText("Item"), { target: { value: "Blouse" } });
    fireEvent.change(last.getByLabelText("From, in rupees"), { target: { value: "450.50" } });
    press("Save");
    await at("never_promise");
    expect(confirm.mock.calls[0][0].value).toEqual([{ name: "Saree", from_paise: 50_000, up_to_paise: 2_000_000 }, { name: "Blouse", from_paise: 45_050, up_to_paise: 45_050 }]);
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
      for (const f of ORDER) {
        await at(f);
        clean();
        press(w["og.change"]);
        clean();
        press(w["og.save"]);
      }
      expect(await screen.findByText(w["og.done.unread"])).toBeInTheDocument();
      clean();
      view.unmount();
    }
  });
  it("each has four languages in its own script, the same placeholders, draft status, no brand name and no claim", () => {
    expect(og).toHaveLength(74);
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
