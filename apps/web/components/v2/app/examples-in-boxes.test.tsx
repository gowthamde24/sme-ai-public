import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: () => undefined, push: () => undefined, replace: () => undefined }), usePathname: () => "/", useSearchParams: () => new URLSearchParams() }));
// the sell sheet is its own lazy chunk on a real page; a unit test draws it at once
vi.mock("./sell/LazyWork", async () => {
  const { default: Work } = await import("./sell/SellWork");
  return { loadWork: async () => undefined, LazyWork: (p: Parameters<typeof Work>[0]) => <Work {...p} /> };
});

import { appDict } from "@/i18n/app";
import { wordsFor } from "@/i18n/app-words";
import { BUSINESS_LANGUAGES } from "@/lib/api/profile";
import { CALL_LANG_NAMES } from "@/lib/assistant/types";
import type { ContextState } from "@/lib/context/types";
import { buildEntry } from "@/lib/sell/forms";
import type { SellForm, SellStyle } from "@/lib/sell/types";
import type { TalkTrainingState } from "@/lib/talk-training/types";

import { AboutBusiness } from "./assistant/AboutBusiness";
import type { Post, PostBody } from "./assistant/context-post";
import { TalkTraining } from "./assistant/TalkTraining";
import { GreetingBox } from "./my-assistant/GreetingBox";
import { BusinessCardV6 } from "./settings/BusinessCardV6";
import { BusinessSimple } from "./settings/simple/BusinessSimple";
import { SellSection } from "./sell/SellSection";
import type { SellActions } from "./sell/types";

afterEach(cleanup);

const EX = { shop_name: "Example: Neelitara Sarees", town: "Example: Kanchipuram", address: "Example: 24, Weavers Street, near the temple" };
/** what a form would send: never an example */
const sent = (form: HTMLFormElement) => [...new FormData(form).values()].map(String);
const noExampleIn = (values: string[]) => expect(values.filter((v) => /Example:/.test(v))).toEqual([]);

describe("Settings > Business: the examples are placeholders, the labels stay, nothing extra is sent", () => {
  const words = wordsFor("en", ["jobs.set.", "settings.biz.", "sv6.", "set.f."], ["catalogue.v6.publish", "today.act.edit", "today.act.cancel"]);
  it("plain fields (SETTINGS_OPEN): the card's name, town and street address show the example; the values stay empty", async () => {
    const action = vi.fn(async () => ({ ok: true as const }));
    render(<BusinessSimple plain variant="card" words={words} action={action} name="" town="" languages={["en"]} choices={BUSINESS_LANGUAGES} canEdit canEditAddress address={{ line: null, area: null, pincode: null }} examples={EX} />);
    const name = screen.getByLabelText("Business name");
    expect(name).toHaveAttribute("placeholder", EX.shop_name);
    expect(name).toHaveValue("");
    expect(screen.getByLabelText("City or town")).toHaveAttribute("placeholder", EX.town);
    expect(screen.getByLabelText("Street address")).toHaveAttribute("placeholder", EX.address);
    expect(screen.getByLabelText("Street address")).toHaveValue("");
    const form = name.closest("form")!;
    noExampleIn(sent(form));
    fireEvent.change(screen.getByLabelText("City or town"), { target: { value: "Guntur" } });
    await act(async () => void fireEvent.submit(form));
    const fd = (action.mock.calls[0] as unknown as [unknown, FormData])[1];
    expect(fd.get("town")).toBe("Guntur");
    expect(fd.get("name")).toBe("");
    expect(fd.get("address_line")).toBe("");
    noExampleIn([...fd.values()].map(String));
  });
  it("the sentence form: the example is the pill's placeholder", () => {
    render(<BusinessSimple variant="card" words={words} action={vi.fn()} name="" town="" languages={["en"]} choices={BUSINESS_LANGUAGES} canEdit canEditAddress address={null} examples={EX} />);
    expect(document.querySelector('input[name="name"]')).toHaveAttribute("placeholder", EX.shop_name);
    expect(document.querySelector('input[name="town"]')).toHaveAttribute("placeholder", EX.town);
    expect(document.querySelector('input[name="address_line"]')).toHaveAttribute("placeholder", EX.address);
    expect(document.querySelector('input[name="name"]')).toHaveValue("");
  });
  it("without examples the old hints stay", () => {
    render(<BusinessSimple variant="card" words={words} action={vi.fn()} name="" town="" languages={["en"]} choices={BUSINESS_LANGUAGES} canEdit />);
    expect(document.querySelector('input[name="name"]')?.getAttribute("placeholder")).toBe(words["jobs.set.biz.ph.name"]);
  });
  it("the v6 Business card: Edit opens the fields with the examples as placeholders (muted colour), nothing extra sent", () => {
    render(<BusinessCardV6 words={words} name="" city={null} languages={["en"]} canEdit canEditAddress address={null} save={vi.fn(async () => ({ ok: true as const }))} examples={EX} />);
    fireEvent.click(screen.getByRole("button", { name: /Edit/ }));
    const name = screen.getByLabelText("Business name");
    expect(name).toHaveAttribute("placeholder", EX.shop_name);
    expect(name.className).toContain("placeholder:text-muted");
    expect(name).toHaveValue("");
    expect(screen.getByLabelText("City or town")).toHaveAttribute("placeholder", EX.town);
    expect(screen.getByLabelText("Street address")).toHaveAttribute("placeholder", EX.address);
    noExampleIn(sent(name.closest("form")!));
  });
});

