import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import { mockJobDetail } from "@/lib/jobs/detail-mock";
import { WORK_DONE_EVENT } from "@/lib/assistant-work/done-event";
import { MOCK_JOBS } from "@/lib/jobs/mock";

import { ASK_EVENT } from "../../today/ask/ask-event";
import { publishSession } from "../../today/ask/ask-store";
import type { AskSession } from "../../today/ask/use-ask-session";
import { JobPage } from "./JobPage";
import type { JobPageActions } from "./types";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));
vi.mock("./LazyJobLists", async () => ({
  JobPower: (await import("./JobPower")).JobPower,
  ...(await import("./JobLists")),
  FailureCard: (await import("./JobFailure")).FailureCard,
  JobRenameForm: (await import("./JobRenameForm")).JobRenameForm,
  SayChange: (await import("./SayChange")).SayChange,
  TryCard: (await import("./JobTry")).TryCard,
  WhoTalks: (await import("./WhoTalks")).WhoTalks,
}));

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});
const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("jobs.")));
const BASE = "/app/tenants/t";
const detailOf = (kind: string) => mockJobDetail(MOCK_JOBS.find((j) => j.kind === kind)!.id)!;
const patched = (over = {}) => ({ ok: true as const, data: { customName: null, enabled: true, status: "running" as const, says: null, ...over } });
const acts = (over: Partial<JobPageActions> = {}): JobPageActions => ({
  setEnabled: vi.fn(async (enabled: boolean) => ({ ok: true as const, data: { id: "x", enabled, status: enabled ? ("running" as const) : ("paused" as const) } })),
  rename: vi.fn(async (name: string) => patched({ customName: name === "" ? null : name, says: [{ language: "en", channel: "call" as const, text: `This is ${name}, the AI assistant of Neelambari Silks.` }] })),
  setSetting: vi.fn(async () => patched()),
  setFindsOut: vi.fn(async () => patched()),
  addFaq: vi.fn(async (question: string, answer: string) => ({ ok: true as const, data: { id: "new-1", question, answer } })),
  removeFaq: vi.fn(async (id: string) => ({ ok: true as const, data: { id } })),
  test: vi.fn(async (channel) => ({ ok: true as const, data: { channel, sent: false, minutesUsed: 0 } })),
  ...over,
});
const view = (kind = "speed_to_lead", a: JobPageActions | null = acts()) => render(<JobPage detail={detailOf(kind)} words={words} base={BASE} lang="en" ago={{ unit: "min", n: 9 }} actions={a} />);
const part = (name: string) => document.querySelector(`[data-part="${name}"]`) as HTMLElement;

