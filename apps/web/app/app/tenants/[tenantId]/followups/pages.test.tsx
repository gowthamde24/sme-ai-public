import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { parseDueList, parseLeadFollowup, parsePolicyVersion, parseQuestionDraft } from "@/lib/api/followups";
import { CHANNELS_OPEN_JSON, CURSOR, DRAFT, DRAFT_JSON, DUE_JSON, DUE_LIST_JSON, DUE_OLD_JSON, FOLLOWUP_JSON, FOLLOWUP_OLD_JSON, GATE_JSON, HASH, LEAD, OTHER_PERSON, PERSON, POLICY_JSON, QUESTION_JSON, REQ, TENANT } from "@/lib/api/followups-fixtures";
import { redirectMock, redirectTarget } from "@/test/helpers";

const requireUser = vi.fn();
const fetchTenant = vi.fn();
const api = vi.hoisted(() => ({ fetchLeadFollowup: vi.fn(), fetchDueList: vi.fn(), fetchPolicyVersions: vi.fn(), fetchQuestionDrafts: vi.fn() }));

vi.mock("next/navigation", () => ({
  redirect: (to: string) => redirectMock(to),
  notFound: () => {
    throw new Error("not found");
  },
  useRouter: () => ({ refresh: vi.fn() }),
}));
vi.mock("@/lib/auth/session", () => ({ requireUser: () => requireUser() }));
vi.mock("@/lib/api/client", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/client")>()), fetchTenant: (...a: unknown[]) => fetchTenant(...a) }));
vi.mock("@/lib/api/followups", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/api/followups")>();
  return { ...original, ...Object.fromEntries(Object.keys(api).map((k) => [k, (...a: unknown[]) => api[k as keyof typeof api](...a)])) };
});
vi.mock("./followup-actions", () => {
  const action = vi.fn(async () => undefined);
  return { recordTouchAction: action, createDraftAction: action, approveDraftAction: action, discardDraftAction: action, recordSentAction: action, createPolicyAction: action, syncQuestionsAction: action, decideQuestionAction: action };
});

import { createDraftAction } from "./followup-actions";
import LeadFollowupPage from "../leads/[leadId]/followup/page";
import QuestionsPage from "../requirements/[requirementId]/questions/page";
import DuePage from "./page";
import PolicyPage from "./policy/page";

const tenant = (role: string) => ({ id: TENANT, name: "Acme", slug: "acme", role });
const leadProps = (query: Record<string, string> = {}, leadId = LEAD, tenantId = TENANT) =>
  ({ params: Promise.resolve({ tenantId, leadId }), searchParams: Promise.resolve(query) }) as unknown as Parameters<typeof LeadFollowupPage>[0];
const tenantProps = { params: Promise.resolve({ tenantId: TENANT }), searchParams: Promise.resolve({}) } as unknown as Parameters<typeof DuePage>[0];
const dueProps = (query: Record<string, string | string[]>) => ({ params: Promise.resolve({ tenantId: TENANT }), searchParams: Promise.resolve(query) }) as unknown as Parameters<typeof DuePage>[0];
const policyProps = { searchParams: Promise.resolve({}), params: Promise.resolve({ tenantId: TENANT }) } as unknown as Parameters<typeof PolicyPage>[0];
const questionProps = (requirementId = REQ) => ({ params: Promise.resolve({ tenantId: TENANT, requirementId }) }) as unknown as Parameters<typeof QuestionsPage>[0];
const dueList = (items: unknown[], over: Record<string, unknown> = {}) => parseDueList({ items, next_cursor: null, policy_in_force: true, left_out: 0, ...over });
const lead = (over: Record<string, unknown> = {}) => parseLeadFollowup({ ...FOLLOWUP_JSON, ...over });
const draft = (over: Record<string, unknown>) => ({ ...DRAFT_JSON, ...over });
const noSendControl = () => {
  expect(screen.queryByRole("button", { name: /^send/i })).toBeNull();
  expect(screen.queryByRole("link", { name: /^send/i })).toBeNull();
};

beforeEach(() => {
  vi.clearAllMocks();
  vi.stubGlobal("crypto", { randomUUID: () => "77777777-7777-4777-8777-777777777777" });
  requireUser.mockResolvedValue({ id: PERSON, email: "e", accessToken: "tok", aal: "aal2" });
  fetchTenant.mockResolvedValue(tenant("owner"));
  api.fetchLeadFollowup.mockResolvedValue(lead());
  api.fetchDueList.mockResolvedValue(parseDueList(DUE_LIST_JSON));
  api.fetchPolicyVersions.mockResolvedValue([parsePolicyVersion(POLICY_JSON)]);
  api.fetchQuestionDrafts.mockResolvedValue([parseQuestionDraft(QUESTION_JSON)]);
});

