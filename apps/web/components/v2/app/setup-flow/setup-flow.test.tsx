import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { FlowReply } from "@/app/app/tenants/[tenantId]/my-assistant/setup-flow/actions";
import { appDict } from "@/i18n/app";
import { createSetupFlow, parseFlowPage, parseFlowResults, parsePeoplePage, parseSetupFlow, planBody } from "@/lib/api/setup-flow";
import { SAMPLE_FLOW, SAMPLE_RESULTS } from "@/lib/setup-flow-sample";

import { SetupFlowView, type FlowActions } from "./SetupFlowView";

const W = appDict("en") as Record<string, string>;
const BASE = "/app/tenants/t/my-assistant/setup-flow";
afterEach(() => cleanup());
const ok = (flow = SAMPLE_FLOW, results = null as typeof SAMPLE_RESULTS | null): FlowReply => ({ ok: true, flow, results });
const actions = (over: Partial<FlowActions> = {}): FlowActions => ({
  start: vi.fn(async () => ok()),
  save: vi.fn(async () => ok()),
  approve: vi.fn(async () => ok({ ...SAMPLE_FLOW, state: "approved" })),
  run: vi.fn(async () => ok({ ...SAMPLE_FLOW, state: "running" }, SAMPLE_RESULTS)),
  cancel: vi.fn(async () => ok({ ...SAMPLE_FLOW, state: "cancelled" }, SAMPLE_RESULTS)),
  refresh: vi.fn(async () => ok({ ...SAMPLE_FLOW, state: "running" }, SAMPLE_RESULTS)),
  more: vi.fn(async () => ({ ok: true as const, people: SAMPLE_FLOW.people.preview, next: null })),
  ...over,
});
const view = (o: { flow?: typeof SAMPLE_FLOW | null; results?: typeof SAMPLE_RESULTS | null; owner?: boolean; a?: FlowActions | undefined } = {}) =>
  render(<SetupFlowView words={W} initial={o.flow === undefined ? SAMPLE_FLOW : o.flow} results={o.results ?? null} canWrite isOwner={o.owner ?? true} actions={"a" in o ? o.a : actions()} base={BASE} />);

describe("the easy setup flow's reader (C1's setup-flow.md)", () => {
  const raw = {
    id: SAMPLE_FLOW.id, state: "reviewing", sentence: "Remind everyone with a visit tomorrow", channel: "either",
    plan: { people: { count: 3, ready: 2, not_ready: { do_not_call: 1 }, preview: [{ person_id: SAMPLE_FLOW.people.preview[0].personId, name: "A", phone_hint: "••••3210", ready: true, blocked: null }, { person_id: SAMPLE_FLOW.people.preview[1].personId, name: "B", phone_hint: "••••1", ready: false, blocked: "do_not_call" }], filter: {} }, questions: ["Are you coming tomorrow?"], photos: [{ photo_id: SAMPLE_FLOW.photos[0].photoId, item_name: "Maroon saree", thumb_url: "https://x.test/t.jpg" }] },
    created_at: "2026-12-02T05:00:00Z", approved_at: null, run: null,
  };
  it("reads the flow field by field, including the reasons people are left out", () => {
    const f = parseSetupFlow(raw);
    expect(f).toMatchObject({ state: "reviewing", needs: null, people: { count: 3, ready: 2, notReady: { do_not_call: 1 } }, questions: ["Are you coming tomorrow?"] });
    expect(f.people.preview[1].blocked).toBe("do_not_call");
    expect(f.photos[0].thumbUrl).toBe("https://x.test/t.jpg");
  });
  it("a sentence the model could not plan reads as needs more_detail; a picture address that is not https is dropped; a state or reason it does not know is refused", () => {
    expect(parseSetupFlow({ ...raw, needs: "more_detail", plan: { ...raw.plan, questions: [] } }).needs).toBe("more_detail");
    expect(parseSetupFlow({ ...raw, plan: { ...raw.plan, photos: [{ photo_id: SAMPLE_FLOW.photos[0].photoId, item_name: "x", thumb_url: "javascript:alert(1)" }] } }).photos[0].thumbUrl).toBeNull();
    expect(() => parseSetupFlow({ ...raw, state: "exploded" })).toThrow();
    expect(() => parseSetupFlow({ ...raw, plan: { ...raw.plan, people: { ...raw.plan.people, preview: [{ person_id: SAMPLE_FLOW.id, name: "A", phone_hint: "x", ready: false, blocked: "because" }] } } })).toThrow();
  });
  it("reads the results; refuses a reply or state it does not know", () => {
    const r = parseFlowResults({ totals: { people: 2, ready: 2, called: 1, answered: 1, yes: 1, no: 0, maybe: 0, no_answer: 0, messaged: 0, not_ready: 0 }, people: [{ person_id: SAMPLE_FLOW.id, name: "A", phone_hint: "••••1", state: "called", reply: "yes", note: null, blocked: null }] });
    expect(r.totals.yes).toBe(1);
    expect(r.people[0].reply).toBe("yes");
    expect(() => parseFlowResults({ totals: r.totals, people: [{ person_id: SAMPLE_FLOW.id, name: "A", phone_hint: "x", state: "called", reply: "perhaps" }] })).toThrow();
  });
  it("what a change sends: only what changed; questions of 3 to 200 characters, at most 8; at most 4 photos; ids that are ids; nothing typed as a number", () => {
    const id = SAMPLE_FLOW.id;
    expect(planBody({ questions: [" Are you coming? "], photoIds: [id], personIds: [id] })).toEqual({ questions: ["Are you coming?"], photo_ids: [id], person_ids: [id] });
    expect(planBody({ removePersonIds: [id] })).toEqual({ remove_person_ids: [id] });
    for (const bad of [{ personIds: [id], removePersonIds: [id] }, { removePersonIds: ["x"] }, {}, { questions: [] }, { questions: ["ab"] }, { questions: ["x".repeat(201)] }, { questions: Array(9).fill("Are you coming?") }, { photoIds: Array(5).fill(id) }, { photoIds: ["../x"] }, { personIds: ["+919876543210"] }]) expect(() => planBody(bad), JSON.stringify(bad)).toThrow();
  });
  it("a sentence outside 5 to 400 characters is not sent", async () => {
    await expect(createSetupFlow("t", "11111111-1111-4111-8111-111111111111", "hi", "call")).rejects.toThrow();
  });
});