describe("the member that answers calls (owner, 24 Dec 2026)", () => {
  const show = (over: Partial<Parameters<typeof JobPage>[0]> = {}) => render(<JobPage detail={detailOf("answer_calls")} words={words} base={BASE} lang="en" ago={null} actions={acts()} {...over} />);
  it("on and no call yet: 'Ready, waiting for calls', never 'Running' beside 'Has not run yet'", () => {
    show();
    expect(part("job-power")).toHaveTextContent("Ready, waiting for calls");
    expect(part("job-power")).not.toHaveTextContent(/Running|Has not run yet/);
  });
  it("'Change by saying it' opens the assistant with the words already written, and keeps what somebody was typing", () => {
    const setText = vi.fn();
    const heard = vi.fn();
    window.addEventListener(ASK_EVENT, heard);
    show({ greetingHref: "/g?section=voice" });
    expect(part("says-say")).toBeNull(); // no assistant to ask: no button that does nothing
    act(() => publishSession({ live: true, earlier: [], finished: 0, text: "", setText } as unknown as AskSession));
    fireEvent.click(screen.getByRole("button", { name: "Change by saying it" }));
    expect(setText).toHaveBeenCalledWith("Change what it says on calls: ");
    expect(heard).toHaveBeenCalledTimes(1);
    act(() => publishSession({ live: true, earlier: [], finished: 0, text: "Who called today?", setText } as unknown as AskSession));
    fireEvent.click(screen.getByRole("button", { name: "Change by saying it" }));
    expect(setText).toHaveBeenCalledTimes(1);
    act(() => publishSession(null));
    window.removeEventListener(ASK_EVENT, heard);
  });
  it("after a change by chat the page reads itself again and shows the new sentence", () => {
    const d = detailOf("answer_calls");
    const page = (detail: typeof d) => <JobPage detail={detail} words={words} base={BASE} lang="en" ago={null} actions={acts()} greetingHref="/g?section=voice" />;
    const { rerender, unmount } = render(page(d));
    act(() => void window.dispatchEvent(new Event(WORK_DONE_EVENT)));
    expect(refresh).toHaveBeenCalledTimes(1);
    rerender(page({ ...d, says: d.says.map((s) => ({ ...s, text: "Welcome, how can I help?" })) }));
    expect(part("bubble")).toHaveTextContent("Welcome, how can I help?");
    unmount();
    act(() => void window.dispatchEvent(new Event(WORK_DONE_EVENT)));
    expect(refresh).toHaveBeenCalledTimes(1);
  });
  it("after the first call: the last call's time", () => {
    show({ lastCall: "24 Dec, 6:14 pm" });
    expect(part("last-run")).toHaveTextContent("Last call: 24 Dec, 6:14 pm");
    expect(part("job-power")).not.toHaveTextContent("waiting for calls");
  });
  it("'Change' opens the greeting box in the language shown; without the right it is not there", () => {
    const greetingHref = `${BASE}/ai-team/training?section=voice&from=j1`;
    show({ greetingHref });
    const lang = detailOf("answer_calls").says[0].language;
    expect(within(part("job-says")).getByRole("link", { name: "Change" })).toHaveAttribute("href", `${greetingHref}&greeting=${lang}`);
    expect(part("says-fixed")).toBeNull();
    cleanup();
    show();
    expect(within(part("job-says")).queryByRole("link")).toBeNull();
  });
});

