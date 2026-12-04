import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { wordsFor } from "@/i18n/app-words";
import { SAMPLE_CALL_LIST, type CallList, type CallPerson } from "@/lib/employees/outgoing";
import type { Employee } from "@/lib/employees/types";

import { sentenceFormsIn } from "@/test/helpers/no-sentence-form";

import { CallsTab } from "./CallsTab";
import type { CallActions } from "./shared";

vi.mock("next/link", () => import("./link-mock"));
afterEach(cleanup);

const words = wordsFor("en", ["emp.", "dst.", "bv.", "tv6.talk.", "pr."], ["calling.rules.1"]);
const emp = { id: "33333333-3333-4333-8333-333333333333", name: "Meera", isDefault: false, languages: ["te"], outgoing: { goal: "Invite them to the party" } } as unknown as Employee;
const person = (over: Partial<CallPerson> = {}): CallPerson => ({ id: "44444444-4444-4444-8444-444444444444", contactId: null, name: "Ravi", phoneHint: "••••3210", agreement: { how: "phone", agreedOn: "2026-11-30", words: null }, ready: true, blocked: null, result: null, ...over });
const listOf = (over: Partial<CallList> = {}): CallList => ({ people: [], callingOn: false, hours: { from: "10:00", to: "21:00" }, ...over });
const actions = (list: CallList, over: Partial<CallActions> = {}): CallActions => ({
  load: vi.fn(async () => ({ ok: true as const, data: list })),
  saveGoal: vi.fn(async (goal) => ({ ok: true as const, data: { goal } })),
  add: vi.fn(async () => ({ ok: true as const, data: list })),
  agree: vi.fn(async () => ({ ok: true as const, data: list })),
  release: vi.fn(async () => ({ ok: true as const, data: list })),
  start: vi.fn(async () => ({ ok: true as const, data: list })),
  ...over,
});
const draw = (calls: CallActions, props: Partial<{ canEdit: boolean; sample: boolean; isOwner: boolean; employee: Employee }> = {}) =>
  render(<CallsTab emp={props.employee ?? emp} words={words} lang="en" base="/app/tenants/t" canEdit={props.canEdit ?? true} actions={{} as never} onChange={vi.fn()} calls={calls} sample={props.sample ?? false} isOwner={props.isOwner ?? true} />);
const loaded = () => waitFor(() => expect(document.querySelector('[data-part="calls-add"], [data-part="calls-sample"]')).not.toBeNull());
const part = (name: string) => document.querySelector(`[data-part="${name}"]`);