describe("C1's built shapes of the setup flow (2 Dec 2026)", () => {
  const person = (id: string) => ({ id, name: "A", phone_hint: "••••3210", ready: true, blocked: null });
  const built = { id: SAMPLE_FLOW.id, state: "reviewing", sentence: "Remind everyone", channel: "either", plan: { people: { count: 25, ready: 20, not_ready: { no_agreement: 5 }, preview: [person(SAMPLE_FLOW.people.preview[0].personId)], filter: null }, questions: ["Are you coming?"], photos: [{ photo_id: SAMPLE_FLOW.photos[0].photoId, item_name: null, thumb_url: null }] }, created_at: "2026-12-02T05:00:00Z", approved_at: null, run: null };
  it("a person is named `id`, a photo has no name or picture yet, the filter is null", () => {
    const f = parseSetupFlow(built);
    expect(f.people.preview[0].personId).toBe(SAMPLE_FLOW.people.preview[0].personId);
    expect(f.photos[0]).toEqual({ photoId: SAMPLE_FLOW.photos[0].photoId, itemName: null, thumbUrl: null });
  });
  it("the list is `{flows}` (or `{items}`), and the whole list of people comes a page at a time", () => {
    expect(parseFlowPage({ flows: [built] }).items).toHaveLength(1);
    expect(parseFlowPage({ items: [built] }).items).toHaveLength(1);
    const p = parsePeoplePage({ people: [person(SAMPLE_FLOW.people.preview[1].personId)], next_cursor: "abc" });
    expect(p).toMatchObject({ nextCursor: "abc", people: [{ name: "A", phoneHint: "••••3210" }] });
  });
  it("a photo with no name is called Photo 1, and Show the rest reads the whole list of people", async () => {
    const a = actions();
    const more = vi.fn(async () => ({ ok: true as const, people: SAMPLE_FLOW.people.preview, next: null }));
    view({ flow: { ...SAMPLE_FLOW, photos: [{ photoId: SAMPLE_FLOW.photos[0].photoId, itemName: null, thumbUrl: null }] }, a: { ...a, more } });
    expect(screen.getAllByText("Photo 1").length).toBeGreaterThan(0);
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Show the rest" })));
    expect(more).toHaveBeenCalledWith(SAMPLE_FLOW.id, null);
  });
});