describe("the job page: the parts", () => {
  it("shows the name, what it does, the solid chip, the last run, the switch; When as plain labelled dropdowns (owner, 29 Nov: no sentences), at most four", () => {
    view();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Quick responder");
    expect(within(part("job-header")).getByText(/calls them within minutes/)).toBeInTheDocument();
    expect(part("job-header").querySelector(".jb-chip")).toHaveAttribute("data-tone", "info");
    expect(part("last-run")).toHaveTextContent("Last run 9 min ago");
    expect(screen.getByRole("switch", { name: "Quick responder" })).toHaveAttribute("aria-checked", "true");
    const when = part("job-when");
    expect(within(when).getByRole("combobox", { name: "Call new enquiries" })).toHaveValue("right_away");
    expect(within(when).getByRole("combobox", { name: "Calls start at" })).toHaveValue("09:30");
    expect(within(when).getByRole("combobox", { name: "Calls stop at" })).toHaveValue("19:00");
    expect(within(when).getByRole("combobox", { name: "If nobody answers, try again" })).toHaveValue("3");
    expect(when.querySelectorAll("select")).toHaveLength(4);
  });
  it("What it will do: the effect line and its three steps follow the chosen settings", async () => {
    view();
    const effect = part("effect");
    expect(effect).toHaveTextContent("Ravi fills your form at 8:15 pm → thank-you WhatsApp at 9 am → call at 9:30 am.");
    expect(effect.querySelectorAll("li")).toHaveLength(3);
    fireEvent.change(within(part("job-when")).getByRole("combobox", { name: "Calls start at" }), { target: { value: "10:30" } });
    expect(effect).toHaveTextContent("thank-you WhatsApp at 10 am → call at 10:30 am");
  });
  it("What it says: the preview has the business name and the AI line; the language choice is there; the fixed first line says so", () => {
    view();
    const says = part("job-says");
    expect(within(says).getByText(/the AI assistant of Neelambari Silks/)).toBeInTheDocument();
    // the language moved to the Who talks card (one place for it); the card is drawn for a job that talks
    expect(within(says).queryByRole("combobox", { name: "Language of the call" })).toBeNull();
    expect(within(part("who-talks")).getAllByRole("combobox")[0]).toHaveValue("te");
    // a call it makes opens with a standard line: no "Change", and the card says so; the assistant's box cannot change what calls say
    expect(within(says).queryByRole("link")).toBeNull();
    expect(part("says-fixed")).toHaveTextContent("This first line is fixed for the calls it makes.");
  });
  it("What it finds out (round ticks), FAQs, More choices as details, Results with the four solid chips", () => {
    view();
    expect(part("job-finds").querySelectorAll('input[type="checkbox"]')).toHaveLength(4);
    expect(part("job-finds").querySelectorAll("input:checked")).toHaveLength(3);
    expect(part("job-faqs").querySelectorAll("[data-faq]")).toHaveLength(2);
    const more = part("job-more");
    expect(more.tagName).toBe("DETAILS");
    expect(more).not.toHaveAttribute("open");
    expect(within(more).getByText("More choices")).toBeInTheDocument();
    const res = part("job-results");
    expect([...res.querySelectorAll("[data-number]")].map((n) => n.textContent)).toEqual(["38enquiries called", "27picked up", "9store visits booked"]);
    expect([...res.querySelectorAll("[data-result] .jb-chip")].map((c) => c.getAttribute("data-tone"))).toEqual(["done", "wait", "info"]);
    expect(res).toHaveTextContent("Visit booked, Saturday, 4 pm");
  });
  it("follow-ups, store visits and offers with no words (C1 #1709: says []) draw no What it says box at all", () => {
    for (const kind of ["followups", "store_visits", "offers"]) {
      const d = MOCK_JOBS.find((j) => j.kind === kind) ? detailOf(kind) : null;
      if (!d) continue;
      render(<JobPage detail={{ ...d, says: [] }} words={words} base={BASE} lang="en" ago={{ unit: "min", n: 9 }} actions={acts()} />);
      expect(part("job-says"), kind).toBeNull();
      cleanup();
    }
  });
  it("a job with no customers to talk to (the researcher) has no What it says and no Try it; a job with a name shows it", () => {
    view("researcher");
    expect(part("job-says")).toBeNull();
    expect(part("job-try")).toBeNull();
    cleanup();
    view("store_visits");
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Priya");
    expect(part("job-try")).not.toBeNull();
  });
  it("a failed job shows why and its fix; people who may only read cannot change anything", () => {
    view("followups");
    const f = part("job-failure");
    expect(f).toHaveTextContent("Why: WhatsApp only lets us write first");
    expect(within(f).getAllByRole("link", { name: "Send template" })).toHaveLength(2);
    expect(within(f).getByRole("link", { name: "Send template to all 2" })).toHaveAttribute("href", `${BASE}/integrations/whatsapp`);
    cleanup();
    view("speed_to_lead", null);
    expect(screen.queryByRole("switch")).toBeNull();
    expect(screen.queryByRole("button", { name: "Rename" })).toBeNull();
    for (const sel of document.querySelectorAll("select")) expect(sel).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Add a question" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Test call to my phone" })).toBeNull();
    expect(screen.getByText("Only the owner and admins can change this team member.")).toBeInTheDocument();
    cleanup();
    view("followups", null);
    expect(document.querySelector('[data-part="job-failure"] a')).toBeNull();
  });
});