describe("a Viewer sees nothing on any of these pages, and no data is asked of the API", () => {
  it.each([
    ["lead follow-up", () => LeadFollowupPage(leadProps()), "Follow-up"],
    ["due list", () => DuePage(tenantProps), "Follow-ups due"],
    ["policy", () => PolicyPage(policyProps), "The follow-up policy"],
    ["questions", () => QuestionsPage(questionProps()), "Questions for the customer"],
  ])("%s", async (_name, run, title) => {
    fetchTenant.mockResolvedValue(tenant("viewer"));
    render(await run());
    expect(screen.getByRole("heading", { name: title })).toBeInTheDocument();
    expect(screen.getByText("Follow-ups are shown to owners, admins and sales users.")).toBeInTheDocument();
    for (const fn of Object.values(api)) expect(fn).not.toHaveBeenCalled();
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.queryByText(BODY())).toBeNull();
  });
});
const BODY = () => /following up on my earlier message/;

describe("every page says follow-ups are drafts for a person to send outside the system", () => {
  it.each([
    ["lead follow-up", () => LeadFollowupPage(leadProps())],
    ["due list", () => DuePage(tenantProps)],
    ["policy", () => PolicyPage(policyProps)],
    ["questions", () => QuestionsPage(questionProps())],
  ])("%s", async (_name, run) => {
    render(await run());
    expect(screen.getAllByText(/drafts for you to send yourself/).length).toBeGreaterThan(0);
    noSendControl();
  });
});

