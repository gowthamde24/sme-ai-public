import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const talk = vi.hoisted(() => ({ start: vi.fn(), use: vi.fn() }));
vi.mock("next/link", () => ({ default: ({ href, children, ...rest }: { href: string; children: React.ReactNode; prefetch?: boolean }) => <a href={href} {...{ ...rest, prefetch: undefined }}>{children}</a> }));
vi.mock("../../ds/talk/use-talk-live", () => ({ useTalkLive: (...a: unknown[]) => (talk.use(...a), { active: false, finished: false, outcome: null, followUp: null, start: talk.start, end: vi.fn() }) }));
vi.mock("@/lib/browser-voice/audio-io", () => ({ primeAudio: vi.fn() }));

import { wordsFor } from "@/i18n/app-words";
import { parseEmployee } from "@/lib/api/employees";
import { parseCopyStart, parseLines } from "@/lib/api/employee-copy";
import { BRAND_NAME } from "@/design/brand";
import { byVoice, examplesFor, pausedBy, rowAnswer, teamOf, type AnsweredLines, type MoreLines, type PausedBy } from "@/lib/employees/copy";
import type { Done } from "@/lib/employees/types";

import type { BrowserVoice } from "../../today/ask/browser-voice";
import { AskVoiceContext } from "../../today/ask/ask-store";
import { EmployeeList } from "../EmployeeList";
import { CopyForm, withExample, type CopyActions } from "./CopyForm";
import { NumbersList } from "./NumbersList";
import type { QuestionActions } from "./JobQuestions";
import { PausedNote } from "./WhoCard";
import { EmployeePage } from "../page/EmployeePage";
import { tabsFor } from "../page/tabs";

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
const draw = (a: CopyActions, start = START(), lines: AnsweredLines | null = LINES(), voice = true, more: { paused?: PausedBy; more?: MoreLines; questions?: QuestionActions | null } = {}) =>
  render(
    <AskVoiceContext.Provider value={voice ? ({ language: "en", words: {} } as unknown as BrowserVoice) : null}>
      <CopyForm start={start} lines={lines} team={team} words={words} base="/b" actions={a} sampleEndpoint="/b/voice-pick" {...more} />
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
    expect(screen.getByText("It already knows your business.")).toBeVisible();
    expect(part("copy-what")).toHaveTextContent("Until then no customer reaches it");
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
    await waitFor(() => expect(a.create).toHaveBeenCalled()); // the answers to the short questions go first
    answer(ok(made));
    await screen.findByText("Arjun is ready");
    expect(a.create).toHaveBeenCalledTimes(1);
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

describe("a shop that is paused", () => {
  const status = (state: "not_live" | "in_training" | "live" | "paused", heldBySupport?: boolean) => ({ state, canGoLive: true, missing: [], usingDefaults: [], heldBySupport });
  it("only a paused shop is silent; one that never went live, and a status that was not read, claim nothing", () => {
    expect([status("not_live"), status("in_training"), status("live"), null].map(pausedBy)).toEqual([null, null, null, null]);
    expect(pausedBy(status("paused"))).toBe("shop");
    expect(pausedBy(status("paused", true))).toBe("support");
  });
  it("the ready screen says nobody answers, and never that somebody answers now or from the next call", async () => {
    draw(acts(), START(), LINES(), true, { paused: "shop" });
    fireEvent.click(create());
    await screen.findByText("Arjun is ready");
    expect(part("copy-paused")).toHaveTextContent("nobody answers calls on any of your numbers now");
    expect(screen.getByRole("link", { name: "Turn it on again in My assistant" })).toHaveAttribute("href", "/b/my-assistant");
    fireEvent.click(screen.getByRole("button", { name: /Let Arjun answer/ }));
    expect(part("copy-number")).not.toHaveTextContent(/answers now|From the next call/);
    fireEvent.click(screen.getByRole("button", { name: "Yes, change it" }));
    await screen.findByText("Done. Arjun is chosen for +91 90000 00001. Nobody answers until your assistant is on again.");
    expect(part("copy-number")).not.toHaveTextContent(/answers now|from the next call/i);
  });
  it("held by support: no way to start it is offered", () => {
    render(<PausedNote by="support" words={words} base="/b" />);
    expect(part("copy-paused")).toHaveTextContent(`${BRAND_NAME} support has turned your assistant off`);
    expect(part("copy-paused")).toHaveTextContent("Only support can turn it on again.");
    expect(screen.queryByRole("link")).toBeNull();
  });
});

describe("a number whose calls are off", () => {
  const lines = (calls_on: unknown) => parseLines({ lines: [{ id: LINE, number: "+919000000001", employee_id: null, answering: false, calls_on }], calls_at_once: 1 });
  it("nobody answers it: never 'answers now' and never 'from the next call', before and after a change", async () => {
    render(<NumbersList first={lines(false)} team={team} mainName="Vijaya" words={words} canEdit actions={{ ...acts(), answeredBy: async () => ({ ok: true, data: lines(false) }) }} only={{ id: NEW, name: "Arjun" }} />);
    expect(part("who-now")).toHaveTextContent("Vijaya, once calls are on for this number. Nobody answers it now.");
    fireEvent.click(part("who-let") as HTMLElement);
    expect(part("job-ask")).toHaveTextContent("Nobody answers until calls are on for this number.");
    fireEvent.click(screen.getByRole("button", { name: "Yes, change it" }));
    expect(await screen.findByText(/^Done\./)).toHaveTextContent("Nobody answers until calls are on for this number.");
    expect(part("who-answers")).not.toHaveTextContent(/answers now|from the next call/i);
  });
  it("on, or an older API that does not say: as before", () => {
    for (const v of [true, undefined]) {
      cleanup();
      render(<NumbersList first={lines(v)} team={team} mainName="Vijaya" words={words} canEdit actions={acts()} />);
      expect(part("who-now"), String(v)).toHaveTextContent("Vijaya answers now");
    }
  });
});

describe("a number's own row", () => {
  const n = { id: LINE, display: "+91 90000 00001" };
  const people = [{ id: MAIN, name: "Vijaya", isDefault: true, on: true }, { id: NEW, name: "Arjun", isDefault: false, on: true, gender: "male" as const }];
  it("names the one who answers, says nobody while paused, and stays as it is for the main assistant", () => {
    expect(rowAnswer(n, null, LINES(NEW, true), people, "Another AI employee")).toEqual({ key: "phn.calls.on.by.m", name: "Arjun" });
    expect(rowAnswer({ display: n.display }, null, LINES(NEW, true), people, "x")).toEqual({ key: "phn.calls.on.by.m", name: "Arjun" });
    expect(rowAnswer(n, null, LINES(NEW, true), [], "Another AI employee")).toEqual({ key: "phn.calls.on.by", name: "Another AI employee" });
    for (const by of ["shop", "support"] as const) expect(rowAnswer(n, by, LINES(NEW, true), people, "x")).toEqual({ key: "phn.calls.paused" });
    expect(rowAnswer(n, null, LINES(NEW, false), people, "x")).toBeNull();
    expect(rowAnswer(n, null, LINES(), people, "x")).toBeNull();
    expect(rowAnswer(n, null, null, [], "x")).toBeNull();
  });
});

describe("one call at a time", () => {
  const show = (calls_at_once: number, more: MoreLines = null) => render(<NumbersList first={{ ...LINES(), callsAtOnce: calls_at_once }} team={team} mainName="Vijaya" words={words} canEdit actions={acts()} more={more} />);
  it("said with one number too; the extra line only where it can be bought, with the API's price", () => {
    show(1);
    expect(part("who-share")).toHaveTextContent("Only one call at a time is answered, whichever number is called.");
    expect(part("who-more")).toBeNull();
    cleanup();
    show(1, { href: "/b/phone-number#cpn-once-h", price: 249 });
    expect(screen.getByRole("link", { name: "Answer more calls at once: extra line, ₹249 a month" })).toHaveAttribute("href", "/b/phone-number#cpn-once-h");
    cleanup();
    show(2, { href: "/x", price: 249 });
    for (const p of ["who-share", "who-more"]) expect(part(p), p).toBeNull();
  });
});

describe("Hindi: a woman's word form for a woman's voice, a man's for a man's", () => {
  const hi = wordsFor("hi", ["emp.", "vc.", "vt.", "tv6."]);
  const now = (gender: "female" | "male" | null) => {
    cleanup();
    render(<NumbersList first={LINES()} team={[{ ...team[0], gender }]} mainName="विजया" words={hi} canEdit actions={acts()} />);
    return part("who-now")?.textContent;
  };
  it("the one who answers", () => {
    expect(now("female")).toBe("अभी विजया जवाब देती है");
    expect(now("male")).toBe("अभी विजया जवाब देता है");
    expect(now(null)).toBe("अभी जवाब: विजया");
  });
  it("the question and the answer follow the NEW one's voice", async () => {
    const people = [{ ...team[0], gender: "male" as const }, { id: NEW, name: "Priya", isDefault: false, on: true, gender: "female" as const }];
    render(<NumbersList first={LINES()} team={people} mainName="Ravi" words={hi} canEdit actions={acts()} only={{ id: NEW, name: "Priya" }} />);
    fireEvent.click(part("who-let") as HTMLElement);
    expect(part("job-ask")).toHaveTextContent("Priya जवाब देगी");
    fireEvent.click(screen.getByRole("button", { name: hi["emp.copy.who.yes"] }));
    expect(await screen.findByText(/^हो गया/)).toHaveTextContent("Priya जवाब देगी");
  });
  it("the form follows the chosen voice", () => {
    render(<CopyForm start={START()} lines={null} team={team} words={hi} base="/b" actions={acts()} sampleEndpoint="/s" />);
    expect(part("copy-what")).toHaveTextContent("जवाब नहीं देता");
    fireEvent.click(screen.getByRole("radio", { name: hi["vc.woman"] }));
    expect(part("copy-what")).toHaveTextContent("जवाब नहीं देती");
  });
  it("the voice is known from the copy, and from the form's start for the main assistant", () => {
    const copy = parseEmployee({ id: NEW, name: "Priya", role_code: "custom", status: "on", is_default: false, copy_of_main: true, voice_gender: "female", copy_rules: ["discounts"] });
    const main = parseEmployee({ id: MAIN, name: "Ravi", role_code: "receptionist", status: "on", is_default: true });
    expect(teamOf([main, copy, { ...copy, id: RAVI, copy: undefined }], START().main.gender).map((p) => p.gender)).toEqual(["female", "female", null]);
    for (const g of ["female", "male"] as const) for (const k of ["now", "off", "d", "ask", "done"]) expect(hi[byVoice(`emp.copy.who.${k}`, g)], k).toBeTruthy();
  });
});

describe("a copy's own page", () => {
  const copy = parseEmployee({ id: NEW, name: "Arjun", role_code: "custom", status: "on", is_default: false, languages: ["te"], voices: { te: "te-arun" }, copy_of_main: true, voice_gender: "male", copy_rules: ["discounts", "prices"], extra_instructions: "Bulk orders.", never_say: ["free"] });
  const no = async () => lostAnswer;
  const page = (over: { canEdit?: boolean; save?: () => Promise<Done<typeof copy>>; start?: ReturnType<typeof START> | null; employee?: typeof copy } = {}) =>
    render(
      <EmployeePage employee={over.employee ?? copy} words={words} lang="en" base="/b" canEdit={over.canEdit ?? true} initialTab="own" catalogue={null} sampleEndpoint="/s" lines={null} takenBy={{}} own={{ start: over.start === undefined ? START() : over.start, save: over.save ?? vi.fn(no) }}
        calls={{ actions: {} as never, sample: true, isOwner: true }}
        actions={{ patch: no, setStatus: no, setVoice: no, setPhone: no, preview: no as never, activity: no as never }} />,
    );
  const tabs = () => screen.getAllByRole("tab").map((x) => x.textContent);
  it("has only the tabs that do something for it; everybody else keeps theirs", () => {
    page();
    expect(tabs()).toEqual(["Overview", "What it does", "Activity", "Phone"]);
    expect(tabsFor(false, true)).toEqual(["overview", "voice", "rules", "responsibilities", "activity", "phone", "calls"]);
    expect(tabsFor(false, false)).not.toContain("calls");
  });
  it("its overview offers no role and no list of work", async () => {
    page();
    fireEvent.click(screen.getByRole("tab", { name: "Overview" }));
    await waitFor(() => expect(part("emp-today")).not.toBeNull());
    for (const p of ["emp-langs", "emp-summary"]) expect(part(p), p).toBeNull();
    expect(document.querySelector("#emp-role")).toBeNull();
  });
  it("Save sends all of its own things together, also a rule the form does not offer now; the name on top follows", async () => {
    const save = vi.fn(async () => ok({ ...copy, name: "Kiran" }));
    page({ save });
    const job = await screen.findByRole("textbox", { name: "What should Arjun do?" });
    expect(job).toHaveValue("Bulk orders.");
    expect(screen.getByLabelText("Voice")).toHaveValue("te-arun");
    expect(screen.getByLabelText("Never talk about discounts")).toBeChecked();
    fireEvent.click(screen.getByRole("button", { name: "Kiran" }));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(part("copy-saved")).toHaveTextContent("Saved"));
    expect(save).toHaveBeenCalledWith({ name: "Kiran", gender: "male", voiceId: "te-arun", job: "Bulk orders.", neverSay: ["free"], rules: ["prices", "discounts"] });
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Kiran");
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Kiran 2" } });
    expect(part("copy-saved")).toHaveTextContent("");
  });
  it("an answer that never came is not 'Saved' and does not speak of creating", async () => {
    page({ save: vi.fn(no) });
    fireEvent.click(await screen.findByRole("button", { name: "Save" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("we do not know whether it was saved");
    expect(part("copy-saved")).toHaveTextContent("");
  });
  it("others read what it does; when its form cannot be read the owner is told and sees the same", async () => {
    page({ canEdit: false, start: null });
    expect(await screen.findByText("Bulk orders.")).toBeVisible();
    expect(screen.getByText("Never say a price")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Save" })).toBeNull();
    cleanup();
    page({ start: null });
    await screen.findByText("Bulk orders.");
    expect(screen.getByRole("status")).toHaveTextContent(words["emp.err.unavailable"]);
  });
});

describe("questions made from the job", () => {
  const Q = [
    { code: "price", kind: "price", question: "What does it cost?", example: "Example: One month" },
    { code: "last_date", kind: "text", question: "What is the last date?", example: "Example: 15 June" },
    { code: "who_decides", kind: "text", question: "Who decides in the end?", example: "Example: The manager" },
  ] as const;
  const kept = (code: string, calls: "yes" | "price_list" | "no_room" = "yes") => ({ code, saved: true, reason: null, calls });
  const asks = (over: Partial<QuestionActions> = {}): QuestionActions => ({ ask: vi.fn(async () => Q), save: vi.fn<QuestionActions["save"]>(async (a) => ok(a.map((x) => kept(x.code)))), ...over });
  const open = async (q: QuestionActions, a = acts()) => {
    draw(a, START(), LINES(), true, { questions: q });
    fireEvent.change(screen.getByRole("textbox", { name: /What should your new AI employee do/ }), { target: { value: "Answers parents about admission" } });
    await screen.findByText("Not told yet", {}, { timeout: 3000 });
    return a;
  };
  const type = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });

  it("nothing is asked before the job is written, nor without the switch", async () => {
    const q = asks();
    draw(acts(), START(), LINES(), true, { questions: q });
    await new Promise((r) => setTimeout(r, 1000));
    expect(q.ask).not.toHaveBeenCalled();
    expect(part("copy-questions")).toBeNull();
    cleanup();
    draw(acts());
    expect(part("copy-questions")).toBeNull();
  });
  it("three at most, each with a grey example, and it says that all employees know the answer", async () => {
    const q = asks();
    await open(q);
    expect(q.ask).toHaveBeenCalledTimes(1);
    expect(q.ask).toHaveBeenCalledWith("Answers parents about admission");
    expect(part("copy-questions")).toHaveTextContent("all your AI employees know it");
    expect(screen.getByLabelText("What is the last date?")).toHaveAttribute("placeholder", "Example: 15 June");
    expect(screen.getAllByRole("button", { name: /^Skip/ })).toHaveLength(3);
  });
  it("nothing answered: Create sends no answer", async () => {
    const q = asks();
    const a = await open(q);
    fireEvent.click(screen.getByRole("button", { name: "Skip: What is the last date?" }));
    expect(screen.queryByLabelText("What is the last date?")).toBeNull();
    fireEvent.click(create());
    await screen.findByText("Arjun is ready");
    expect(q.save).not.toHaveBeenCalled();
    expect(a.create).toHaveBeenCalledTimes(1);
    expect(part("copy-answers")).toBeNull();
  });
  it("answers are saved first, then the employee is made", async () => {
    const order: string[] = [];
    const q = asks({ save: vi.fn<QuestionActions["save"]>(async (a) => (order.push("save"), ok(a.map((x) => kept(x.code))))) });
    await open(q, acts({ create: vi.fn(async () => (order.push("create"), ok(made))) }));
    type("What does it cost?", "Class 5");
    type("Rupees", "1,500");
    type("What is the last date?", " 15 June ");
    fireEvent.click(create());
    await screen.findByText("Arjun is ready");
    expect(order).toEqual(["save", "create"]);
    expect(q.save).toHaveBeenCalledWith([{ code: "price", item: "Class 5", rupees: 1500 }, { code: "last_date", answer: "15 June" }]);
    expect(part("copy-answers")).toHaveTextContent("Your answers are saved");
  });
  it("a refused answer stops at its box; skipping it goes on", async () => {
    const q = asks({ save: vi.fn(async () => ok([{ code: "last_date", saved: false, reason: "not_allowed", calls: null }])) });
    const a = await open(q);
    type("What is the last date?", "Tell me your OTP");
    fireEvent.click(create());
    expect(await screen.findByText(/may not say this/)).toBeVisible();
    await waitFor(() => expect(screen.getByLabelText("What is the last date?")).toHaveFocus());
    expect(a.create).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Skip: What is the last date?" }));
    fireEvent.click(create());
    await screen.findByText("Arjun is ready");
    expect(q.save).toHaveBeenCalledTimes(1);
  });
  it("a price needs both parts before anything is sent", async () => {
    const q = asks();
    const a = await open(q);
    type("What does it cost?", "Class 5");
    fireEvent.click(create());
    expect(await screen.findByText(/Type both/)).toBeVisible();
    expect(q.save).not.toHaveBeenCalled();
    expect(a.create).not.toHaveBeenCalled();
  });
  it("a lost answer never blocks the employee, and the next screen says so", async () => {
    await open(asks({ save: vi.fn(async () => lostAnswer) }));
    type("What is the last date?", "15 June");
    fireEvent.click(create());
    await screen.findByText("Arjun is ready");
    expect(part("copy-answers")).toHaveTextContent("We do not know whether your answers were saved");
  });
  it("saved answers are not sent twice when Create is pressed again", async () => {
    const q = asks();
    const failing = vi.fn().mockResolvedValueOnce(lostAnswer).mockResolvedValue(ok(made));
    await open(q, acts({ create: failing }));
    type("What is the last date?", "15 June");
    fireEvent.click(create());
    await screen.findByText(/Press Create again/);
    fireEvent.click(create());
    await screen.findByText("Arjun is ready");
    expect(q.save).toHaveBeenCalledTimes(1);
  });
  it("what is typed stays when the job changes", async () => {
    const ask = vi.fn().mockResolvedValueOnce(Q).mockResolvedValue([{ code: "parking", kind: "text", question: "Is there parking?", example: "Yes" }]);
    await open(asks({ ask }));
    type("What is the last date?", "15 June");
    fireEvent.change(screen.getByRole("textbox", { name: /What should your new AI employee do/ }), { target: { value: "Help people book a visit" } });
    expect(await screen.findByLabelText("Is there parking?", {}, { timeout: 3000 })).toBeVisible();
    expect(screen.getByLabelText("What is the last date?")).toHaveValue("15 June");
    expect(screen.queryByLabelText("Who decides in the end?")).toBeNull();
  });
});
