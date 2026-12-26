import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import { MOCK_JOBS } from "@/lib/jobs/mock";
import type { Job, JobSwitched } from "@/lib/jobs/types";

import { JobLine } from "./JobLine";
import { JobRow } from "./JobRow";

afterEach(cleanup);
const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("jobs.")));
const ID = "77777777-7777-4777-8777-777777777777";
const off = (code: string, over: Partial<Job> = {}): Job => ({ ...MOCK_JOBS[0], id: ID, kind: "followups", customName: null, enabled: false, status: "paused", needsYou: 0, planGate: null, fix: null, lastRunAt: null, result: { code, params: {} }, ...over });
const draw = (job: Job, answer: Partial<JobSwitched> = {}) => {
  const setEnabled = vi.fn(async (id: string, enabled: boolean) => ({ ok: true as const, data: { id, enabled, status: enabled ? ("running" as const) : ("paused" as const), ...answer } }));
  render(<JobLine job={job} words={words} base="/b" actions={{ setEnabled }} plain />);
  return setEnabled;
};
const status = () => document.querySelector('[data-part="job-status"]')?.textContent;

describe("a job that is off says why (review of #1738: everything read 'Off', with a 'Turn on' that did nothing)", () => {
  it.each([["not_set_up", "Not set up yet"], ["no_offer_yet", "No offer made yet"], ["offer_done", "The last offer is finished"]])("%s: '%s', and 'Set up' opens the job's page; no 'Turn on'", (code, said) => {
    draw(off(code));
    expect(status()).toBe(said);
    expect(screen.getByRole("link", { name: "Set up" })).toHaveAttribute("href", `/b/jobs/${ID}`);
    expect(screen.queryByRole("button")).toBeNull();
  });
  it.each([["number_getting_ready", "Your number is being set up"], ["paused_by_support", "Our support turned it off"], ["not_readable", "Could not be read just now"], ["cap_reached", "Stopped: the limit you set is reached"]])("%s: '%s', and no button that cannot help", (code, said) => {
    draw(off(code, code === "number_getting_ready" ? { kind: "answer_calls", status: "waiting" } : {}));
    expect(status()).toBe(said);
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.queryByRole("link", { name: "Set up" })).toBeNull();
  });
  it("paused by the owner: Turn on works at once for a job that calls nobody by itself", async () => {
    const setEnabled = draw(off("paused_by_owner"));
    expect(status()).toBe("You turned it off");
    fireEvent.click(screen.getByRole("button", { name: "Turn on" }));
    await waitFor(() => expect(setEnabled).toHaveBeenCalledWith(ID, true));
    expect(await screen.findByRole("switch")).toBeInTheDocument();
  });
  it("a reason the web does not know is plain 'Off'", () => {
    draw(off("something_new"));
    expect(status()).toBe("Off");
  });
  it("Turn on that changes nothing says that it is still off, and why", async () => {
    draw(off("paused_by_owner"), { enabled: false, status: "paused", result: { code: "not_set_up", params: {} }, planGate: null });
    fireEvent.click(screen.getByRole("button", { name: "Turn on" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("It is still off. Not set up yet");
    expect(screen.queryByRole("switch")).toBeNull();
    expect(screen.getByRole("link", { name: "Set up" })).toBeInTheDocument();
  });
  it("what is missing after Turn on (no number) becomes the way to fix it", async () => {
    draw(off("line_not_switched_on", { kind: "followups" }), { enabled: false, status: "waiting", result: { code: "no_number", params: {} }, planGate: "no_number" });
    fireEvent.click(screen.getByRole("button", { name: "Turn on" }));
    expect(await screen.findByRole("link", { name: "Add phone number" })).toHaveAttribute("href", "/b/phone-number");
  });
});

describe("Turn on asks once where it makes real calls or answers customers", () => {
  it.each([["speed_to_lead", "New enquiries will get a call from your assistant. Turn on?"], ["answer_calls", "Your assistant will answer the calls to your number. Turn on?"], ["offers", "Every paused offer will start again and messages can go to customers. Turn on?"]] as const)("%s", async (kind, question) => {
    const setEnabled = draw(off("paused_by_owner", { kind }));
    fireEvent.click(screen.getByRole("button", { name: "Turn on" }));
    expect(screen.getByText(question)).toBeInTheDocument();
    expect(setEnabled).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByText(question)).toBeNull();
    expect(setEnabled).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Turn on" }));
    fireEvent.click(screen.getByRole("button", { name: "Turn on" }));
    await waitFor(() => expect(setEnabled).toHaveBeenCalledTimes(1));
    expect(setEnabled).toHaveBeenCalledWith(ID, true);
    expect(document.querySelector("[data-job]")).toHaveFocus(); // the question is gone: the focus stays in the row
  });
  it.each([["AI Team", JobLine], ["Today", JobRow]] as const)("%s: turning the member that answers calls off asks the same question as the main assistant's switch", async (_, Row) => {
    const all = appDict("en") as Record<string, string>;
    for (const k of ["ask", "yes", "no"]) expect(all[`jobs.line.off.${k}`]).toBe(all[`mya.pause.${k}`]);
    const setEnabled = vi.fn(async (id: string, enabled: boolean) => ({ ok: true as const, data: { id, enabled, status: "paused" as const } }));
    render(<Row job={off("", { kind: "answer_calls", enabled: true, status: "running" })} words={words} base="/b" actions={{ setEnabled }} />);
    fireEvent.click(screen.getByRole("switch"));
    expect(screen.getByText(all["mya.pause.ask"])).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Keep it on" }));
    expect(setEnabled).not.toHaveBeenCalled();
    expect(screen.queryByText(all["mya.pause.ask"])).toBeNull();
    fireEvent.click(screen.getByRole("switch"));
    fireEvent.click(screen.getByRole("button", { name: "Turn off calls" }));
    await waitFor(() => expect(setEnabled).toHaveBeenCalledWith(ID, false));
    expect(setEnabled).toHaveBeenCalledTimes(1);
  });
  it("another member is still turned off at once", async () => {
    const setEnabled = draw(off("", { enabled: true, status: "running" }));
    fireEvent.click(screen.getByRole("switch"));
    await waitFor(() => expect(setEnabled).toHaveBeenCalledWith(ID, false));
  });
  it("who may not change the jobs reads the reason only, without 'Set up'", () => {
    render(<JobLine job={off("not_set_up")} words={words} base="/b" actions={null} plain />);
    expect(status()).toBe("Not set up yet");
    expect(screen.queryByRole("link", { name: "Set up" })).toBeNull();
  });
});

describe("third review of #1738: what is true, said once", () => {
  const on = (over: Partial<Job> = {}): Job => ({ ...off(""), kind: "speed_to_lead", enabled: true, status: "running", ...over });
  const fails = (job: Job, answer: () => Promise<never> | Promise<{ ok: false; kind: "unavailable"; error: string }>) => render(<JobLine job={job} words={words} base="/b" actions={{ setEnabled: vi.fn(answer) }} plain />);
  it.each([["no answer at all", () => Promise.reject(new Error("offline"))], ["the API could not be reached", async () => ({ ok: false as const, kind: "unavailable" as const, error: "x" })]])("Off and %s: never 'Off', we don't know, Look again, and the switch still works", async (_n, answer) => {
    fails(on(), answer);
    fireEvent.click(screen.getByRole("switch"));
    expect(document.querySelector("[data-job]")).not.toHaveTextContent("Off");
    expect(await screen.findByRole("alert")).toHaveTextContent("We don't know whether it worked.");
    expect(screen.getByRole("button", { name: "Look again" })).toBeInTheDocument();
    expect(screen.getByRole("switch")).toBeEnabled();
    expect(screen.getByRole("switch")).toHaveAttribute("aria-checked", "true");
    expect(document.querySelector("[data-job]")).not.toHaveTextContent("Off");
  });
  it("Off says Off only after the API's answer", async () => {
    let answer: (v: { ok: true; data: JobSwitched }) => void = () => undefined;
    render(<JobLine job={on()} words={words} base="/b" actions={{ setEnabled: () => new Promise((r) => (answer = r)) }} plain />);
    fireEvent.click(screen.getByRole("switch"));
    expect(screen.getByRole("switch")).toHaveAttribute("aria-checked", "true");
    answer({ ok: true, data: { id: ID, enabled: false, status: "paused" } });
    expect(await screen.findByText("Off")).toBeInTheDocument();
  });
  it("some rules on, others not: said, and Pause all stops the ones still on", async () => {
    const setEnabled = draw(off("paused_by_owner", { kind: "speed_to_lead", someOn: "call" }));
    expect(status()).toBe("Partly on: some new enquiries still get a call");
    fireEvent.click(screen.getByRole("button", { name: "Turn all off" }));
    await waitFor(() => expect(setEnabled).toHaveBeenCalledWith(ID, false));
    expect(await screen.findByText("Off")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Turn all off" })).toBeNull();
  });
  it("some rules on and the others at their limit: Pause all, no Turn on", () => {
    draw(off("cap_reached", { kind: "speed_to_lead", status: "waiting", someOn: "call" }));
    expect(screen.getByRole("button", { name: "Turn all off" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Turn on" })).toBeNull();
  });
  it("no business name yet: the way to add it, no question", () => {
    draw(off("line_not_switched_on", { kind: "answer_calls", planGate: "no_name" }));
    expect(status()).toBe("Needs your business name first");
    expect(screen.getByRole("link", { name: "Add business name" })).toHaveAttribute("href", "/b/settings?section=business");
    expect(screen.queryByRole("button")).toBeNull();
  });
  it("the question is tied to its button", () => {
    draw(off("paused_by_owner", { kind: "offers" }));
    fireEvent.click(screen.getByRole("button", { name: "Turn on" }));
    expect(screen.getByRole("button", { name: "Turn on" })).toHaveAccessibleDescription("Every paused offer will start again and messages can go to customers. Turn on?");
  });
  it("who may not change the jobs reads the state, with no greyed button", () => {
    render(<JobLine job={off("paused_by_owner")} words={words} base="/b" actions={null} plain />);
    expect(status()).toBe("You turned it off");
    expect(screen.queryByRole("button")).toBeNull();
    cleanup();
    render(<JobLine job={on()} words={words} base="/b" actions={null} plain />);
    expect(screen.queryByRole("switch")).toBeNull();
    expect(document.querySelector('[data-part="job-state"]')).toHaveTextContent("On");
  });
});

describe("after a refusal the job is read again (fourth review of #1738)", () => {
  const on: Job = { ...off(""), kind: "speed_to_lead", enabled: true, status: "running" };
  const refused = async () => ({ ok: false as const, kind: "unavailable" as const, error: "Try again in a moment." });
  const halfOff = { id: ID, enabled: false, status: "paused" as const, result: { code: "paused_by_owner", params: {} }, planGate: null, someOn: "call" as const };
  const show = (job: Job, look?: () => Promise<{ ok: true; data: JobSwitched }>, setEnabled: () => Promise<never> | ReturnType<typeof refused> = refused) => render(<JobLine job={job} words={words} base="/b" actions={{ setEnabled, look }} plain />);
  it("half of the rules were paused before the refusal: what is true now, and the refusal", async () => {
    show(on, async () => ({ ok: true, data: halfOff }));
    fireEvent.click(screen.getByRole("switch"));
    expect(await screen.findByText("Partly on: some new enquiries still get a call")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Try again in a moment.");
    expect(screen.getByRole("button", { name: "Turn all off" })).toBeEnabled();
  });
  it("the second read fails too: we don't know", async () => {
    show({ ...on, kind: "offers" }, async () => Promise.reject(new Error("offline")));
    fireEvent.click(screen.getByRole("switch"));
    expect(await screen.findByRole("alert")).toHaveTextContent("We don't know whether it worked.");
  });
  it("no answer at all: nothing is read by itself; 'Look again' reads the job and the note goes", async () => {
    const look = vi.fn(async () => ({ ok: true as const, data: { ...halfOff, someOn: undefined } }));
    show(on, look, async () => Promise.reject(new Error("offline")));
    fireEvent.click(screen.getByRole("switch"));
    const again = await screen.findByRole("button", { name: "Look again" });
    expect(look).not.toHaveBeenCalled();
    fireEvent.click(again);
    expect(await screen.findByText("You turned it off")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).toBeNull();
  });
  it("only rules that write still run; or nobody could read which", () => {
    draw(off("paused_by_owner", { kind: "speed_to_lead", someOn: "message" }));
    expect(status()).toBe("Partly on: some new enquiries still get a message");
    cleanup();
    draw(off("paused_by_owner", { kind: "speed_to_lead", someOn: "unread" }));
    expect(status()).toBe("Not fully on: part of it may still run");
    expect(screen.getByRole("button", { name: "Turn all off" })).toBeInTheDocument();
  });
  it("one source runs, another is held: the only button pauses", () => {
    draw(off("paused_by_support", { kind: "speed_to_lead", someOn: "call" }));
    expect(screen.getAllByRole("button").map((b) => b.textContent)).toEqual(["Turn all off"]);
  });
  it("support paused all calling rules: the shop may turn them on again", () => {
    draw(off("paused_by_support", { kind: "speed_to_lead" }));
    expect(status()).toBe("Our support turned it off");
    expect(screen.getByRole("button", { name: "Turn on" })).toBeInTheDocument();
  });
  it("the day's limit is reached and nothing runs: Pause, so it does not start again tomorrow; then 'You turned it off' and Turn on", async () => {
    const setEnabled = draw(off("cap_reached", { kind: "speed_to_lead", status: "waiting" }), { result: { code: "paused_by_owner", params: {} }, planGate: null });
    expect(status()).toBe("Stopped: the limit you set is reached");
    expect(screen.getAllByRole("button").map((b) => b.textContent)).toEqual(["Turn off"]);
    fireEvent.click(screen.getByRole("button", { name: "Turn off" }));
    await waitFor(() => expect(setEnabled).toHaveBeenCalledWith(ID, false));
    expect(await screen.findByText("You turned it off")).toBeInTheDocument();
    expect(screen.getAllByRole("button").map((b) => b.textContent)).toEqual(["Turn on"]);
  });
  it("a limit that only a new limit lifts (minutes): after Pause it stays as it is, and the button that does nothing goes", async () => {
    draw(off("cap_reached", { kind: "speed_to_lead", status: "waiting" }), { result: { code: "cap_reached", params: { count: 1 } }, planGate: null });
    fireEvent.click(screen.getByRole("button", { name: "Turn off" }));
    await waitFor(() => expect(screen.queryByRole("button")).toBeNull());
    expect(status()).toBe("Stopped: the limit you set is reached");
  });
});
