import { cleanup, render, act, fireEvent } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const useTalkLive = vi.hoisted(() => vi.fn());
vi.mock("../ds/talk/use-talk-live", async (original) => ({ ...(await original<object>()), useTalkLive: (...a: unknown[]) => useTalkLive(...a) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn() }) }));

import { PracticePanel } from "./PracticePanel";

const idle = { active: false, start: vi.fn(), end: vi.fn(), finished: false, state: "listening", seconds: 0, lines: [], plan: null, answer: null, muted: false, toggleMute: vi.fn(), decide: vi.fn() };
const draw = (over: Partial<Parameters<typeof PracticePanel>[0]> = {}) => render(<PracticePanel language="en" langName="English" practice={null} teach={null} testCallHref={null} {...over} />);

afterEach(() => {
  cleanup();
  useTalkLive.mockReset();
});

describe("the Practice conversation starts in the business's own language (owner, 15 Nov: it started in English, so Telugu got the English voice)", () => {
  it("Telugu ticked: the practice call is started in Telugu (the voice with it); the recogniser is not pinned, as it is not on a real call", () => {
    useTalkLive.mockReturnValue(idle);
    draw({ voiceLanguage: "te" });
    expect(useTalkLive).toHaveBeenCalledWith("practice", { language: "te", practice: { employeeId: null } });
  });
  it("no business language known, or one the voice does not speak: the app's language, detecting, as before", () => {
    useTalkLive.mockReturnValue(idle);
    draw({ voiceLanguage: null });
    draw({ voiceLanguage: "xx" });
    for (const call of useTalkLive.mock.calls) expect(call).toEqual(["practice", { practice: { employeeId: null } }]);
  });
  it("the typed practice speaks the same language as the call", async () => {
    useTalkLive.mockReturnValue(idle);
    const practice = vi.fn(async () => ({ ok: true as const, reply: "ok", ended: false, escalated: false }));
    draw({ voiceLanguage: "te", practice: practice as never });
    const input = document.getElementById("mya-practice-in") as HTMLInputElement;
    expect(input).toHaveAttribute("lang", "te");
  });
});

describe("while a practice call runs", () => {
  it("still says that nothing is saved", () => {
    useTalkLive.mockReturnValue({ ...idle, active: true, real: true, lines: [], notice: null, problem: null, connecting: false, turnProblem: null });
    draw();
    expect(document.querySelector('[data-part="practice-nothing"]')).toHaveTextContent("Practice: nothing is saved");
  });
});

describe("the typed practice row (owner, 5 Dec: the Send button sat lower than the box and was grey and small)", () => {
  it("the box and Send are ONE row of the same height (the label is above both), and Send is the primary button", () => {
    useTalkLive.mockReturnValue(idle);
    draw({ practice: vi.fn() as never });
    const row = document.querySelector('[data-part="practice-row"]') as HTMLElement;
    expect(row.className).toContain("items-stretch");
    const box = row.querySelector("textarea") as HTMLTextAreaElement;
    const send = row.querySelector("button[type=submit]") as HTMLButtonElement;
    expect(box.parentElement).toBe(row);
    expect(send.parentElement).toBe(row);
    expect(row.parentElement?.querySelector("label")).toBe(row.previousElementSibling);
    expect(box.className).toContain("min-h-14"); // as tall as the 56 px primary button, so the two edges line up
    expect(send.className).toContain("bg-brand");
    expect(send.className.split(" ")).not.toContain("bg-surface");
    expect(send).toHaveTextContent("Send");
    // empty, it is off but still a button: grey face, an edge, full strength (not a pale ghost)
    expect(send).toBeDisabled();
    expect(send.className).toContain("disabled:!bg-surface-2");
    expect(send.className).toContain("disabled:!opacity-100");
  });
});