describe("the lead's follow-up page", () => {
  it("is read with the user's own token for the chosen channel; no channel, or an unknown one, leaves the choice to the API", async () => {
    render(await LeadFollowupPage(leadProps({ channel: "whatsapp" })));
    expect(api.fetchLeadFollowup).toHaveBeenCalledWith("tok", TENANT, LEAD, "whatsapp");
    render(await LeadFollowupPage(leadProps({ channel: "carrier-pigeon" })));
    expect(api.fetchLeadFollowup).toHaveBeenLastCalledWith("tok", TENANT, LEAD, undefined);
    for (const odd of ["phone", "", "EMAIL", "email,whatsapp", "whatsapp ", "__proto__"]) {
      render(await LeadFollowupPage(leadProps({ channel: odd })));
      expect(api.fetchLeadFollowup).toHaveBeenLastCalledWith("tok", TENANT, LEAD, undefined); // dropped, never passed through, and no error page
      expect(screen.queryByRole("alert")).toBeNull();
    }
    render(await LeadFollowupPage({ ...leadProps(), searchParams: Promise.resolve({ channel: ["whatsapp", "email"] }) } as unknown as Parameters<typeof LeadFollowupPage>[0]));
    expect(api.fetchLeadFollowup).toHaveBeenLastCalledWith("tok", TENANT, LEAD, "whatsapp"); // a repeated parameter: the first one counts
    render(await LeadFollowupPage(leadProps()));
    expect(api.fetchLeadFollowup).toHaveBeenLastCalledWith("tok", TENANT, LEAD, undefined);
  });

  it("shows the gate in closed words, the engine's answer as guidance only, the drafts and the touches", async () => {
    render(await LeadFollowupPage(leadProps()));
    expect(screen.getByText("Nothing blocks a follow-up for this lead.")).toBeInTheDocument();
    expect(screen.getByText(/Guidance only: we check again/)).toBeInTheDocument();
    expect(screen.getByText("A follow-up draft can be made now. (This would be touch 2.)")).toBeInTheDocument();
    const drafts = within(screen.getByRole("list", { name: "Drafts, newest first" }));
    expect(drafts.getByLabelText("Draft text")).toHaveTextContent("following up on my earlier message");
    expect(within(screen.getByRole("list", { name: "Touches, newest first" })).getByText(/You sent it yourself/)).toBeInTheDocument();
  });

  it("a blocked lead shows why in closed words and the raw reason never appears", async () => {
    api.fetchLeadFollowup.mockResolvedValue(lead({ gate: { ...GATE_JSON, blocked: "key", policy_in_force: false }, decision: null }));
    render(await LeadFollowupPage(leadProps()));
    const list = within(screen.getByRole("list", { name: "What blocks a follow-up" }));
    expect(list.getByText("Follow-ups are not switched on yet. WhatsApp our team and we help you set how often to follow up.")).toBeInTheDocument();
    expect(list.getByText("This e-mail address or phone number is on the do-not-contact list.")).toBeInTheDocument();
    expect(screen.queryByText(/No guidance/)).toBeNull(); // a blocked lead has no guidance section: the block line says it
    expect(document.body.textContent).not.toMatch(/erased/i);
  });

  it.each([
    ["contact", "This person has asked not to be contacted."],
    ["key", "This e-mail address or phone number is on the do-not-contact list."],
    ["erased", "This contact has been erased: nothing new can be recorded about them."],
    ["consent", "There is no recorded consent for this channel, or no address for it."],
    ["unkeyed", "This contact has no suppression key recorded yet, so it cannot be contacted. Recording keys for existing contacts is not available on any screen yet."],
  ])("a lead the gate blocks (%s) shows the block once and no guidance, whatever decision it was sent", async (blocked, sentence) => {
    for (const decision of [
      { action: "stop", reason_code: blocked, terminal: false, touch_number: null, next_eligible_at: null, engine_version: "none" },
      { action: "draft_followup", reason_code: "eligible_now", terminal: false, touch_number: 2, next_eligible_at: "2026-10-07T06:30:00Z", engine_version: "1.0.0" },
    ]) {
      api.fetchLeadFollowup.mockResolvedValue(lead({ gate: { ...GATE_JSON, blocked }, decision }));
      const { unmount } = render(await LeadFollowupPage(leadProps()));
      expect(screen.getAllByText(sentence)).toHaveLength(1);
      expect(within(screen.getByRole("list", { name: "What blocks a follow-up" })).getByText(sentence)).toBeInTheDocument();
      expect(screen.queryByText(/can be made now/)).toBeNull();
      expect(screen.queryByText(/Guidance only/)).toBeNull();
      expect(screen.queryByRole("heading", { name: "What the rules say now" })).toBeNull();
      unmount();
    }
  });

  it("an owner and an admin see Approve with the draft's own fingerprint; the text shown is the text reviewed", async () => {
    for (const role of ["owner", "admin"]) {
      fetchTenant.mockResolvedValue(tenant(role));
      const { unmount } = render(await LeadFollowupPage(leadProps()));
      expect(screen.getByRole("button", { name: "Approve this text" })).toBeInTheDocument();
      expect((document.querySelector('input[name="state_hash"]') as HTMLInputElement).value).toBe(HASH);
      expect(screen.getByLabelText("Draft text")).toHaveTextContent(DRAFT_JSON.body);
      unmount();
    }
  });

  it("without the authenticator session the owner sees the notice instead of the Approve button", async () => {
    requireUser.mockResolvedValue({ id: PERSON, email: "e", accessToken: "tok", aal: "aal1", hasSecondFactor: true });
    render(await LeadFollowupPage(leadProps()));
    expect(screen.queryByRole("button", { name: "Approve this text" })).toBeNull();
    expect(screen.getByText(/Approving needs your two-step code/)).toBeInTheDocument();
  });

  it("Sales cannot approve; she can discard her own draft but not another person's", async () => {
    fetchTenant.mockResolvedValue(tenant("sales"));
    render(await LeadFollowupPage(leadProps()));
    expect(screen.queryByRole("button", { name: "Approve this text" })).toBeNull();
    expect(screen.getByRole("button", { name: "Discard this draft" })).toBeInTheDocument();
    api.fetchLeadFollowup.mockResolvedValue(lead({ drafts: [draft({ created_by: OTHER_PERSON })] }));
    document.body.innerHTML = "";
    render(await LeadFollowupPage(leadProps()));
    expect(screen.queryByRole("button", { name: "Discard this draft" })).toBeNull();
  });

  it("an approved draft offers 'Record: I sent it myself' and not Approve; a closed draft offers no action and shows no text", async () => {
    api.fetchLeadFollowup.mockResolvedValue(lead({ drafts: [draft({ status: "approved", approved_by: PERSON, approved_at: "2026-10-07T07:00:00+00:00" }), draft({ id: "dddddddd-dddd-4ddd-8ddd-ddddddddddd2", status: "discarded", discard_code: "superseded" })] }));
    render(await LeadFollowupPage(leadProps()));
    expect(screen.getAllByRole("button", { name: "Record: I sent it myself" })).toHaveLength(1);
    expect(screen.queryByRole("button", { name: "Approve this text" })).toBeNull();
    expect(screen.getAllByLabelText("Draft text")).toHaveLength(1);
    noSendControl();
  });

  it("the forms: the channel for a draft and the record of a touch; no free text for wording anywhere", async () => {
    render(await LeadFollowupPage(leadProps()));
    expect(screen.getByRole("button", { name: "Ask for a draft" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Record this" })).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(document.querySelector("textarea")).toBeNull();
  });

  it("malformed ids are not found; an unknown lead is not found; a rejected session goes to sign-in; an outage is said plainly", async () => {
    await expect(LeadFollowupPage(leadProps({}, "x"))).rejects.toThrow("not found");
    await expect(LeadFollowupPage(leadProps({}, LEAD, "x"))).rejects.toThrow("not found");
    api.fetchLeadFollowup.mockRejectedValue(new ApiRequestError(404, "not_found", "x"));
    await expect(LeadFollowupPage(leadProps())).rejects.toThrow("not found");
    api.fetchLeadFollowup.mockRejectedValue(new ApiAuthError("no"));
    expect(await redirectTarget(() => LeadFollowupPage(leadProps()))).toBe("/login");
    api.fetchLeadFollowup.mockRejectedValue(new ApiRequestError(503, "followups_unavailable", "x"));
    render(await LeadFollowupPage(leadProps()));
    expect(screen.getByRole("alert")).toHaveTextContent("Could not load this from the API.");
  });

  it.each([
    ["the API's own answer for a stopped lead (stop, with the stop reason)", { action: "stop", reason_code: "order_accepted", terminal: true, touch_number: null, next_eligible_at: null, engine_version: "none" }],
    ["an older answer that still says a draft can be made (the page must not believe it)", { action: "draft_followup", reason_code: "eligible_now", terminal: false, touch_number: 2, next_eligible_at: "2026-10-07T06:30:00Z", engine_version: "1.0.0" }],
  ])("a lead whose order was accepted shows the stop once and no guidance: %s", async (_name, decision) => {
    api.fetchLeadFollowup.mockResolvedValue(lead({ gate: { ...GATE_JSON, stopped: "order_accepted" }, decision }));
    render(await LeadFollowupPage(leadProps()));
    const blocks = within(screen.getByRole("list", { name: "What blocks a follow-up" }));
    expect(blocks.getByText("An order for this lead was accepted: follow-ups stop.")).toBeInTheDocument();
    expect(screen.getAllByText("An order for this lead was accepted: follow-ups stop.")).toHaveLength(1);
    expect(screen.queryByText(/can be made now/)).toBeNull();
    expect(screen.queryByText(/Guidance only/)).toBeNull();
    expect(screen.queryByRole("heading", { name: "What the rules say now" })).toBeNull();
    expect(screen.queryByText(/No guidance/)).toBeNull();
  });

  it("an engine outage on the API does not hide the lead's drafts and touches", async () => {
    api.fetchLeadFollowup.mockResolvedValue(lead({ decision: null }));
    render(await LeadFollowupPage(leadProps()));
    expect(screen.getByText(/No guidance could be given right now/)).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Drafts, newest first" })).toBeInTheDocument();
  });
});

describe("the lead's follow-up page across channels", () => {
  const WHATSAPP_OPEN_EMAIL_BLOCKED = [{ channel: "email", blocked: "consent" }, { channel: "whatsapp", blocked: null }];
  const tabs = () => within(screen.getByRole("navigation", { name: "Channel" }));

  it("shows E-mail then WhatsApp as links to the same lead, the current one marked, each with its state in closed words", async () => {
    api.fetchLeadFollowup.mockResolvedValue(lead({ channels: WHATSAPP_OPEN_EMAIL_BLOCKED }));
    render(await LeadFollowupPage(leadProps()));
    const links = tabs().getAllByRole("link");
    expect(links.map((l) => l.textContent)).toEqual(["E-mail", "WhatsApp"]);
    expect(links.map((l) => l.getAttribute("href"))).toEqual([`/app/tenants/${TENANT}/leads/${LEAD}/followup?channel=email`, `/app/tenants/${TENANT}/leads/${LEAD}/followup?channel=whatsapp`]);
    expect(links[0]).toHaveAttribute("aria-current", "page");
    expect(links[1]).not.toHaveAttribute("aria-current");
    const items = tabs().getAllByRole("listitem");
    expect(items[0]).toHaveTextContent("E-mail · no recorded consent or address");
    expect(items[1]).toHaveTextContent("WhatsApp · open");
    noSendControl();
  });

  it("the page is for the channel the API answered for: on WhatsApp the forms start on WhatsApp", async () => {
    api.fetchLeadFollowup.mockResolvedValue(lead({ channel: "whatsapp", default_channel: "whatsapp", channels: CHANNELS_OPEN_JSON, drafts: [] }));
    render(await LeadFollowupPage(leadProps()));
    expect(tabs().getAllByRole("link")[1]).toHaveAttribute("aria-current", "page");
    expect(document.querySelector('input[name="channel"]')).toHaveValue("whatsapp"); // the draft form's fixed channel
    expect((document.querySelector("#touch-channel") as HTMLSelectElement).value).toBe("whatsapp"); // the touch form's default
    expect(document.querySelector("#draft-channel")).toBeNull(); // there is no channel choice in the draft form
  });

  it("a blocked tab says why and offers no 'Ask for a draft'; recording a touch stays", async () => {
    api.fetchLeadFollowup.mockResolvedValue(lead({ gate: { ...GATE_JSON, blocked: "consent" }, channels: WHATSAPP_OPEN_EMAIL_BLOCKED, decision: null, drafts: [] }));
    render(await LeadFollowupPage(leadProps()));
    expect(within(screen.getByRole("list", { name: "What blocks a follow-up" })).getByText("There is no recorded consent for this channel, or no address for it.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Ask for a draft" })).toBeNull();
    expect(screen.getByRole("button", { name: "Record this" })).toBeInTheDocument();
  });

  it("a stopped lead shows both tabs as stopped, the stop once, and no 'Ask for a draft'", async () => {
    api.fetchLeadFollowup.mockResolvedValue(lead({ gate: { ...GATE_JSON, stopped: "order_accepted" }, channels: CHANNELS_OPEN_JSON, drafts: [] }));
    render(await LeadFollowupPage(leadProps()));
    expect(tabs().getAllByRole("listitem").map((i) => i.textContent)).toEqual(["E-mail · stopped", "WhatsApp · stopped"]);
    expect(screen.getAllByText("An order for this lead was accepted: follow-ups stop.")).toHaveLength(1);
    expect(screen.queryByRole("button", { name: "Ask for a draft" })).toBeNull();
  });

  it("EMPTY channels means 'not reported': only the loaded channel's gate is shown, the tabs carry no state, and no channel is called closed", async () => {
    api.fetchLeadFollowup.mockResolvedValue(parseLeadFollowup({ ...FOLLOWUP_OLD_JSON, drafts: [] }));
    render(await LeadFollowupPage(leadProps()));
    expect(tabs().getAllByRole("listitem").map((i) => i.textContent)).toEqual(["E-mail", "WhatsApp"]); // links, no state
    expect(screen.getByText("Nothing blocks a follow-up for this lead.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Ask for a draft" })).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/no channel|no open channel|not open|stopped|cannot be contacted/i);
  });

  it("EMPTY channels with a block on the loaded channel still shows that block, and only that", async () => {
    api.fetchLeadFollowup.mockResolvedValue(parseLeadFollowup({ ...FOLLOWUP_OLD_JSON, gate: { ...GATE_JSON, blocked: "key" }, decision: null, drafts: [] }));
    render(await LeadFollowupPage(leadProps()));
    expect(screen.getAllByText("This e-mail address or phone number is on the do-not-contact list.")).toHaveLength(1);
    expect(tabs().getAllByRole("listitem").map((i) => i.textContent)).toEqual(["E-mail", "WhatsApp"]);
    expect(screen.queryByRole("button", { name: "Ask for a draft" })).toBeNull();
  });

  it("a draft open on the OTHER channel is named with a link to it, and 'Ask for a draft' is not offered here", async () => {
    api.fetchLeadFollowup.mockResolvedValue(lead({ channel: "whatsapp", default_channel: "email", channels: CHANNELS_OPEN_JSON })); // the fixture draft is an e-mail draft, touch 2
    render(await LeadFollowupPage(leadProps({ channel: "whatsapp" })));
    const note = screen.getByText(/A draft for touch 2 is waiting on E-mail/);
    expect(within(note).getByRole("link", { name: "Open the E-mail tab" })).toHaveAttribute("href", `/app/tenants/${TENANT}/leads/${LEAD}/followup?channel=email`);
    expect(screen.queryByRole("button", { name: "Ask for a draft" })).toBeNull();
    expect(screen.getByRole("button", { name: "Record this" })).toBeInTheDocument();
  });

  it("a draft on THIS channel, or a closed draft on the other, does not hide the form or add the note", async () => {
    render(await LeadFollowupPage(leadProps())); // an open e-mail draft on the e-mail tab
    expect(screen.queryByText(/is waiting on/)).toBeNull();
    expect(screen.getByRole("button", { name: "Ask for a draft" })).toBeInTheDocument();
    document.body.innerHTML = "";
    api.fetchLeadFollowup.mockResolvedValue(lead({ channel: "whatsapp", channels: CHANNELS_OPEN_JSON, drafts: [draft({ status: "discarded", discard_code: "person" }), draft({ id: "dddddddd-dddd-4ddd-8ddd-ddddddddddd2", status: "recorded_sent", channel: "email" })] }));
    render(await LeadFollowupPage(leadProps({ channel: "whatsapp" })));
    expect(screen.queryByText(/is waiting on/)).toBeNull();
    expect(screen.getByRole("button", { name: "Ask for a draft" })).toBeInTheDocument();
  });

  it("the note names the channel of the draft that is open, and links to THAT tab", async () => {
    api.fetchLeadFollowup.mockResolvedValue(lead({ channel: "email", channels: CHANNELS_OPEN_JSON, drafts: [draft({ channel: "whatsapp" })] }));
    render(await LeadFollowupPage(leadProps({ channel: "email" })));
    const note = screen.getByText(/A draft for touch 2 is waiting on WhatsApp/);
    expect(within(note).getByRole("link", { name: "Open the WhatsApp tab" })).toHaveAttribute("href", `/app/tenants/${TENANT}/leads/${LEAD}/followup?channel=whatsapp`);
    expect(screen.queryByRole("button", { name: "Ask for a draft" })).toBeNull();
  });

  it("a tab change starts the forms afresh: the touch form's channel and a finished form's message do not carry over", async () => {
    api.fetchLeadFollowup.mockResolvedValue(lead({ channels: CHANNELS_OPEN_JSON }));
    const { rerender } = render(await LeadFollowupPage(leadProps({ channel: "email" })));
    expect((document.querySelector("#touch-channel") as HTMLSelectElement).value).toBe("email");
    vi.mocked(createDraftAction).mockResolvedValueOnce({ ok: true, message: "Made it on the first tab." });
    fireEvent.click(screen.getByRole("button", { name: "Ask for a draft" }));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Made it on the first tab."));
    api.fetchLeadFollowup.mockResolvedValue(lead({ channel: "whatsapp", default_channel: "email", channels: CHANNELS_OPEN_JSON, drafts: [] }));
    rerender(await LeadFollowupPage(leadProps({ channel: "whatsapp" })));
    expect((document.querySelector("#touch-channel") as HTMLSelectElement).value).toBe("whatsapp"); // an uncontrolled field would keep "email" if the form were not remounted
    expect(screen.queryByText("Made it on the first tab.")).toBeNull();
    expect(document.querySelector('input[name="channel"]')).toHaveValue("whatsapp");
  });

  it("a Viewer still sees nothing: no tabs, and nothing is asked of the API", async () => {
    fetchTenant.mockResolvedValue(tenant("viewer"));
    render(await LeadFollowupPage(leadProps()));
    expect(screen.queryByRole("navigation", { name: "Channel" })).toBeNull();
    expect(api.fetchLeadFollowup).not.toHaveBeenCalled();
  });
});

