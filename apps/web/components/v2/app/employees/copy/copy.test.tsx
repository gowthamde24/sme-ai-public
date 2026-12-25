import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const talk = vi.hoisted(() => ({ start: vi.fn(), use: vi.fn() }));
vi.mock("next/link", () => ({ default: ({ href, children, ...rest }: { href: string; children: React.ReactNode; prefetch?: boolean }) => <a href={href} {...{ ...rest, prefetch: undefined }}>{children}</a> }));
vi.mock("../../ds/talk/use-talk-live", () => ({ useTalkLive: (...a: unknown[]) => (talk.use(...a), { active: false, finished: false, outcome: null, followUp: null, start: talk.start, end: vi.fn() }) }));
vi.mock("@/lib/browser-voice/audio-io", () => ({ primeAudio: vi.fn() }));

import { wordsFor } from "@/i18n/app-words";
import { parseEmployee } from "@/lib/api/employees";
import { parseCopyStart, parseLines } from "@/lib/api/employee-copy";
import { examplesFor, type AnsweredLines } from "@/lib/employees/copy";
import type { Done } from "@/lib/employees/types";

import type { BrowserVoice } from "../../today/ask/browser-voice";
import { AskVoiceContext } from "../../today/ask/ask-store";
import { EmployeeList } from "../EmployeeList";
import { CopyForm, withExample, type CopyActions } from "./CopyForm";
import { NumbersList } from "./NumbersList";

const MAIN = "66666666-6666-4666-8666-666666666666";
const NEW = "11111111-2222-4333-8444-555555555555";
const RAVI = "55555555-5555-4555-8555-555555555555";
const LINE = "77777777-7777-4777-8777-777777777777";
const words = wordsFor("en", ["emp.", "vc.", "vt.", "tv6."]);
const START = (over = {}) =>
  parseCopyStart({ main: { id: MAIN, name: "Vijaya", gender: "female" }, language: "te", business_type: "textiles", gender: "male", names: { male: ["Arjun", "Kiran", "Suresh"], female: ["Anjali", "Priya", "Meera"] }, voices: [{ id: "te-arun", name: "Arun", gender: "male", language: "te", suggested: false }, { id: "te-dev", name: "Dev", gender: "male", language: "te", suggested: true }, { id: "te-ramya", name: "Ramya", gender: "female", language: "te", suggested: true }], rules: ["discounts", "refunds"], ...over });
const LINES = (employee_id: string | null = null, answering = false) => parseLines({ lines: [{ id: LINE, number: "+919000000001", employee_id, answering }], calls_at_once: 1 });
const made = parseEmployee({ id: NEW, name: "Arjun", role_code: "custom", status: "on", is_default: false, languages: ["te"], copy_of_main: true });
const ok = <T,>(data: T): Done<T> => ({ ok: true, data });
const lostAnswer = { ok: false as const, error: "unavailable" as const };
const acts = (over: Partial<CopyActions> = {}): CopyActions => ({ create: vi.fn(async () => ok(made)), answeredBy: vi.fn(async () => ok(LINES(NEW, true))), look: vi.fn(async () => ok(LINES())), ...over });
const team = [{ id: MAIN, name: "Vijaya", isDefault: true, on: true }];
const draw = (a: CopyActions, start = START(), lines: AnsweredLines | null = LINES(), voice = true) =>
  render(
    <AskVoiceContext.Provider value={voice ? ({ language: "en", words: {} } as unknown as BrowserVoice) : null}>
      <CopyForm start={start} lines={lines} team={team} words={words} base="/b" actions={a} sampleEndpoint="/b/voice-pick" />
    </AskVoiceContext.Provider>,
  );
const create = () => screen.getByRole("button", { name: /^Create|^Creating/ });
const part = (p: string) => document.querySelector(`[data-part="${p}"]`);