describe("the job page: changing things", () => {
  it("a choice answers at once, is saved once, and is put back with the reason when it was refused", async () => {
    const a = acts();
    view("speed_to_lead", a);
    const sel = within(part("job-when")).getByRole("combobox", { name: "Call new enquiries" });
    fireEvent.change(sel, { target: { value: "after_15" } });
    expect(sel).toHaveValue("after_15");
    await waitFor(() => expect(a.setSetting).toHaveBeenCalledWith("response", "after_15"));
    cleanup();
    const bad = acts({ setSetting: vi.fn(async () => ({ ok: false as const, kind: "forbidden" as const, error: "You may not do this." })) });
    view("speed_to_lead", bad);
    const s2 = within(part("job-when")).getByRole("combobox", { name: "Call new enquiries" });
    fireEvent.change(s2, { target: { value: "after_5" } });
    expect(await within(part("job-when")).findByRole("alert")).toHaveTextContent("You may not do this.");
    expect(s2).toHaveValue("right_away");
  });
  it("a tick under What it finds out is saved; a toggle under More choices too", async () => {
    const a = acts();
    view("speed_to_lead", a);
    fireEvent.click(within(part("job-finds")).getByRole("checkbox", { name: "Colour or fabric they like" }));
    await waitFor(() => expect(a.setFindsOut).toHaveBeenCalledWith("fabric", true));
    fireEvent.click(within(part("job-more")).getByRole("checkbox", { name: "Tell me on WhatsApp when a store visit is booked" }));
    await waitFor(() => expect(a.setSetting).toHaveBeenCalledWith("notify_visit", false));
  });
  it("FAQs: add by typing (a short one is refused on the spot), remove with the cross", async () => {
    const a = acts();
    view("speed_to_lead", a);
    fireEvent.click(screen.getByRole("button", { name: "Add a question" }));
    fireEvent.click(screen.getByRole("button", { name: "Add" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Write a question and its answer.");
    expect(a.addFaq).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText("Question"), { target: { value: "Do you give discounts?" } });
    fireEvent.change(screen.getByLabelText("Answer"), { target: { value: "On festival days." } });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));
    await waitFor(() => expect(a.addFaq).toHaveBeenCalledWith("Do you give discounts?", "On festival days."));
    expect(await screen.findByText("Do you give discounts?")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Remove “Do you open on Sundays?”" }));
    await waitFor(() => expect(a.removeFaq).toHaveBeenCalledWith("faq-speed_to_lead-1"));
    expect(screen.queryByText("Do you open on Sundays?")).toBeNull();
  });
  it("a refused choice (422 setting_invalid) is put back and the setting it names in `fields` is marked", async () => {
    const bad = acts({ setSetting: vi.fn(async () => ({ ok: false as const, kind: "invalid" as const, error: "That choice was not accepted. Pick another one.", code: "setting_invalid", fields: ["from_hour"] })) });
    view("speed_to_lead", bad);
    const from = within(part("job-when")).getByRole("combobox", { name: "Calls start at" });
    fireEvent.change(from, { target: { value: "10:30" } });
    expect(await within(part("job-when")).findByRole("alert")).toHaveTextContent("That choice was not accepted. Pick another one.");
    expect(from).toHaveValue("09:30");
    expect(from).toHaveAttribute("aria-invalid", "true");
    expect(within(part("job-when")).getByRole("combobox", { name: "Calls stop at" })).not.toHaveAttribute("aria-invalid");
    expect(within(part("job-when")).getByRole("combobox", { name: "Call new enquiries" })).not.toHaveAttribute("aria-invalid");
  });
  it("FAQs: a refused answer (422 faq_not_allowed) is said inline and the form stays open; question and answer stop at 300 characters", async () => {
    const a = acts({ addFaq: vi.fn(async () => ({ ok: false as const, kind: "invalid" as const, error: "A team member's answer may not promise a price or a discount.", code: "faq_not_allowed" })) });
    view("speed_to_lead", a);
    fireEvent.click(screen.getByRole("button", { name: "Add a question" }));
    expect(screen.getByLabelText("Question")).toHaveAttribute("maxlength", "300");
    expect(screen.getByLabelText("Answer")).toHaveAttribute("maxlength", "300");
    fireEvent.change(screen.getByLabelText("Question"), { target: { value: "Do you give discounts?" } });
    fireEvent.change(screen.getByLabelText("Answer"), { target: { value: "Yes, 20 percent off." } });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));
    expect(await within(part("job-faqs")).findByRole("alert")).toHaveTextContent("A team member's answer may not promise a price or a discount.");
    expect(screen.getByLabelText("Question")).toHaveValue("Do you give discounts?");
  });
  it("Test call: the answer is a plain sentence; in test mode it says nothing was called", async () => {
    const a = acts();
    view("speed_to_lead", a);
    fireEvent.click(screen.getByRole("button", { name: "Test call to my phone" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Test mode: nothing was called or sent.");
    expect(a.test).toHaveBeenCalledWith("call");
    cleanup();
    view("followups", a);
    expect(screen.getByRole("button", { name: "Test message to my phone" })).toBeInTheDocument();
  });
  it("a test call IS a real call to the owner's own phone: the card says it uses about 1 free minute before the button, and after the call how many it used; a message says nothing of minutes", async () => {
    const a = acts({ test: vi.fn(async (channel) => ({ ok: true as const, data: { channel, sent: true, minutesUsed: channel === "call" ? 1 : 0 } })) });
    view("speed_to_lead", a);
    expect(part("job-try")).toHaveTextContent("This calls YOUR phone and uses about 1 of your free minutes. Nothing is sent to customers.");
    fireEvent.click(screen.getByRole("button", { name: "Test call to my phone" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Calling your phone now. Pick up to hear it. That test used 1 of your free minutes.");
    cleanup();
    view("followups", a);
    expect(part("job-try")).not.toHaveTextContent("free minutes");
    fireEvent.click(screen.getByRole("button", { name: "Test message to my phone" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Sent to your own phone.");
    expect(screen.getByRole("status")).not.toHaveTextContent("free minutes");
    expect(a.test).toHaveBeenLastCalledWith("whatsapp");
  });
  it("outside 10 am to 9 pm the test is refused (409 quiet_hours): the button goes off and the sentence says when tests are sent", async () => {
    const a = acts({ test: vi.fn(async () => ({ ok: false as const, kind: "conflict" as const, error: "x", code: "quiet_hours" })) });
    view("speed_to_lead", a);
    fireEvent.click(screen.getByRole("button", { name: "Test call to my phone" }));
    expect(await within(part("job-try")).findByRole("alert")).toHaveTextContent("Test calls and messages are only sent between 10 am and 9 pm.");
    expect(screen.getByRole("button", { name: "Test call to my phone" })).toBeDisabled();
    expect(a.test).toHaveBeenCalledTimes(1);
  });
});

describe("the job page: a job the plan or the setup blocks", () => {
  it("shows a short note under the name: a phone number, WhatsApp, free minutes or billing", () => {
    const detail = detailOf("speed_to_lead");
    for (const [code, text] of [["no_whatsapp", "Connect WhatsApp first"], ["no_number", "Needs a phone number first"], ["minutes_used", "Free minutes used"], ["billing_blocked", "Billing needs a look"]] as const) {
      render(<JobPage detail={{ ...detail, job: { ...detail.job, planGate: code } }} words={words} base={BASE} lang="en" ago={null} actions={acts()} />);
      expect(part("job-header").querySelector("[data-part='job-gate']")).toHaveTextContent(text);
      cleanup();
    }
    view("speed_to_lead");
    expect(part("job-header").querySelector("[data-part='job-gate']")).toBeNull();
  });
  it("Results hide a number the web has no words for, and show the researcher's free searches without the date or the flag", () => {
    view("researcher");
    const res = part("job-results");
    expect([...res.querySelectorAll("[data-number]")].map((n) => n.textContent)).toEqual(["12shops found", "3contacted by you", "1free searches a month", "1free searches left"]);
  });
});

describe("the job page: renaming and the switch, with Undo", () => {
  it("tap the name: the box opens, 'Customers hear' follows what is typed, Save renames, the toast offers Undo", async () => {
    const a = acts();
    view("speed_to_lead", a);
    fireEvent.click(screen.getByRole("button", { name: "Rename" }));
    const form = part("rename");
    expect(within(form).getByText("Customers hear: “the assistant of Neelambari Silks”")).toBeInTheDocument();
    fireEvent.change(within(form).getByRole("textbox"), { target: { value: "Priya" } });
    expect(within(form).getByText("Customers hear: “Priya from Neelambari Silks”")).toBeInTheDocument();
    fireEvent.click(within(form).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(a.rename).toHaveBeenCalledWith("Priya"));
    expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("Priya");
    expect(part("job-says")).toHaveTextContent("This is Priya, the AI assistant of Neelambari Silks.");
    expect(part("toast")).toHaveTextContent("Renamed to Priya");
    fireEvent.click(within(part("toast")).getByRole("button", { name: "Undo" }));
    await waitFor(() => expect(a.rename).toHaveBeenLastCalledWith(""));
    expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("Quick responder");
    expect(part("toast")).toBeNull();
  });
  it("Use the plain name clears the name; a name that is not allowed is not sent", async () => {
    const a = acts();
    view("store_visits", a);
    fireEvent.click(screen.getByRole("button", { name: "Rename" }));
    fireEvent.change(within(part("rename")).getByRole("textbox"), { target: { value: "Priya <b>" } });
    fireEvent.click(within(part("rename")).getByRole("button", { name: "Save" }));
    expect(within(part("rename")).getByRole("alert")).toHaveTextContent("Use letters and numbers only.");
    expect(a.rename).not.toHaveBeenCalled();
    fireEvent.click(within(part("rename")).getByRole("button", { name: "Use the plain name" }));
    await waitFor(() => expect(a.rename).toHaveBeenCalledWith(""));
    expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("Visit booker");
    expect(part("toast")).toHaveTextContent("Back to the plain name");
  });
  it("the name box stops at 40 characters", () => {
    view();
    fireEvent.click(screen.getByRole("button", { name: "Rename" }));
    expect(within(part("rename")).getByRole("textbox")).toHaveAttribute("maxlength", "40");
  });
  it("the switch shows Undo, and Undo puts it back; a refusal puts the switch back and says why", async () => {
    const a = acts();
    view("speed_to_lead", a);
    const sw = screen.getByRole("switch");
    fireEvent.click(sw);
    await waitFor(() => expect(a.setEnabled).toHaveBeenCalledWith(false));
    await waitFor(() => expect(sw).toHaveAttribute("aria-checked", "false"));
    expect(await screen.findByText("Switched off")).toBeInTheDocument();
    expect(part("job-header").querySelector(".jb-chip")).toHaveTextContent("Off");
    fireEvent.click(within(part("toast")).getByRole("button", { name: "Undo" }));
    fireEvent.click(within(part("job-ask")).getByRole("button", { name: "Turn on" })); // turning calls on again is asked once
    await waitFor(() => expect(a.setEnabled).toHaveBeenLastCalledWith(true));
    await waitFor(() => expect(screen.getByRole("switch")).toHaveAttribute("aria-checked", "true"));
    cleanup();
    view("speed_to_lead", acts({ setEnabled: vi.fn(async () => ({ ok: false as const, kind: "forbidden" as const, error: "You may not do this." })) }));
    fireEvent.click(screen.getByRole("switch"));
    expect(await screen.findByRole("alert")).toHaveTextContent("You may not do this.");
    expect(screen.getByRole("switch")).toHaveAttribute("aria-checked", "true");
  });
  it("the toast goes by itself after a few seconds", async () => {
    vi.useFakeTimers();
    view();
    fireEvent.click(screen.getByRole("switch"));
    await act(async () => {
      await Promise.resolve();
    });
    expect(part("toast")).not.toBeNull();
    await act(async () => {
      vi.advanceTimersByTime(8100);
    });
    expect(part("toast")).toBeNull();
  });
});

describe("a job with no times to set (app audit 22 Dec, item 46)", () => {
  it("draws no empty 'When' card", () => {
    const d = detailOf("answer_calls");
    render(<JobPage detail={{ ...d, settings: d.settings.filter((x) => x.more || x.key === "language") }} words={words} base={BASE} lang="en" ago={{ unit: "min", n: 9 }} actions={acts()} />);
    expect(document.querySelector('[data-part="job-when"]')).toBeNull();
  });
});

describe("the job page: the switch says and asks the same as the list (second review of #1738)", () => {
  const offJob = (kind: string, code: string, over = {}) => {
    const d = detailOf(kind);
    return { ...d, job: { ...d.job, enabled: false, status: "paused" as const, planGate: null, needsYou: 0, result: { code, params: {} }, ...over } };
  };
  const draw = (detail: ReturnType<typeof offJob>, a: JobPageActions | null = acts()) => render(<JobPage detail={detail} words={words} base={BASE} lang="en" ago={null} actions={a} setupHref={`${BASE}/setup-place`} />);
  it.each([["speed_to_lead", "New enquiries will get a call from your assistant. Turn on?"], ["answer_calls", "Your assistant will answer the calls to your number. Turn on?"], ["offers", "Every paused offer will start again and messages can go to customers. Turn on?"]])("%s: one question before it is turned on, then the focus stays in the header", async (kind, question) => {
    const a = acts();
    draw(offJob(kind, "paused_by_owner"), a);
    expect(part("job-why")).toHaveTextContent("You turned it off");
    fireEvent.click(screen.getByRole("switch"));
    expect(screen.getByText(question)).toBeInTheDocument();
    expect(a.setEnabled).not.toHaveBeenCalled();
    fireEvent.click(within(part("job-ask")).getByRole("button", { name: "Cancel" }));
    expect(a.setEnabled).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("switch"));
    fireEvent.click(within(part("job-ask")).getByRole("button", { name: "Turn on" }));
    await waitFor(() => expect(a.setEnabled).toHaveBeenCalledWith(true));
    expect(part("job-power")).toHaveFocus();
    expect(await screen.findByText("Switched on")).toBeInTheDocument();
  });
  it("turning the member that answers calls off is asked once", async () => {
    const a = acts();
    render(<JobPage detail={detailOf("answer_calls")} words={words} base={BASE} lang="en" ago={null} actions={a} />);
    fireEvent.click(screen.getByRole("switch"));
    expect(part("job-ask")).toHaveTextContent("Calls to your number will not be answered while your assistant is off.");
    fireEvent.click(within(part("job-ask")).getByRole("button", { name: "Keep it on" }));
    expect(a.setEnabled).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("switch"));
    fireEvent.click(within(part("job-ask")).getByRole("button", { name: "Turn off calls" }));
    await waitFor(() => expect(a.setEnabled).toHaveBeenCalledWith(false));
  });
  it("On that changes nothing: still off and why, never 'Switched off' with an Undo", async () => {
    draw(offJob("followups", "paused_by_owner"), acts({ setEnabled: vi.fn(async () => ({ ok: true as const, data: { id: "x", enabled: false, status: "paused" as const, result: { code: "paused_by_support", params: {} }, planGate: null } })) }));
    fireEvent.click(screen.getByRole("switch"));
    expect(await within(part("job-power")).findByRole("alert")).toHaveTextContent("It is still off. Our support turned it off");
    expect(part("toast")).toBeNull();
    expect(screen.queryByText("Switched off")).toBeNull();
    expect(screen.queryByRole("switch")).toBeNull(); // a switch cannot help here
  });
  it("not set up: 'Set up' instead of a switch, for those who may; the others read the reason only", () => {
    draw(offJob("speed_to_lead", "not_set_up"));
    expect(part("job-why")).toHaveTextContent("Not set up yet");
    expect(screen.queryByRole("switch")).toBeNull();
    expect(screen.getByRole("link", { name: "Set up" })).toHaveAttribute("href", `${BASE}/setup-place`);
    cleanup();
    draw(offJob("speed_to_lead", "not_set_up"), null);
    expect(part("job-why")).toHaveTextContent("Not set up yet");
    expect(screen.queryByRole("link", { name: "Set up" })).toBeNull();
  });
  it.each([["paused_by_support", "Our support turned it off"], ["not_readable", "Could not be read just now"]])("%s: the reason, no 'Off', no switch", (code, said) => {
    draw(offJob("followups", code));
    expect(part("job-why")).toHaveTextContent(said);
    expect(part("job-header")).not.toHaveTextContent("Off");
    expect(screen.queryByRole("switch")).toBeNull();
  });
  it("an Undo that the API refuses leaves the job off", async () => {
    let n = 0;
    draw({ ...offJob("followups", ""), job: { ...offJob("followups", "").job, enabled: true, status: "running" } } as never, acts({ setEnabled: vi.fn(async (enabled: boolean) => (n++ === 0 ? { ok: true as const, data: { id: "x", enabled, status: "paused" as const } } : { ok: false as const, kind: "forbidden" as const, error: "No." })) }));
    fireEvent.click(screen.getByRole("switch"));
    fireEvent.click(await screen.findByRole("button", { name: "Undo" }));
    expect(await within(part("job-power")).findByRole("alert")).toHaveTextContent("No.");
    expect(screen.getByRole("switch")).toHaveAttribute("aria-checked", "false");
  });
  it("offers, one running and one paused: Off, then Undo asks first (a resume would start the paused one too)", async () => {
    const a = acts();
    draw(offJob("offers", "", { enabled: true, status: "running" }), a);
    fireEvent.click(screen.getByRole("switch"));
    fireEvent.click(await screen.findByRole("button", { name: "Undo" }));
    expect(await screen.findByText("Every paused offer will start again and messages can go to customers. Turn on?")).toBeInTheDocument();
    expect(a.setEnabled).toHaveBeenCalledTimes(1);
    expect(a.setEnabled).toHaveBeenLastCalledWith(false);
    fireEvent.click(within(part("job-ask")).getByRole("button", { name: "Turn on" }));
    await waitFor(() => expect(a.setEnabled).toHaveBeenLastCalledWith(true));
  });
  it("a dropped connection: the switch as it was and working, 'We don't know', never 'Off'", async () => {
    draw(offJob("speed_to_lead", "", { enabled: true, status: "running" }), acts({ setEnabled: vi.fn(async () => Promise.reject(new Error("offline"))) } as never));
    fireEvent.click(screen.getByRole("switch"));
    const alert = await within(part("job-power")).findByRole("alert");
    expect(alert).toHaveTextContent("We don't know whether it worked.");
    expect(within(alert).getByRole("button", { name: "Look again" })).toBeInTheDocument();
    expect(screen.getByRole("switch")).toBeEnabled();
    expect(screen.getByRole("switch")).toHaveAttribute("aria-checked", "true");
    expect(part("job-power")).not.toHaveTextContent("Off");
    expect(part("toast")).toBeNull();
  });
  it.each([["no_number", "Add phone number", "/phone-number"], ["no_name", "Add business name", "/settings?section=business"]])("%s missing: the link the list has, no switch and no question; who may not change it reads it only", (planGate, label, to) => {
    draw(offJob("answer_calls", "line_not_switched_on", { planGate }));
    expect(screen.queryByRole("switch")).toBeNull();
    expect(within(part("job-power")).getByRole("link", { name: label })).toHaveAttribute("href", `${BASE}${to}`);
    cleanup();
    draw(offJob("answer_calls", "line_not_switched_on", { planGate }), null);
    expect(within(part("job-power")).queryByRole("link")).toBeNull();
  });
  it("some rules on, others not: said; Pause all; its Undo asks, for it would start more than ran before", async () => {
    const a = acts();
    draw(offJob("speed_to_lead", "paused_by_owner", { someOn: "call" }), a);
    expect(part("job-why")).toHaveTextContent("Partly on: some new enquiries still get a call");
    fireEvent.click(screen.getByRole("button", { name: "Turn all off" }));
    fireEvent.click(await screen.findByRole("button", { name: "Undo" }));
    expect(part("job-ask")).toBeInTheDocument();
    expect(a.setEnabled).toHaveBeenCalledTimes(1);
  });
  it("who may not change jobs reads the state only: no greyed switch", () => {
    draw(offJob("followups", "", { enabled: true, status: "running" }), null);
    expect(within(part("job-power")).queryByRole("switch")).toBeNull();
    expect(part("job-power")).toHaveTextContent("On");
  });
  it("Undo of Off on 'Call new enquiries' always asks", async () => {
    const a = acts();
    draw(offJob("speed_to_lead", "", { enabled: true, status: "running" }), a);
    fireEvent.click(screen.getByRole("switch"));
    fireEvent.click(await screen.findByRole("button", { name: "Undo" }));
    expect(await screen.findByText("New enquiries will get a call from your assistant. Turn on?")).toBeInTheDocument();
    expect(a.setEnabled).toHaveBeenCalledTimes(1);
  });
  it("calling rules paused by support: a switch while none runs, only 'Turn all off' while one does", () => {
    draw(offJob("speed_to_lead", "paused_by_support"));
    expect(part("job-why")).toHaveTextContent("Our support turned it off");
    expect(screen.getByRole("switch")).toBeEnabled();
    cleanup();
    draw(offJob("speed_to_lead", "paused_by_support", { someOn: "call" }));
    expect(within(part("job-power")).getAllByRole("button").map((b) => b.textContent)).toEqual(["Turn all off"]);
  });
  it("the day's limit is reached: Pause, no switch; then 'You turned it off' and the switch", async () => {
    const a = acts({ setEnabled: vi.fn(async () => ({ ok: true as const, data: { id: "x", enabled: false, status: "paused" as const, result: { code: "paused_by_owner", params: {} }, planGate: null } })) });
    draw(offJob("speed_to_lead", "cap_reached", { status: "waiting" }), a);
    expect(screen.queryByRole("switch")).toBeNull();
    fireEvent.click(within(part("job-power")).getByRole("button", { name: "Turn off" }));
    await waitFor(() => expect(a.setEnabled).toHaveBeenCalledWith(false));
    expect(await within(part("job-power")).findByText("You turned it off")).toBeInTheDocument();
    expect(screen.getByRole("switch")).toBeEnabled();
  });
});