describe("the due list", () => {
  it("lists each lead with our sentence and a link to its follow-up page; a waiting draft is mentioned", async () => {
    api.fetchDueList.mockResolvedValue(dueList([...DUE_JSON, { ...DUE_JSON[0], lead_id: "44444444-4444-4444-8444-444444444444", action: "wait", reason_code: "not_yet_eligible", open_draft_id: DRAFT }]));
    render(await DuePage(tenantProps));
    const items = within(screen.getByRole("list", { name: "Leads with a follow-up" })).getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(items[0]).toHaveTextContent("Due now");
    expect(items[1]).toHaveTextContent("Not yet");
    expect(items[1]).toHaveTextContent("A draft is waiting");
    expect(within(items[0]).getByRole("link")).toHaveAttribute("href", `/app/tenants/${TENANT}/leads/${LEAD}/followup?channel=email`);
    expect(screen.getByText(/Worked out when you opened this page/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "The follow-up policy" })).toHaveAttribute("href", `/app/tenants/${TENANT}/followups/policy`);
  });

  it("one row per lead names each channel's state and opens the lead on its default channel; a waiting draft names its channel", async () => {
    const row = { ...DUE_JSON[0], channels: [{ channel: "email", blocked: "unkeyed" }, { channel: "whatsapp", blocked: null }], default_channel: "whatsapp", open_draft_id: DRAFT, open_draft_channel: "whatsapp" };
    api.fetchDueList.mockResolvedValue(dueList([row]));
    render(await DuePage(tenantProps));
    const items = within(screen.getByRole("list", { name: "Leads with a follow-up" })).getAllByRole("listitem");
    expect(items).toHaveLength(1);
    expect(items[0]).toHaveTextContent("E-mail: no suppression key yet · WhatsApp: open · opens on WhatsApp");
    expect(items[0]).toHaveTextContent("A draft is waiting on WhatsApp: open the lead to read and approve it.");
    expect(within(items[0]).getByRole("link")).toHaveAttribute("href", `/app/tenants/${TENANT}/leads/${LEAD}/followup?channel=whatsapp`);
    noSendControl();
  });

  it("an older API's rows (no channel fields) still list as before: no channel line, e-mail, the old draft sentence", async () => {
    api.fetchDueList.mockResolvedValue(parseDueList(DUE_OLD_JSON.map((r) => ({ ...r, open_draft_id: DRAFT })))); // an older API: a BARE list
    render(await DuePage(tenantProps));
    const item = within(screen.getByRole("list", { name: "Leads with a follow-up" })).getByRole("listitem");
    expect(item).toHaveTextContent("A draft is waiting: open the lead to read and approve it.");
    expect(item.textContent).not.toMatch(/opens on|E-mail:|WhatsApp:|not reported/);
    expect(within(item).getByRole("link")).toHaveAttribute("href", `/app/tenants/${TENANT}/leads/${LEAD}/followup?channel=email`);
  });

  it("says plainly when there is nothing, and when the API is down", async () => {
    api.fetchDueList.mockResolvedValue(dueList([]));
    render(await DuePage(tenantProps));
    expect(screen.getByText(/Nothing to follow up/)).toBeInTheDocument();
    api.fetchDueList.mockRejectedValue(new ApiRequestError(503, "followups_unavailable", "x"));
    render(await DuePage(tenantProps));
    expect(screen.getAllByRole("alert").at(-1)).toHaveTextContent("Could not load this from the API.");
  });
});