describe("the typed practice box (owner, 30 Nov: it should grow with more lines)", () => {
  it("is a box of several lines: Shift+Enter makes a new line, Enter sends what is typed", async () => {
    useTalkLive.mockReturnValue(idle);
    const practice = vi.fn(async () => ({ ok: true as const, data: { reply: "ok", ended: false, handover: false } }));
    draw({ practice: practice as never });
    const box = document.getElementById("mya-practice-in") as HTMLTextAreaElement;
    expect(box.tagName).toBe("TEXTAREA");
    fireEvent.change(box, { target: { value: "Do you have silk sarees?" } });
    fireEvent.keyDown(box, { key: "Enter", shiftKey: true });
    expect(practice).not.toHaveBeenCalled();
    await act(async () => void fireEvent.keyDown(box, { key: "Enter" }));
    expect(practice).toHaveBeenCalledTimes(1);
    expect(box.value).toBe("");
  });
});

describe("typed practice with any AI employee (EMPLOYEE_COPY)", () => {
  const employees = [
    { id: "e0", name: "Vijaya", isDefault: true },
    { id: "e1", name: "Arjun", isDefault: false },
  ];
  const teach = { save: vi.fn(), undo: vi.fn() } as never;
  const answers = (by?: string) => vi.fn(async () => ({ ok: true as const, data: { reply: "ok", ended: false, handover: false, ...(by ? { employeeId: by } : {}) } }));
  const say = async (line: string) => {
    fireEvent.change(document.getElementById("mya-practice-in") as HTMLTextAreaElement, { target: { value: line } });
    await act(async () => void fireEvent.keyDown(document.getElementById("mya-practice-in") as HTMLElement, { key: "Enter" }));
  };
  const choose = (id: string) => fireEvent.change(document.querySelector("#mya-practice select") as HTMLSelectElement, { target: { value: id } });
  const part = (name: string) => document.querySelector(`[data-part="${name}"]`);

  it("the chosen one is asked and named; another choice starts a new conversation; the turns sent carry only who and text", async () => {
    useTalkLive.mockReturnValue(idle);
    const practice = answers("e1");
    draw({ practice: practice as never, employees, typedToo: true });
    expect(part("practice-who")).toHaveTextContent("Vijaya answers what you type here.");
    choose("e1");
    expect(part("practice-who")).toHaveTextContent("Arjun answers what you type here.");
    await say("Hello");
    await say("And?");
    expect(practice).toHaveBeenLastCalledWith("en", [{ who: "customer", text: "Hello" }, { who: "assistant", text: "ok" }, { who: "customer", text: "And?" }], null, "e1");
    expect(document.querySelector('[data-part="practice-turns"] [data-who="assistant"]')).toHaveTextContent("Arjun");
    choose("e0");
    expect(part("practice-turns")).toBeNull();
    await say("Hello");
    expect(practice).toHaveBeenLastCalledWith("en", [{ who: "customer", text: "Hello" }], null, null);
  });
  it("Teach this says that every AI employee learns it", async () => {
    useTalkLive.mockReturnValue(idle);
    draw({ practice: answers("e1") as never, employees, typedToo: true, teach });
    await say("Hello");
    fireEvent.click([...document.querySelectorAll<HTMLButtonElement>('[data-part="practice-turns"] button')][0]);
    expect(part("teach-shared")).toHaveTextContent("it changes the answers of all your AI employees");
  });
  it.each([["the switch is off", employees, false], ["there is only the main assistant", employees.slice(0, 1), true]])("%s: as before", async (_, list, typedToo) => {
    useTalkLive.mockReturnValue(idle);
    const practice = answers();
    draw({ practice: practice as never, employees: list, typedToo, teach });
    if (list.length > 1) choose("e1");
    await say("Hello");
    expect(practice.mock.calls).toEqual([["en", [{ who: "customer", text: "Hello" }], null]]);
    expect(part("practice-who")).toBeNull();
    fireEvent.click([...document.querySelectorAll<HTMLButtonElement>('[data-part="practice-turns"] button')][0]);
    expect(part("teach-shared")).toBeNull();
    if (list.length > 1) choose("e0");
    expect(part("practice-turns")).not.toBeNull();
  });
});