beforeEach(() => {
  vi.spyOn(crypto, "randomUUID").mockReturnValue(NEW);
});
afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("the one short form", () => {
  it("one press of Create with nothing typed: the suggested name and voice, and never a phone number", async () => {
    const a = acts();
    draw(a);
    expect(screen.getByText("It already knows your shop.")).toBeVisible();
    expect(part("copy-what")).toHaveTextContent("switched on as soon as you create it, but it answers nobody yet");
    fireEvent.click(create());
    await screen.findByText("Arjun is ready");
    expect(a.create).toHaveBeenCalledWith(NEW, { name: "Arjun", gender: "male", voiceId: "te-dev", job: "", neverSay: [], rules: [] }, false);
  });
  it("examples go in and out of the words that are there; never outgoing calls or reminders", () => {
    draw(acts());
    const box = screen.getByRole("textbox", { name: /What should your new AI employee do/ });
    fireEvent.change(box, { target: { value: "Say namaste first." } });
    const visit = screen.getByRole("button", { name: "Help people book a visit." });
    fireEvent.click(visit);
    expect(box).toHaveValue("Say namaste first.\nHelp people book a visit.");
    expect(visit).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(visit);
    expect(box).toHaveValue("Say namaste first.");
    expect(part("copy-examples")).not.toHaveTextContent(/remind|call (every|them|people)|whatsapp/i);
  });
  it("every business type has four examples with words; an unknown one gets the general ones", () => {
    for (const type of ["textiles", "restaurant", "clinic", "coaching", "home_repair", "real_estate", "travel", "legal_ca", "never_heard_of"]) {
      expect(examplesFor(type)).toHaveLength(4);
      for (const e of examplesFor(type)) expect(words[`emp.copy.ex.${e}`], e).toBeTruthy();
    }
    expect(withExample("", "A.")).toBe("A.");
  });
  it("the other voice changes the suggested name, not a typed one", () => {
    draw(acts());
    fireEvent.click(screen.getByRole("radio", { name: "Woman" }));
    expect(screen.getByLabelText("Name")).toHaveValue("Anjali");
    expect(screen.getByLabelText("Voice")).toHaveValue("te-ramya");
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Sita" } });
    fireEvent.click(screen.getByRole("radio", { name: "Man" }));
    expect(screen.getByLabelText("Name")).toHaveValue("Sita");
  });
  it("offers only the rules the shop has not set; a word typed and not added yet is sent too; Enter adds and does not create", async () => {
    const a = acts();
    draw(a);
    expect(screen.queryByLabelText("Never say a price")).toBeNull();
    fireEvent.click(screen.getByLabelText("Never talk about discounts"));
    const box = screen.getByLabelText("Other words it must never say");
    fireEvent.change(box, { target: { value: "free" } });
    fireEvent.keyDown(box, { key: "Enter" });
    expect(a.create).not.toHaveBeenCalled();
    fireEvent.change(box, { target: { value: "guarantee" } });
    fireEvent.click(create());
    await screen.findByText("Arjun is ready");
    expect(vi.mocked(a.create).mock.calls[0][1]).toMatchObject({ neverSay: ["free", "guarantee"], rules: ["discounts"] });
  });
  it("without a name nothing is sent", () => {
    const a = acts();
    draw(a);
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "  " } });
    fireEvent.click(create());
    expect(a.create).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent("Please give it a name.");
    expect(screen.getByLabelText("Name")).toHaveFocus();
  });
  it("two quick presses are one request", async () => {
    let answer: (v: Done<typeof made>) => void = () => undefined;
    const a = acts({ create: vi.fn(() => new Promise<Done<typeof made>>((r) => (answer = r))) });
    draw(a);
    const form = part("copy-form") as HTMLFormElement;
    fireEvent.submit(form);
    fireEvent.submit(form);
    expect(a.create).toHaveBeenCalledTimes(1);
    answer(ok(made));
    await screen.findByText("Arjun is ready");
  });
  it("an answer that never came: says it is not known, keeps the form, and the next press has the same id; edited in between = written again", async () => {
    const create1 = vi.fn<CopyActions["create"]>().mockResolvedValueOnce(lostAnswer).mockRejectedValueOnce(new Error("network")).mockResolvedValueOnce(ok(made));
    draw(acts({ create: create1 }));
    fireEvent.click(create());
    expect(await screen.findByRole("alert")).toHaveTextContent("you will not get two");
    fireEvent.click(create());
    await waitFor(() => expect(create1).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(create()).toBeEnabled());
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Kiran" } });
    fireEvent.click(create());
    await screen.findByText("Arjun is ready");
    expect(create1.mock.calls.map((c) => [c[0], c[1].name, c[2]])).toEqual([[NEW, "Arjun", false], [NEW, "Arjun", false], [NEW, "Kiran", true]]);
  });
  it.each([["name_taken", "already has that name"], ["instructions_not_allowed", "should not ask"], ["forbidden", "Only the owner or an admin"]] as const)("%s in plain words, the form stays", async (error, said) => {
    draw(acts({ create: vi.fn(async () => ({ ok: false as const, error })) }));
    fireEvent.click(create());
    expect(await screen.findByRole("alert")).toHaveTextContent(said);
    expect(part("copy-form")).not.toBeNull();
  });
});

