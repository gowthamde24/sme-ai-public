import { act, cleanup, fireEvent, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { WORK_DONE_EVENT } from "@/lib/assistant-work/done-event";
import { pageEmployee } from "@/lib/assistant-work/page-employee";
import { startMessage } from "@/lib/browser-voice/protocol";
import { parseResults } from "@/lib/api/employee-results";
import type { OwnNow } from "@/lib/employees/own";

import { ASK_EVENT } from "../../today/ask/ask-event";
import { publishSession } from "../../today/ask/ask-store";
import { makeAskTransport } from "../../today/ask/transport";
import type { AskSession } from "../../today/ask/use-ask-session";
import { EmployeePage } from "./EmployeePage";
import { ID, acts, baseProps, employee, show, words as base } from "./fixtures";
import { appDict } from "@/i18n/app";

const refresh = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

const words = { ...base, ...Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("otp.style."))) };
const NOW: OwnNow = {
  byChat: true,
  items: [
    { part: "name", shown: "Sunita", fromMain: false },
    { part: "voice", shown: "Ramya", fromMain: false },
    { part: "greeting", shown: "Hello, Sunita here.", fromMain: true },
    { part: "tone", shown: "calm_caring", fromMain: false },
    { part: "job", shown: null, fromMain: false },
    { part: "never_say", shown: ["free gift", "cash only"], fromMain: false },
  ],
};
const DAY = { calls_answered: 12, visits_booked: 3, call_backs: 2, not_answered: 1, average_seconds: 80 };
const ask = vi.fn(async () => undefined);
const session = (over: Record<string, unknown> = {}) => ({ live: true, phase: "idle", mode: "ask", earlier: [], finished: 0, plan: null, ask, setMode: vi.fn(), ...over }) as unknown as AskSession;
const now = (part: string) => document.querySelector(`[data-now="${part}"]`)?.textContent;

beforeEach(() => {
  refresh.mockClear();
  ask.mockClear();
});
afterEach(() => {
  act(() => publishSession(null));
  cleanup();
});