describe("Calls to people", () => {
  it("states the published calling rule and that the tick alone does not allow a call; while calling is off it says so and offers no Start", async () => {
    draw(actions(listOf({ people: [person()] })));
    await loaded();
    expect(part("calls-rule")!.textContent).toContain("wrote to you in the last 7 days (admission applications: 3 months)");
    expect(screen.getByText(/The tick records their agreement\. By itself it does not allow a call/)).toBeInTheDocument();
    expect(part("calls-off")!.textContent).toBe("Calling is not switched on yet. You can practise, and save your list.");
    expect(part("calls-start")).toBeNull();
    expect(screen.queryByRole("button", { name: "Start calling" })).toBeNull();
  });

  it("who can be called is what the API said: a ticked person it blocks is drawn as not called, with the reason", async () => {
    draw(actions(listOf({ people: [person(), person({ id: "b", name: "Sita", ready: false, blocked: "other" }), person({ id: "c", name: "Anil", ready: false, blocked: "do_not_call" }), person({ id: "d", name: "Devi", agreement: null, ready: false, blocked: "no_agreement" })] })));
    await loaded();
    const rows = [...document.querySelectorAll('[data-part="calls-person"]')].map((r) => r.textContent ?? "");
    expect(rows[0]).toContain("Can be called");
    expect(rows[1]).toContain("Not called: the agreement is missing or older than a year, or a safety check could not be made");
    expect(rows[1]).toContain("Agreed: On the phone");
    expect(rows[1]).not.toContain("Can be called");
    expect(rows[2]).toContain("Not called: on your do-not-call list");
    expect(rows[3]).toContain("No agreement recorded");
  });

  it("the agreement tick is never pre-ticked; unticked adds the person with no agreement; ticked needs how and the day", async () => {
    const calls = actions(listOf());
    draw(calls);
    await loaded();
    const form = within(part("calls-add") as HTMLElement);
    const tick = form.getByRole("checkbox", { name: "This person agreed that I may phone them about this." });
    expect(tick).not.toBeChecked();
    fireEvent.change(form.getByLabelText("Name"), { target: { value: " Ravi " } });
    fireEvent.change(form.getByLabelText("Mobile number"), { target: { value: "98765 43210" } });
    fireEvent.click(tick);
    expect(form.getByRole("button", { name: "Add to the list" })).toBeDisabled();
    fireEvent.change(form.getByLabelText("How did they agree?"), { target: { value: "phone" } });
    fireEvent.change(form.getByLabelText("On which day?"), { target: { value: "2999-01-01" } });
    expect(form.getByRole("button", { name: "Add to the list" })).toBeDisabled();
    fireEvent.click(tick); // untick: listed, not called
    fireEvent.click(form.getByRole("button", { name: "Add to the list" }));
    await waitFor(() => expect(calls.add).toHaveBeenCalledWith({ name: "Ravi", phone: "+919876543210", agreement: { how: null, agreedOn: null, words: null } }));
  });

  it("removing asks first", async () => {
    const calls = actions(listOf({ people: [person()] }));
    draw(calls);
    await loaded();
    fireEvent.click(screen.getByRole("button", { name: "Remove" }));
    expect(screen.getByText("Remove Ravi from the list?")).toBeInTheDocument();
    expect(calls.release).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Yes, remove" }));
    await waitFor(() => expect(calls.release).toHaveBeenCalledWith(person().id));
  });

  it("with calling on, only the Owner can start, and it asks once more with the number it will phone", async () => {
    const list = listOf({ callingOn: true, people: [person(), person({ id: "b", ready: false, blocked: "no_agreement" })] });
    draw(actions(list), { isOwner: false });
    await loaded();
    expect(part("calls-start")).toBeNull();
    cleanup();
    const calls = actions(list);
    draw(calls);
    await loaded();
    fireEvent.click(screen.getByRole("button", { name: "Start calling" }));
    expect(screen.getByText("This will phone the people who can be called now: 1. Start?")).toBeInTheDocument();
    expect(calls.start).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Yes, start" }));
    await waitFor(() => expect(calls.start).toHaveBeenCalledTimes(1));
    cleanup();
    draw(actions(listOf({ callingOn: true, people: [person({ ready: false, blocked: "other" })] })));
    await loaded();
    expect(screen.getByRole("button", { name: "Start calling" })).toBeDisabled();
  });

  it("the made-up sample says Simulated and offers nothing that writes, calls or practises", async () => {
    const calls = actions(SAMPLE_CALL_LIST);
    draw(calls, { sample: true });
    await loaded();
    await waitFor(() => expect(screen.getByText("Sample person 1")).toBeInTheDocument());
    expect(part("calls-sample")!.textContent).toMatch(/^Simulated:/);
    expect(part("calls-add")).toBeNull();
    expect(part("calls-start")).toBeNull();
    expect(part("calls-try")).toBeNull();
    for (const name of ["Save", "Clear", "Remove", "Agreement", "Practise now"]) expect(screen.queryByRole("button", { name }), name).toBeNull();
  });

  it("practice needs a saved goal and a real voice: without a voice it says so and never plays a made-up conversation", async () => {
    draw(actions(listOf()));
    await loaded();
    expect(part("calls-try-off")!.textContent).toBe("Voice practice is not switched on here.");
    expect(part("calls-try")).toBeNull();
  });

  it("a short goal is refused before it is sent; a good one is saved", async () => {
    const calls = actions(listOf());
    draw(calls);
    await loaded();
    const box = screen.getByLabelText("What to call about");
    fireEvent.change(box, { target: { value: "hi" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Write a little more (at least 3 letters).")).toBeInTheDocument();
    expect(calls.saveGoal).not.toHaveBeenCalled();
    fireEvent.change(box, { target: { value: "Ask how they are" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(calls.saveGoal).toHaveBeenCalledWith("Ask how they are"));
  });

  it("someone who may not change things reads the goal and never loads the list", () => {
    const calls = actions(listOf());
    draw(calls, { canEdit: false });
    expect(screen.getByLabelText("What to call about")).toBeDisabled();
    expect(calls.load).not.toHaveBeenCalled();
    expect(part("calls-add")).toBeNull();
  });

  it("a list that cannot be read says why and can be tried again; plain labelled fields only", async () => {
    let n = 0;
    const calls = actions(listOf(), { load: vi.fn(async () => (++n === 1 ? { ok: false as const, error: "unavailable" as const } : { ok: true as const, data: listOf() })) });
    const { container } = draw(calls);
    fireEvent.click(await screen.findByRole("button", { name: "Try again" }));
    await loaded();
    expect(sentenceFormsIn(container)).toEqual([]);
  });
});
