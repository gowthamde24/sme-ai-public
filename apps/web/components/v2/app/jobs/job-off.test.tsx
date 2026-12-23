import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import { MOCK_JOBS } from "@/lib/jobs/mock";
import type { Job, JobSwitched } from "@/lib/jobs/types";

import { JobLine } from "./JobLine";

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

describe("a job that is off says why (review of #1738: everything read 'Paused', with a 'Turn on' that did nothing)", () => {
  it.each([["not_set_up", "Not set up yet"], ["no_offer_yet", "No offer made yet"], ["offer_done", "The last offer is finished"]])("%s: '%s', and 'Set up' opens the job's page; no 'Turn on'", (code, said) => {
    draw(off(code));
    expect(status()).toBe(said);
    expect(screen.getByRole("link", { name: "Set up" })).toHaveAttribute("href", `/b/jobs/${ID}`);
    expect(screen.queryByRole("button")).toBeNull();
  });
  it.each([["number_getting_ready", "Your number is being set up"], ["paused_by_support", "Our support paused it"], ["not_readable", "Could not be read just now"], ["cap_reached", "Stopped: the limit you set is reached"]])("%s: '%s', and no button that cannot help", (code, said) => {
    draw(off(code, code === "number_getting_ready" ? { kind: "answer_calls", status: "waiting" } : {}));
    expect(status()).toBe(said);
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.queryByRole("link", { name: "Set up" })).toBeNull();
  });
  it("paused by the owner: Turn on works at once for a job that calls nobody by itself", async () => {
    const setEnabled = draw(off("paused_by_owner"));
    expect(status()).toBe("You paused it");
    fireEvent.click(screen.getByRole("button", { name: "Turn on" }));
    await waitFor(() => expect(setEnabled).toHaveBeenCalledWith(ID, true));
    expect(await screen.findByRole("switch")).toBeInTheDocument();
  });
  it("a reason the web does not know is plain 'Paused'", () => {
    draw(off("something_new"));
    expect(status()).toBe("Paused");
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
  it("who may not change the jobs reads the reason only, without 'Set up'", () => {
    render(<JobLine job={off("not_set_up")} words={words} base="/b" actions={null} plain />);
    expect(status()).toBe("Not set up yet");
    expect(screen.queryByRole("link", { name: "Set up" })).toBeNull();
  });
});