describe("My assistant > About my business: the notes box", () => {
  // `callFit` (#1691) is written in without naming its type, so this compiles with and without #1691 merged
  const STATE = { notes: "", version: 1, updatedAt: "", updatedBy: null, prompts: [], usedBy: [], callFit: null } as ContextState;
  const NOTE = "Example: We sell silk and cotton sarees. Prices from 1,500.";
  it("shows the example as the placeholder AND as a small line under the box; what is saved is only what was typed", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const calls: PostBody[] = [];
    const post = (async (b: PostBody) => {
      calls.push(b);
      return b.op === "put" ? { ok: true, data: { ...STATE, notes: b.notes, version: b.version + 1 } } : { ok: true, data: STATE };
    }) as unknown as Post;
    render(<AboutBusiness words={wordsFor("en", ["ctx."])} initial={STATE} endpoint="/e" canEdit lang="en" sourcesHref="/s" post={post} example={NOTE} />);
    const box = screen.getByLabelText("Your notes");
    expect(box).toHaveAttribute("placeholder", NOTE);
    expect(box).toHaveValue("");
    const line = document.querySelector('[data-part="example-line"]');
    expect(line).toHaveTextContent(NOTE);
    expect(line?.className).toContain("text-muted");
    fireEvent.change(box, { target: { value: "We sell pavers." } });
    await act(async () => void (await vi.advanceTimersByTimeAsync(1300)));
    expect(calls).toEqual([{ op: "put", notes: "We sell pavers.", version: 1 }]);
    expect(document.querySelector('[data-part="example-line"]')).toHaveTextContent(NOTE); // still there while typing
    vi.useRealTimers();
  });
  it("a reader who may not change it gets no line", () => {
    render(<AboutBusiness words={wordsFor("en", ["ctx."])} initial={STATE} endpoint="/e" canEdit={false} lang="en" sourcesHref="/s" post={(async () => ({ ok: true, data: STATE })) as unknown as Post} example={NOTE} />);
    expect(document.querySelector('[data-part="example-line"]')).toBeNull();
  });
});