describe("Tell <name> what to change", () => {
  it("shows the six things as they are and, with an assistant to ask, one box that names the employee", () => {
    const view = show({ now: NOW, words });
    expect(screen.queryByRole("textbox", { name: "Tell Sunita what to change" })).toBeNull(); // no assistant (off, or not here yet): nothing that would not work
    expect(now("greeting")).toBe("Hello, Sunita here. · same as your main assistant");
    expect([now("name"), now("voice"), now("tone"), now("job"), now("never_say")]).toEqual(["Sunita", "Ramya", "Calm and caring", "Nothing written yet", "free gift, cash only"]);
    act(() => publishSession(session()));
    expect(screen.getByRole("textbox", { name: "Tell Sunita what to change" })).toBeInTheDocument();
    view.unmount();
    show({ now: null, words });
    expect(document.querySelector('[data-part="emp-tell"]')).toBeNull(); // Sales, or an API that does not have it
  });

  it.each([["friendly", "Friendly"], ["respectful", "Respectful"], ["quick", "Quick"], ["professional", "Professional"], ["calm_caring", "Calm and caring"], ["cheerful", "Cheerful"], ["confident", "Confident"]])("says the tone %s in words", (tone, word) => {
    show({ now: { byChat: true, items: [{ part: "tone", shown: tone, fromMain: false }] }, words });
    expect(now("tone")).toBe(word);
  });

  it("stands after the switch and the results and before everything else, which is folded", () => {
    act(() => publishSession(session()));
    show({ now: NOW, words, results: { of: parseResults({ employees: [{ employee_id: ID, is_default: false, today: DAY, days_7: DAY, days_30: DAY }] })[ID], beside: true } });
    const order = ["h1", '[role="switch"]', '[data-part="emp-results"]', '[data-part="emp-now"]', '[data-part="emp-tell"] textarea', '[data-part="emp-more"]'].map((s) => document.querySelector(s) as Element);
    expect(order.every(Boolean)).toBe(true);
    for (let i = 1; i < order.length; i++) expect(order[i - 1].compareDocumentPosition(order[i]) & Node.DOCUMENT_POSITION_FOLLOWING, String(i)).toBeTruthy();
    const more = order[5] as HTMLDetailsElement;
    expect(more.open).toBe(false);
    expect(more).toContainElement(document.querySelector('[role="tablist"]'));
    expect(more.querySelector("summary")).toHaveTextContent("More choices");
  });

  it("a number of the results opens the folded part at the calls; an address that names a tab finds it open; without the box nothing is folded", () => {
    show({ now: NOW, words, results: { of: parseResults({ employees: [{ employee_id: ID, is_default: false, today: DAY, days_7: DAY, days_30: DAY }] })[ID], beside: true } });
    fireEvent.click(screen.getByRole("button", { name: /^Calls answered, 7 days/ }));
    expect((document.querySelector('[data-part="emp-more"]') as HTMLDetailsElement).open).toBe(true);
    expect(screen.getByRole("tab", { name: "Activity" })).toHaveFocus();
    cleanup();
    show({ now: NOW, words, initialTab: "phone" });
    expect((document.querySelector('[data-part="emp-more"]') as HTMLDetailsElement).open).toBe(true);
    cleanup();
    show({ now: null, words });
    expect(document.querySelector('[data-part="emp-more"]')).toBeNull();
    expect(screen.getByRole("tab", { name: "Overview" })).toBeVisible();
  });

  it("sends the words to the chat, which opens, and every message of this page carries its employee; other pages carry none", async () => {
    const opened = vi.fn();
    window.addEventListener(ASK_EVENT, opened);
    act(() => publishSession(session()));
    const view = show({ now: NOW, words });
    const box = screen.getByRole("textbox", { name: "Tell Sunita what to change" });
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
    fireEvent.change(box, { target: { value: "  speak slowly  " } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(ask).toHaveBeenCalledWith("speak slowly");
    expect(opened).toHaveBeenCalledTimes(1);
    expect(box).toHaveValue("");
    window.removeEventListener(ASK_EVENT, opened);

    const posted = async () => {
      const fetcher = vi.fn<typeof fetch>(async () => new Response('{"type":"done"}\n', { headers: { "Content-Type": "application/x-ndjson" } }));
      for await (const e of makeAskTransport("/ask", fetcher)({ question: "q", lang: "en", signal: new AbortController().signal })) void e;
      return JSON.parse(String(fetcher.mock.calls[0][1]!.body)) as Record<string, unknown>;
    };
    expect(await posted()).toMatchObject({ employeeId: ID });
    view.unmount();
    expect(pageEmployee()).toBeNull();
    expect(await posted()).not.toHaveProperty("employeeId");
  });

  it("leaves the messages alone where the assistant cannot make changes here", () => {
    act(() => publishSession(session()));
    show({ now: { ...NOW, byChat: false }, words });
    expect(screen.queryByRole("textbox", { name: "Tell Sunita what to change" })).toBeNull();
    expect(pageEmployee()).toBeNull();
  });

  it("the voice says whose page it is, dictation does not", () => {
    expect(JSON.parse(startMessage("tok", "te", { employeeId: ID }))).toMatchObject({ employee_id: ID });
    expect(JSON.parse(startMessage("tok", "te", { mode: "dictate", employeeId: ID }))).not.toHaveProperty("employee_id");
  });

  it("reads the page again after the card's button, a typed yes and a SPOKEN yes", () => {
    act(() => publishSession(session()));
    show({ now: NOW, words });
    expect(refresh).not.toHaveBeenCalled();
    act(() => void window.dispatchEvent(new Event(WORK_DONE_EVENT)));
    expect(refresh).toHaveBeenCalledTimes(1);
    act(() => publishSession(session({ finished: 1 })));
    expect(refresh).toHaveBeenCalledTimes(2);
    act(() => publishSession(session({ finished: 1, earlier: [{}] }))); // a spoken turn joins the thread and finishes no typed answer
    expect(refresh).toHaveBeenCalledTimes(3);
    act(() => publishSession(session({ finished: 1, earlier: [{}], text: "typing" })));
    expect(refresh).toHaveBeenCalledTimes(3);
  });

  it("shows what was saved when the page was read again, and leaves a half-written form alone when nothing changed", () => {
    const actions = acts();
    const page = (e = employee(), n = NOW) => <EmployeePage {...baseProps({ words, employee: e, now: n })} actions={actions} />;
    const view = show({ now: NOW, words }, actions);
    const panel = document.getElementById("emp-panel-overview");
    view.rerender(page());
    expect(document.getElementById("emp-panel-overview")).toBe(panel);
    view.rerender(page(employee({ name: "Kiran" }), { ...NOW, items: [{ part: "name", shown: "Kiran", fromMain: false }] }));
    expect(document.querySelector('[data-part="emp-name"]')).toHaveTextContent("Kiran");
    expect(now("name")).toBe("Kiran");
    expect(document.getElementById("emp-panel-overview")).not.toBe(panel);
  });
});