describe("the due list is a page: oldest first, a cursor, what was left out", () => {
  it("says it is oldest first and that leads with nothing to do are not listed", async () => {
    render(await DuePage(tenantProps));
    expect(screen.getByText("Oldest first. Leads that need no follow-up (replied, limit reached, closed, opted out) are not listed.")).toBeInTheDocument();
  });

  it("asks the API for the first page, or for the page after a cursor in the address", async () => {
    render(await DuePage(tenantProps));
    expect(api.fetchDueList).toHaveBeenLastCalledWith("tok", TENANT, undefined);
    render(await DuePage(dueProps({ after: CURSOR })));
    expect(api.fetchDueList).toHaveBeenLastCalledWith("tok", TENANT, CURSOR);
    render(await DuePage(dueProps({ after: [CURSOR, "other"] })));
    expect(api.fetchDueList).toHaveBeenLastCalledWith("tok", TENANT, CURSOR); // a repeated parameter: the first counts
  });

  it.each(["garbage with spaces", "../etc", "x".repeat(201), ""])("a cursor in the address that is not ours (%j) is ignored: the first page", async (bad) => {
    render(await DuePage(dueProps({ after: bad })));
    expect(api.fetchDueList).toHaveBeenLastCalledWith("tok", TENANT, undefined);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("shows 'Show the next leads' with the page's cursor when more follow, and not at the end", async () => {
    api.fetchDueList.mockResolvedValue(dueList(DUE_JSON, { next_cursor: CURSOR }));
    render(await DuePage(tenantProps));
    expect(screen.getByRole("link", { name: "Show the next leads" })).toHaveAttribute("href", `/app/tenants/${TENANT}/followups?after=${CURSOR}`);
    noSendControl();
    document.body.innerHTML = "";
    api.fetchDueList.mockResolvedValue(dueList(DUE_JSON));
    render(await DuePage(tenantProps));
    expect(screen.queryByRole("link", { name: "Show the next leads" })).toBeNull();
  });

  it("an empty page that has a next page says more follow and offers the link; an empty last page says nothing is waiting", async () => {
    api.fetchDueList.mockResolvedValue(dueList([], { next_cursor: CURSOR, left_out: 30 }));
    render(await DuePage(tenantProps));
    expect(screen.getByText("No lead on this page needs a follow-up now. More leads follow.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Show the next leads" })).toBeInTheDocument();
    expect(screen.queryByText(/Nothing to follow up/)).toBeNull();
    document.body.innerHTML = "";
    api.fetchDueList.mockResolvedValue(dueList([]));
    render(await DuePage(tenantProps));
    expect(screen.getByText("Nothing to follow up: no lead is waiting for a follow-up right now.")).toBeInTheDocument();
    expect(screen.queryByText(/More leads follow/)).toBeNull();
  });

  it("says how many candidates of the page were left out: one, several, none", async () => {
    api.fetchDueList.mockResolvedValue(dueList(DUE_JSON, { left_out: 1 }));
    render(await DuePage(tenantProps));
    expect(screen.getByText("1 lead on this page was left out: it cannot be contacted on any channel, or it changed while the list was made.")).toBeInTheDocument();
    document.body.innerHTML = "";
    api.fetchDueList.mockResolvedValue(dueList(DUE_JSON, { left_out: 7 }));
    render(await DuePage(tenantProps));
    expect(screen.getByText("7 leads on this page were left out: they cannot be contacted on any channel, or they changed while the list was made.")).toBeInTheDocument();
    document.body.innerHTML = "";
    api.fetchDueList.mockResolvedValue(dueList(DUE_JSON, { left_out: 0 }));
    render(await DuePage(tenantProps));
    expect(screen.queryByText(/left out/)).toBeNull();
  });

  it("with no policy in force it says so, lists nothing and offers no link", async () => {
    api.fetchDueList.mockResolvedValue(dueList([], { policy_in_force: false, next_cursor: CURSOR, left_out: 3 }));
    render(await DuePage(tenantProps));
    expect(screen.getByText("Follow-ups are not switched on yet. WhatsApp our team and we help you set how often to follow up.")).toBeInTheDocument();
    expect(screen.queryByRole("list", { name: "Leads with a follow-up" })).toBeNull();
    expect(screen.queryByRole("link", { name: "Show the next leads" })).toBeNull();
    expect(screen.queryByText(/left out/)).toBeNull();
  });

  it("an older API's bare list is shown as one page without a link", async () => {
    api.fetchDueList.mockResolvedValue(parseDueList(DUE_JSON));
    render(await DuePage(tenantProps));
    expect(within(screen.getByRole("list", { name: "Leads with a follow-up" })).getAllByRole("listitem")).toHaveLength(1);
    expect(screen.queryByRole("link", { name: "Show the next leads" })).toBeNull();
  });
});

describe("the policy page", () => {
  it("the owner sees the versions and the form to publish one", async () => {
    render(await PolicyPage(policyProps));
    const item = within(screen.getByRole("list", { name: "Policy versions, newest first" })).getByRole("listitem");
    expect(item).toHaveTextContent("Version 1");
    expect(item).toHaveTextContent("Touches at most3");
    expect(screen.getByRole("button", { name: "Publish this policy" })).toBeInTheDocument();
  });

  it("the owner without the authenticator session sees the notice instead of the form", async () => {
    requireUser.mockResolvedValue({ id: PERSON, email: "e", accessToken: "tok", aal: "aal1", hasSecondFactor: true });
    render(await PolicyPage(policyProps));
    expect(screen.queryByRole("button", { name: "Publish this policy" })).toBeNull();
    expect(screen.getByText(/Publishing a policy needs your two-step code/)).toBeInTheDocument();
  });

  it.each(["admin", "sales"])("a %s user reads the versions but is not offered the form", async (role) => {
    fetchTenant.mockResolvedValue(tenant(role));
    render(await PolicyPage(policyProps));
    expect(screen.getByText("Only the owner publishes a policy.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Publish this policy" })).toBeNull();
    expect(screen.getByRole("list", { name: "Policy versions, newest first" })).toBeInTheDocument();
  });

  it("with no version it says no draft can be made yet", async () => {
    api.fetchPolicyVersions.mockResolvedValue([]);
    render(await PolicyPage(policyProps));
    expect(screen.getByText(/No policy yet/)).toBeInTheDocument();
  });
});