describe("Voice & tone: never-say, questions, question-and-answer examples, the greeting", () => {
  const DOC = { greeting: {}, address: "plain" as const, questions: [""], neverSay: [""], objections: [], examples: [{ a: "", b: "" }], sayLike: [], introduceAs: null };
  const STATE: TalkTrainingState = { training: DOC, defaults: { ...DOC, greeting: { te: "నమస్తే" } }, saved: false, rules: [], updatedAt: null };
  const EXS = { never_promise: "Example: free delivery", ask_customer: "Example: Is the saree for a wedding or daily wear?", faq_question: "Example: Can I exchange a saree?", faq_answer: "Example: Yes, within 7 days, with the bill." };
  it("each empty box has its example as a placeholder, the answer box also as a line; Save sends only what was typed", async () => {
    const save = vi.fn(async (d: unknown) => ({ ok: true as const, data: { ...STATE, saved: true, training: d as never } }));
    render(<TalkTraining initial={STATE} langNames={CALL_LANG_NAMES} canEdit securityHref="/s" actions={{ save, reset: vi.fn() }} examples={EXS} greetingExamples={{ te: "ఉదా: నమస్తే, నీలితార శారీస్." }} />);
    expect(screen.getByLabelText("Never say 1")).toHaveAttribute("placeholder", EXS.never_promise);
    expect(screen.getByLabelText("Question 1")).toHaveAttribute("placeholder", EXS.ask_customer); // what the assistant asks, not what a customer asks
    const ex = document.querySelector('[data-part="tt-examples"]') as HTMLElement;
    expect(within(ex).getByLabelText("The customer asks")).toHaveAttribute("placeholder", EXS.faq_question);
    expect(within(ex).getByLabelText("A good answer")).toHaveAttribute("placeholder", EXS.faq_answer);
    expect(within(ex).getByText(EXS.faq_answer)).toHaveAttribute("data-part", "example-line");
    // the greeting keeps the API's suggestion as its placeholder; the example is the line under it
    expect(screen.getByLabelText("Greeting")).toHaveAttribute("placeholder", "నమస్తే");
    expect(within(document.querySelector('[data-part="tt-greeting"]') as HTMLElement).getByText("ఉదా: నమస్తే, నీలితార శారీస్.")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Never say 1"), { target: { value: "lowest price" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(save).toHaveBeenCalledTimes(1));
    const doc = save.mock.calls[0][0] as typeof DOC;
    expect(doc.neverSay).toEqual(["lowest price"]);
    expect(doc.questions).toEqual([""]);
    expect(doc.examples).toEqual([{ a: "", b: "" }]);
    expect(JSON.stringify(doc)).not.toContain("Example:");
  });
});

describe("the greeting box (contenteditable): a drawn placeholder, never text in the box", () => {
  it("empty: the example is a data-example attribute drawn by CSS and a line under; the box's text stays empty", () => {
    const onChange = vi.fn();
    render(<GreetingBox id="g" label="Greeting" value="" lang="en" disabled={false} maxLength={300} pillText={(n) => n} onChange={onChange} example="Example: Namaste, Neelitara Sarees." />);
    const box = screen.getByRole("textbox", { name: "Greeting" });
    expect(box).toHaveAttribute("data-example", "Example: Namaste, Neelitara Sarees.");
    expect(box).toHaveAttribute("aria-placeholder", "Example: Namaste, Neelitara Sarees.");
    expect(box.textContent).toBe("");
    expect(box.className).toContain("empty:before:content-[attr(data-example)]");
    expect(document.querySelector('[data-part="example-line"]')).toHaveTextContent("Example: Namaste, Neelitara Sarees.");
    expect(onChange).not.toHaveBeenCalled();
  });
});

describe("What you sell: the name and price boxes", () => {
  const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("jobs.sell.") || k.startsWith("catalogue.colour.")));
  const actions = (): SellActions => ({
    save: vi.fn(async (style: SellStyle, id: string | null, form: SellForm[SellStyle]) => {
      const built = buildEntry(style, id ?? "5e110009-0000-4000-8000-000000000001", form, null, true);
      return built.ok ? { ok: true as const, data: { entry: built.entry, photosPath: null, note: null } } : { ok: false as const, kind: "invalid" as const, error: `refused: ${built.code}` };
    }),
    remove: vi.fn(),
    understand: vi.fn(),
    read: vi.fn(),
    readProducts: vi.fn(),
    readSheet: vi.fn(),
  }) as unknown as SellActions;
  it("the examples are placeholders; Save sends what was typed, never the example", async () => {
    const a = actions();
    render(<SellSection examples={{ say: "“Silk saree, 4,500 rupees.”", name: "Example: Silk saree with a small zari border", price: "Example: 4,500" }} style="products" entries={[]} words={words} base="/b" actions={a} live={false} ownerPrice paths={{ photos: null, sheet: null }} oldLinks={[]} />);
    fireEvent.click(screen.getByRole("button", { name: "Add a product" }));
    const dialog = await screen.findByRole("dialog", { name: "Add a product" });
    const name = within(dialog).getByLabelText("Name");
    expect(name).toHaveAttribute("placeholder", "Example: Silk saree with a small zari border");
    expect(name).toHaveValue("");
    const price = within(dialog).getByLabelText("Price in rupees");
    expect(price).toHaveAttribute("placeholder", "Example: 4,500");
    expect(price).toHaveValue("");
    fireEvent.change(name, { target: { value: "Red Kanchi silk" } });
    fireEvent.change(price, { target: { value: "9,000" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Red" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Save product" }));
    await waitFor(() => expect(a.save).toHaveBeenCalledTimes(1));
    const form = (a.save as ReturnType<typeof vi.fn>).mock.calls[0][2] as SellForm["products"];
    expect(form.name).toBe("Red Kanchi silk");
    expect(form.price).toBe("9,000");
    expect(JSON.stringify(form)).not.toContain("Example:");
  });
});