describe("after Create", () => {
  it("Talk now comes before the number, with this employee and the shop's language", async () => {
    draw(acts());
    fireEvent.click(create());
    const go = await screen.findByRole("button", { name: "Talk now" });
    const number = screen.getByRole("button", { name: "Let Arjun answer +91 90000 00001" });
    expect(go.compareDocumentPosition(number) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(talk.use).toHaveBeenLastCalledWith("practice", { language: "te", practice: { employeeId: NEW } });
    fireEvent.click(go);
    expect(talk.start).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("heading", { name: "Arjun is ready" })).toHaveFocus();
  });
  it("where there is no voice it says so and plays no made-up talk", async () => {
    draw(acts(), START(), LINES(), false);
    fireEvent.click(create());
    await screen.findByText("Voice practice is not switched on here.");
    expect(screen.queryByRole("button", { name: "Talk now" })).toBeNull();
    expect(talk.use).not.toHaveBeenCalled();
  });
  it("the number is asked about once, naming who answers now, and said from the API's answer", async () => {
    const a = acts();
    draw(a);
    fireEvent.click(create());
    fireEvent.click(await screen.findByRole("button", { name: /Let Arjun answer/ }));
    expect(a.answeredBy).not.toHaveBeenCalled();
    expect(screen.getByText(/No customer reaches it yet/)).toBeVisible();
    expect(screen.getByText(/From the next call, Arjun answers your customers on \+91 90000 00001\. Now it is Vijaya\./)).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Yes, change it" }));
    expect(await screen.findByText("Done. Arjun answers +91 90000 00001 from the next call.")).toBeVisible();
    expect(a.answeredBy).toHaveBeenCalledWith(LINE, NEW);
    expect(screen.queryByText(/No customer reaches it yet/)).toBeNull();
    expect(screen.queryByRole("button", { name: /Let Arjun answer/ })).toBeNull();
  });
  it("no number, and numbers that could not be read, are two different sentences; another number and later are always there", async () => {
    draw(acts(), START(), parseLines({ lines: [], calls_at_once: 1 }));
    fireEvent.click(create());
    await screen.findByText("You have no phone number yet.");
    expect(screen.getByRole("link", { name: "Get another number" })).toHaveAttribute("href", "/b/phone-number");
    expect(screen.getByRole("link", { name: "Later" })).toHaveAttribute("href", "/b/jobs");
    cleanup();
    draw(acts(), START(), null);
    fireEvent.click(create());
    await screen.findByText(/Your numbers cannot be shown now/);
  });
});