describe("the questions page", () => {
  it("shows the stored questions with approve and discard, and the update button; no free text", async () => {
    render(await QuestionsPage(questionProps()));
    expect(api.fetchQuestionDrafts).toHaveBeenCalledWith("tok", TENANT, REQ, false);
    expect(screen.getByLabelText("Draft text")).toHaveTextContent("Which city should we deliver to?");
    expect(screen.getByRole("button", { name: "Approve this question" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Discard this question" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Update the questions from the requirement" })).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).toBeNull();
    noSendControl();
  });

  it("an approved question can be discarded but not approved again; a discarded one shows no text and no buttons", async () => {
    api.fetchQuestionDrafts.mockResolvedValue([
      parseQuestionDraft({ ...QUESTION_JSON, status: "approved", decided_by: PERSON, decided_at: "2026-10-07T07:00:00+00:00" }),
      parseQuestionDraft({ ...QUESTION_JSON, id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbb2", status: "discarded", decided_by: PERSON, decided_at: "2026-10-07T07:00:00+00:00", discard_code: "person" }),
    ]);
    render(await QuestionsPage(questionProps()));
    expect(screen.queryByRole("button", { name: "Approve this question" })).toBeNull();
    expect(screen.getAllByRole("button", { name: "Discard this question" })).toHaveLength(1);
    expect(screen.getAllByLabelText("Draft text")).toHaveLength(1);
  });

  it("says so when none are stored; an unknown requirement is not found", async () => {
    api.fetchQuestionDrafts.mockResolvedValue([]);
    render(await QuestionsPage(questionProps()));
    expect(screen.getByText(/No questions stored/)).toBeInTheDocument();
    api.fetchQuestionDrafts.mockRejectedValue(new ApiRequestError(404, "not_found", "x"));
    await expect(QuestionsPage(questionProps())).rejects.toThrow("not found");
    await expect(QuestionsPage(questionProps("x"))).rejects.toThrow("not found");
  });
});
