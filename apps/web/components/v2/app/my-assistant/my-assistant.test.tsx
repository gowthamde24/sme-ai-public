import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));


import type { TeachActions } from "../ds/TeachThis";
import { GoLiveButton, type GoLiveAct } from "./GoLiveButton";
import { GoLivePanel } from "./GoLivePanel";
import { TrainSections } from "./TrainSections";
import { PracticePanel } from "./PracticePanel";
import { SECTIONS, TABS, fixHref, sectionOf, tabHref, tabOf, tabUsesDefaults } from "./tabs";

const BASE = "/app/tenants/t1";
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  refresh.mockReset();
});

describe("the tabs and sections (one row: Overview | Train how it talks | Office; owner, 18 Nov)", () => {
  it("the old five tabs map to the Overview (Go live) and four sections of Train how it talks; anything else asked for is Knowledge", () => {
    expect(TABS).toEqual(["knowledge", "voice", "rules", "practice", "golive"]);
    expect(tabOf("rules")).toBe("rules");
    expect(tabOf(["voice", "rules"])).toBe("voice");
    expect(tabOf("../x")).toBe("knowledge");
    expect(tabOf(undefined)).toBe("knowledge");
    expect(SECTIONS).toEqual(["knowledge", "voice", "rules", "practice"]);
    expect(sectionOf("rules")).toBe("rules");
    expect(sectionOf("../x")).toBe("knowledge");
    expect(tabHref(BASE, "knowledge")).toBe(`${BASE}/ai-team/training?section=knowledge`);
    expect(tabHref(BASE, "golive")).toBe(`${BASE}/my-assistant`);
  });
  it("only Knowledge, Voice & tone and Rules can be 'using defaults'", () => {
    expect(TABS.filter((t) => tabUsesDefaults(t, ["knowledge", "voice", "rules"]))).toEqual(["knowledge", "voice", "rules"]);
    expect(TABS.filter((t) => tabUsesDefaults(t, ["voice"]))).toEqual(["voice"]);
    expect(TABS.filter((t) => tabUsesDefaults(t, []))).toEqual([]);
  });
  it("the sections list marks the open one and says 'Using defaults' only under it, when its part is on defaults; a phone gets one select with the same four", () => {
    render(<TrainSections base={BASE} current="voice" usingDefaults={["voice", "rules"]} />);
    const nav = screen.getByRole("navigation", { name: "Sections" });
    const links = within(nav).getAllByRole("link");
    expect(links.map((l) => l.textContent)).toEqual(["Knowledge", "Voice & toneUsing defaults", "Rules", "Practice"]);
    expect(links.find((l) => l.getAttribute("aria-current") === "page")).toHaveAttribute("data-section", "voice");
    expect(links[0]).toHaveAttribute("href", `${BASE}/ai-team/training?section=knowledge`);
    expect(links[2]).toHaveAttribute("href", `${BASE}/ai-team/training?section=rules`);
    const select = within(document.querySelector('[data-part="train-section-select"]') as HTMLElement).getByRole("combobox", { name: "Sections" });
    expect([...select.querySelectorAll("option")].map((o) => o.textContent)).toEqual(["Knowledge", "Voice & tone", "Rules", "Practice"]);
    expect((select as HTMLSelectElement).value).toBe("voice");
  });
});