describe("who answers which number", () => {
  const both = [...team, { id: RAVI, name: "Ravi", isDefault: false, on: true }];
  const list = (first: AnsweredLines, a = acts(), canEdit = true, people = both) => render(<NumbersList first={first} team={people} mainName="Vijaya" words={words} canEdit={canEdit} actions={a} />);
  it("an employee that is off does not answer: the main assistant does, and it says so", () => {
    list(LINES(RAVI, false));
    expect(part("who-now")).toHaveTextContent("Ravi is off, so Vijaya answers now");
  });
  it("choosing asks first; Cancel changes nothing", () => {
    const a = acts();
    list(LINES(RAVI, true), a);
    fireEvent.change(screen.getByLabelText("Who should answer +91 90000 00001?"), { target: { value: "" } });
    const ask = part("job-ask") as HTMLElement;
    expect(ask).toHaveTextContent("Vijaya answers your customers on +91 90000 00001. Now it is Ravi.");
    fireEvent.click(within(ask).getByRole("button", { name: "Cancel" }));
    expect(a.answeredBy).not.toHaveBeenCalled();
    expect(screen.getByLabelText("Who should answer +91 90000 00001?")).toHaveValue(RAVI);
  });
  it("back to the main assistant is null", async () => {
    const a = acts({ answeredBy: vi.fn(async () => ok(LINES(null))) });
    list(LINES(RAVI, true), a);
    fireEvent.change(screen.getByLabelText(/Who should answer \+91/), { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: "Yes, change it" }));
    await screen.findByText(/Done\. Vijaya answers/);
    expect(a.answeredBy).toHaveBeenCalledWith(LINE, null);
  });
  it("an answer that never came claims nothing and can be looked at again", async () => {
    const a = acts({ answeredBy: vi.fn(async () => lostAnswer), look: vi.fn(async () => ok(LINES(null))) });
    list(LINES(RAVI, true), a);
    fireEvent.change(screen.getByLabelText(/Who should answer \+91/), { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: "Yes, change it" }));
    expect(await screen.findByText("We don't know whether it worked.")).toBeVisible();
    expect(screen.queryByText(/^Done/)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Look again" }));
    await waitFor(() => expect(part("who-now")).toHaveTextContent("Vijaya answers now"));
  });
  it("others only read; an employee that is off cannot be chosen; an unknown one has a plain word", () => {
    list(LINES(RAVI, true), acts(), false);
    expect(screen.queryByRole("combobox")).toBeNull();
    cleanup();
    list(LINES(null), acts(), true, [...both.slice(0, 1), { ...both[1], on: false }]);
    expect(screen.queryByRole("option", { name: "Ravi" })).toBeNull();
    cleanup();
    list(LINES(NEW, true));
    expect(part("who-now")).toHaveTextContent("Another AI employee answers now");
  });
});

describe("the AI Team list", () => {
  const show = (canAdd: boolean) => render(<EmployeeList employees={[made]} limit={1} words={words} base="/b" actions={null} canAdd={canAdd} />);
  afterEach(() => vi.unstubAllEnvs());
  it("with the switch on: New AI employee whatever the plan's limit, and no count or limit; only for those who may add", () => {
    vi.stubEnv("EMPLOYEES", "1");
    vi.stubEnv("EMPLOYEE_COPY", "1");
    show(true);
    expect(part("emp-new")).toHaveAttribute("href", "/b/employees/new");
    for (const p of ["emp-count", "emp-limit"]) expect(part(p), p).toBeNull();
    cleanup();
    show(false);
    expect(part("emp-new")).toBeNull();
  });
  it("with the switch off, or without the AI employees themselves, the list is as it was", () => {
    show(true);
    expect(part("emp-new")).toBeNull();
    cleanup();
    vi.stubEnv("EMPLOYEE_COPY", "1");
    show(true);
    expect(part("emp-new")).toBeNull();
  });
});