describe("the screen: Tell, Review, Approve, Results", () => {
  it("Tell: the sentence and how; Make a plan starts the flow and the plan appears", async () => {
    const a = actions();
    view({ flow: null, a });
    const go = screen.getByRole("button", { name: "Make a plan" });
    expect(go).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Say what you want done, in one sentence."), { target: { value: "Remind everyone with a visit tomorrow" } });
    fireEvent.change(screen.getByLabelText("How"), { target: { value: "call" } });
    await act(async () => fireEvent.click(go));
    // the form's own request id goes along: a second press of the button is the same request
    expect(a.start).toHaveBeenCalledWith("Remind everyone with a visit tomorrow", "call", expect.stringMatching(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/));
    expect(await screen.findByText("Ready to review")).toBeInTheDocument();
  });
  it("Review: three boxes with the counts and the reasons; a person who is not ready is named with the reason and cannot be sent to", () => {
    view();
    expect(screen.getByText("9 of 12 can be reached. Only people who agreed, and are not on your do-not-call list, are called or messaged.")).toBeInTheDocument();
    expect(screen.getByText("Left out: 1 (on your do-not-call list)")).toBeInTheDocument();
    expect(document.querySelector('[data-person="00000000-0000-4000-8000-000000000013"]')).toHaveTextContent("no agreement recorded");
    expect(screen.getAllByLabelText(/^Question \d$/)).toHaveLength(2);
    expect(screen.getByText("Sample maroon saree", { selector: "span.text-sm" })).toBeInTheDocument();
    expect(document.querySelector('[data-part="sf-approve"]')).toHaveTextContent("I will call or message only these people, only between 10 am and 9 pm, and stop for anyone who says no.");
    // the word list is a best-effort filter, never a guarantee: the owner is the check, and the screen says so (never "cannot be asked")
    expect(document.querySelector('[data-part="sf-check"]')).toHaveTextContent("You are the check: read the sentence and every question above before you approve. Nothing is checked for you.");
    expect(document.body.textContent ?? "").not.toMatch(/cannot be asked|cannot ask|never asks/i);
  });
  it("Save sends the edited questions, the photos kept and, only when someone was taken off, who was taken off", async () => {
    const a = actions();
    view({ a });
    fireEvent.change(screen.getAllByLabelText(/^Question \d$/)[1], { target: { value: "Which time suits you?" } });
    fireEvent.click(within(document.querySelector('[data-photo="00000000-0000-4000-8000-000000000021"]') as HTMLElement).getByRole("button", { name: "Take off" }));
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Save changes" })));
    expect(a.save).toHaveBeenCalledWith(SAMPLE_FLOW.id, { questions: ["Would you like to come to our festival sale on Saturday?", "Which time suits you?"], photoIds: [] });
    // someone taken off is sent alone, as `removePersonIds` (the server keeps everyone else, also those not shown)
    fireEvent.click(within(document.querySelector('[data-person="00000000-0000-4000-8000-000000000012"]') as HTMLElement).getByRole("button", { name: "Take off" }));
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Save changes" })));
    expect(vi.mocked(a.save).mock.calls[1][1].removePersonIds).toEqual(["00000000-0000-4000-8000-000000000012"]);
    expect(vi.mocked(a.save).mock.calls[1][1].personIds).toBeUndefined();
  });
  it("only the owner approves; an admin sees why. Approve, then Start, then the results with totals first", async () => {
    view({ owner: false });
    expect(screen.queryByRole("button", { name: "Approve this plan" })).toBeNull();
    expect(screen.getByText("Only the owner can approve and start.")).toBeInTheDocument();
    cleanup();
    const a = actions();
    view({ a });
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Approve this plan" })));
    expect(a.approve).toHaveBeenCalledWith(SAMPLE_FLOW.id);
    await act(async () => fireEvent.click(await screen.findByRole("button", { name: "Start" })));
    expect(a.run).toHaveBeenCalled();
    const totals = document.querySelector('[data-part="sf-totals"]') as HTMLElement;
    expect(totals).toHaveTextContent("Could be reached9");
    expect(totals.compareDocumentPosition(document.querySelector("[data-result]") as HTMLElement) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(document.querySelector('[data-result="00000000-0000-4000-8000-000000000011"]')).toHaveTextContent("Said yes");
  });
  it("a refusal is drawn as its own closed sentence, and nothing changes on screen", async () => {
    const a = actions({ run: vi.fn(async () => ({ ok: false, error: "outbound_off" }) as FlowReply), approve: vi.fn(async () => ({ ok: false, error: "mfa" }) as FlowReply) });
    view({ flow: { ...SAMPLE_FLOW, state: "approved" }, a });
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Start" })));
    expect(await screen.findByRole("alert")).toHaveTextContent("Calling and messaging are not switched on yet, so nothing runs. The plan is saved.");
    expect(screen.getByText("Approved")).toBeInTheDocument();
  });
  it("a sentence the assistant could not plan asks for more detail and never shows people", () => {
    view({ flow: { ...SAMPLE_FLOW, needs: "more_detail", questions: [], people: { count: 0, ready: 0, notReady: {}, preview: [] } } });
    expect(screen.getByText(/Say it with more detail/)).toBeInTheDocument();
    expect(document.querySelector('[data-part="sf-people"]')).toBeNull();
  });
  it("in the mock nothing can be started or saved: every control that changes something is off", () => {
    view({ a: undefined });
    for (const name of ["Save changes", "Approve this plan"]) expect(screen.getByRole("button", { name })).toBeDisabled();
  });
  it("never types a phone number: the only numbers are hints, shown left to right", () => {
    view();
    for (const hint of document.querySelectorAll("[data-person] span[dir='ltr']")) expect(hint.textContent).toMatch(/^••••\d{4}$/);
    waitFor(() => undefined);
  });
});