describe("Go live and Pause", () => {
  const ok = (state: "live" | "in_training") => vi.fn<GoLiveAct>(async () => ({ ok: true as const, state }));
  const draw = (over: Partial<Parameters<typeof GoLiveButton>[0]> = {}, act: GoLiveAct = ok("live")) => {
    render(<GoLiveButton state="not_live" canGoLive missing={[]} owner act={act} base={BASE} {...over} />);
    return act;
  };

  it("an admin gets a line that says who can, and no button", () => {
    draw({ owner: false });
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.getByText("Only the owner can turn it on or off.")).toBeInTheDocument();
  });
  it("Go live asks the server, says it is live and redraws the page (the menu's badge)", async () => {
    const act = draw();
    fireEvent.click(screen.getByRole("button", { name: "Turn on" }));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Your assistant is on."));
    expect(act).toHaveBeenCalledWith("go-live");
    expect(refresh).toHaveBeenCalled();
  });
  it("while live the button is Pause", async () => {
    const act = draw({ state: "live" }, ok("in_training"));
    fireEvent.click(screen.getByRole("button", { name: "Turn off" }));
    // asked once first (owner, 24 Dec 2026): "Keep it on" changes nothing
    expect(screen.getByText(/^Calls to your number will not be answered while your assistant is off\..*It takes a few minutes\.$/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Keep it on" }));
    expect(act).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Turn off" }));
    fireEvent.click(screen.getByRole("button", { name: "Turn off calls" }));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Your assistant is off."));
    expect(act).toHaveBeenCalledWith("pause");
  });
  it("with something missing the button is OFF and the reason is beside it, always in view, with the link that fixes each (owner's audit, 9 Dec: one Go live, disabled with the reason)", () => {
    const act = draw({ canGoLive: false, missing: ["phone_number"] });
    const button = screen.getByRole("button", { name: "Turn on" });
    expect(button).toBeDisabled();
    fireEvent.click(button);
    expect(act).not.toHaveBeenCalled();
    const box = document.querySelector('[data-part="mya-missing"]') as HTMLElement;
    expect(box).toHaveTextContent("To turn it on we still need a phone number for calls.");
    expect(button).toHaveAttribute("aria-describedby", box.id);
    expect(within(box).getByRole("link", { name: "Open Phone numbers" })).toHaveAttribute("href", `${BASE}/phone-number`);
    expect(within(box).queryByRole("link", { name: "Add your business name" })).toBeNull();
    expect(box).toHaveTextContent("Only these two are needed");
  });
  it("when the API still says not ready, the list opens with what it says is missing", async () => {
    draw({}, vi.fn(async () => ({ ok: false as const, error: "missing" as const, missing: ["business_name" as const] })));
    fireEvent.click(screen.getByRole("button", { name: "Turn on" }));
    const box = await screen.findByRole("status");
    expect(within(box).getByRole("link", { name: "Add your business name" })).toHaveAttribute("href", `${BASE}/settings?section=business`);
  });
  it("lists both when the status could not say what is missing", () => {
    draw({ canGoLive: false, missing: [] });
    fireEvent.click(screen.getByRole("button", { name: "Turn on" }));
    expect(screen.getAllByRole("link")).toHaveLength(2);
  });
  it.each([
    ["forbidden", "Only the owner can do this."],
    ["down", "That did not work. Please try again in a minute."],
    ["not_available", "This is not switched on yet."],
  ] as const)("a %s answer is said in plain words", async (error, text) => {
    draw({}, vi.fn(async () => ({ ok: false as const, error })));
    fireEvent.click(screen.getByRole("button", { name: "Turn on" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(text);
  });
  it("a failing call is 'down', never a crash", async () => {
    draw({}, vi.fn(async () => Promise.reject(new Error("net"))));
    fireEvent.click(screen.getByRole("button", { name: "Turn on" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("That did not work");
  });
  it("two of them on one page keep their own ids", () => {
    render(
      <>
        <GoLiveButton state="not_live" canGoLive={false} missing={["phone_number"]} owner act={ok("live")} base={BASE} />
        <GoLiveButton state="not_live" canGoLive={false} missing={["phone_number"]} owner act={ok("live")} base={BASE} />
      </>,
    );
    screen.getAllByRole("button", { name: "Turn on" }).forEach((b) => fireEvent.click(b));
    const ids = [...document.querySelectorAll('[data-part="mya-missing"]')].map((n) => n.id);
    expect(new Set(ids).size).toBe(2);
    expect(fixHref(BASE, "phone_number")).toBe(`${BASE}/phone-number`);
  });
});

describe("the Go live tab", () => {
  const status = (over = {}) => ({ state: "not_live" as const, canGoLive: false, missing: ["phone_number" as const], usingDefaults: ["voice" as const, "rules" as const], ...over });
  it("ticks what is done, links what is not, lists the parts on defaults (and says that is fine) and carries the button", () => {
    render(<GoLivePanel base={BASE} status={status()} button={<button type="button">Turn on</button>} mock />);
    const rows = [...document.querySelectorAll('[data-part="mya-requirements"] li')];
    expect(rows.map((r) => r.getAttribute("data-done"))).toEqual(["true", "false"]);
    expect(rows[0]).toHaveTextContent("✓Your business nameDone");
    expect(within(rows[1] as HTMLElement).getByRole("link", { name: "Open Phone numbers" })).toHaveAttribute("href", `${BASE}/phone-number`);
    const defaults = within(document.querySelector('[data-part="mya-defaults-list"]') as HTMLElement).getAllByRole("link");
    expect(defaults.map((l) => [l.textContent, l.getAttribute("href")])).toEqual([["Voice & tone", `${BASE}/ai-team/training?section=voice`], ["Rules", `${BASE}/ai-team/training?section=rules`]]);
    expect(screen.getByText(/You can change them any time/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Turn on" })).toBeInTheDocument();
    expect(document.querySelector('[data-status="no_answer"]')).toBeNull(); // the state is said once, by the page header's chip
    expect(screen.getByText(/going live here only changes the status shown/)).toBeInTheDocument();
  });
  it("a live assistant: no word on going live, the state is not repeated, and the test-mode line only in the test mode", () => {
    render(<GoLivePanel base={BASE} status={status({ state: "live", missing: [], usingDefaults: [] })} button={null} mock={false} />);
    expect(document.body.textContent).not.toMatch(/going live|is live/i);
    expect(document.querySelector('[data-part="mya-mock"]')).toBeNull();
    expect(document.querySelector('[data-part="mya-defaults-list"]')).toBeNull();
    // a live assistant is not asked to "go live" again, its state is said once, and there is no list of what is needed
    expect(screen.getByRole("heading", { name: "Your assistant is answering customers." })).toBeInTheDocument();
    expect(document.querySelector('[data-status="completed"]')).toBeNull();
    expect(document.querySelector('[data-part="mya-requirements"]')).toBeNull();
  });
  it("a live assistant whose number does not work yet does not say that it answers customers", () => {
    render(<GoLivePanel base={BASE} status={{ ...status({ state: "live", missing: [], usingDefaults: ["rules"] }), phoneNumberState: "getting_ready" }} button={null} mock={false} />);
    expect(screen.getByRole("heading", { name: "Calls are answered as soon as your phone number works" })).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/is answering customers/);
    expect(document.querySelector('[data-part="mya-defaults-list"]')).toHaveTextContent("You can also change");
  });
  it("before it is turned on it says what that does", () => {
    render(<GoLivePanel base={BASE} status={status()} button={null} mock={false} />);
    expect(screen.getByText(/answer real customers by phone and chat/)).toBeInTheDocument();
  });
  it("an unreadable status is an empty state with its next step", () => {
    render(<GoLivePanel base={BASE} status={null} button={null} mock={false} />);
    expect(document.querySelector('[data-part="empty-next"]')).toHaveTextContent("Status is not available yet");
    expect(screen.getByRole("link", { name: "Open Settings" })).toHaveAttribute("href", `${BASE}/settings?section=business`);
  });
});

describe("the Practice panel", () => {
  const ID = "11111111-aaaa-4aaa-8aaa-000000000001";
  const teach = (): TeachActions => ({ save: vi.fn(async () => ({ ok: true as const, id: ID })), undo: vi.fn(async () => ({ ok: true as const })) });
  const draw = (over: Partial<Parameters<typeof PracticePanel>[0]> = {}) => render(<PracticePanel language="en" langName="English" practice={null} teach={teach()} testCallHref={`${BASE}/calls?test=1`} {...over} />);

  it("starts with the real orb, Talk now, and Call my phone as a link to the sandbox test call", () => {
    draw();
    const panel = document.querySelector('[data-part="practice-panel"]') as HTMLElement;
    expect(panel).not.toHaveClass("ds-glow"); // a quiet card with the normal border (the glowing edge is for what waits for the owner's OK)
    expect(panel).toHaveClass("border-line");
    expect(panel.querySelector("[data-orb]")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Talk now" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Call my phone" })).toHaveAttribute("href", `${BASE}/calls?test=1`);
    expect(screen.getByText("Calls your own phone, so you hear your assistant. It never calls a customer.")).toBeInTheDocument();
    expect(screen.getByText("Press Talk now, or type what a customer would ask.")).toBeInTheDocument();
  });
  it("without test calls (TEST_CALL_BUTTONS off, as at launch) there is no Call my phone and no word on it; Talk now stays", () => {
    draw({ testCallHref: null });
    expect(screen.getByRole("button", { name: "Talk now" })).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/call my phone|test call/i);
    expect(document.body.textContent).not.toMatch(/\+?\d[\d ]{9,}/);
  });
  it("Talk now turns the panel into the live conversation IN PLACE; the assistant's line gets Teach this for source 'practice'; End goes back", () => {
    vi.useFakeTimers();
    const t = teach();
    draw({ teach: t });
    fireEvent.click(screen.getByRole("button", { name: "Talk now" }));
    expect(document.querySelector('[data-part="talk-live"]')).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Talk now" })).toBeNull();
    act(() => void vi.advanceTimersByTime(3500));
    const line = document.querySelector('[data-who="assistant"]') as HTMLElement;
    expect(line).toHaveTextContent("Kanchipuram");
    const box = line.parentElement as HTMLElement;
    fireEvent.click(within(box).getByRole("button", { name: /Teach this/ }));
    expect((within(box).getByLabelText("What should it have said?") as HTMLTextAreaElement).value).toContain("Kanchipuram");
    expect(document.querySelectorAll('[data-who="owner"] ~ [data-part="teach"]')).toHaveLength(0);
    fireEvent.click(screen.getByRole("button", { name: "End" }));
    expect(document.querySelector('[data-part="talk-live"]')).toBeNull();
    expect(screen.getByRole("button", { name: "Talk now" })).toBeInTheDocument();
  });
  it("saving Teach this on a talk line sends source practice, a practice id and the line's place", async () => {
    vi.useFakeTimers();
    const t = teach();
    draw({ teach: t });
    fireEvent.click(screen.getByRole("button", { name: "Talk now" }));
    act(() => void vi.advanceTimersByTime(3500));
    fireEvent.click(screen.getByRole("button", { name: /Teach this/ }));
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Save to Knowledge" })));
    expect(t.save).toHaveBeenCalledWith(expect.objectContaining({ source: "practice", sourceId: expect.stringMatching(/^practice-[a-z0-9]+$/), lineIndex: 1 }));
  });
  it("a person who may not teach (no actions) gets no Teach this", () => {
    vi.useFakeTimers();
    draw({ teach: null });
    fireEvent.click(screen.getByRole("button", { name: "Talk now" }));
    act(() => void vi.advanceTimersByTime(3500));
    expect(document.querySelector('[data-part="teach"]')).toBeNull();
  });
  it("Type ends the voice and puts the cursor in the typing box", () => {
    vi.useFakeTimers();
    draw({ practice: vi.fn() });
    fireEvent.click(screen.getByRole("button", { name: "Talk now" }));
    fireEvent.click(screen.getByRole("button", { name: "Type" }));
    act(() => void vi.advanceTimersByTime(10));
    expect(document.querySelector('[data-part="talk-live"]')).toBeNull();
    expect(document.activeElement).toBe(screen.getByLabelText("What the customer says"));
  });
  it("typing as a customer asks the practice endpoint with the turns so far; the answer gets Teach this; Start again clears", async () => {
    const practice = vi.fn(async () => ({ ok: true as const, data: { reply: "We open at 9 am.", ended: false, handover: false } }));
    const t = teach();
    draw({ practice, teach: t });
    fireEvent.change(screen.getByLabelText("What the customer says"), { target: { value: "  When do you open?  " } });
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Send" })));
    expect(practice).toHaveBeenCalledWith("en", [{ who: "customer", text: "When do you open?" }], null);
    const turns = document.querySelector('[data-part="practice-turns"]') as HTMLElement;
    expect(turns).toHaveTextContent("We open at 9 am.");
    fireEvent.click(within(turns).getByRole("button", { name: /Teach this/ }));
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Save to Knowledge" })));
    expect(t.save).toHaveBeenCalledWith(expect.objectContaining({ source: "practice", lineIndex: 1, answer: "We open at 9 am." }));
    fireEvent.click(screen.getByRole("button", { name: "Start again" }));
    expect(document.querySelector('[data-part="practice-turns"]')).toBeNull();
  });
  it("a typed line that was not answered goes back into the box with the reason in plain words", async () => {
    draw({ practice: vi.fn(async () => ({ ok: false as const, error: "busy" as const })) });
    fireEvent.change(screen.getByLabelText("What the customer says"), { target: { value: "Hello" } });
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Send" })));
    expect(screen.getByRole("alert")).toHaveTextContent("a lot of practice");
    expect((screen.getByLabelText("What the customer says") as HTMLInputElement).value).toBe("Hello");
  });
  it("a call that ends (or hands over) closes the typing box", async () => {
    draw({ practice: vi.fn(async () => ({ ok: true as const, data: { reply: "Goodbye.", ended: true, handover: false } })) });
    fireEvent.change(screen.getByLabelText("What the customer says"), { target: { value: "Bye" } });
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Send" })));
    expect(screen.getByText("The call ended here.")).toBeInTheDocument();
    expect(screen.queryByLabelText("What the customer says")).toBeNull();
  });
  it("no practice endpoint = no typing box, the panel still works", () => {
    draw({ practice: null });
    expect(screen.queryByLabelText("What the customer says")).toBeNull();
    expect(screen.getByRole("button", { name: "Talk now" })).toBeInTheDocument();
  });
});
