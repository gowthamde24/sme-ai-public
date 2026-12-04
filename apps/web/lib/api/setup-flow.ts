import { ApiContractError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";
import { bad, int, iso, list, oneOf, optIso, optStr, rec, str, uuid, word } from "./shape";

/**
 * The one easy setup flow (C1's docs/contracts/setup-flow.md, 2 Dec 2026; API flag SETUP_FLOW, 404 while off). The owner says one sentence; the assistant makes a PLAN (people, questions, photos); nothing is called or sent until the Owner
 * approves (second factor). SERVER ONLY, the signed-in person's own token. The people are chosen by the server: no number is ever typed here. Every answer is checked; a body that is not the contract is an ApiContractError.
 * Personal data: a person's name and the last digits of the number are shown to the people who may see them and never logged or put in an address.
 */
export const FLOW_STATES = ["drafted", "reviewing", "approved", "running", "done", "cancelled", "failed"] as const;
export type FlowState = (typeof FLOW_STATES)[number];
export const FLOW_CHANNELS = ["call", "whatsapp", "either"] as const;
export type FlowChannel = (typeof FLOW_CHANNELS)[number];
export const BLOCKED = ["no_agreement", "do_not_call", "no_phone", "not_indian_number", "no_whatsapp_consent"] as const;
export type Blocked = (typeof BLOCKED)[number];
export const SENTENCE = { min: 5, max: 400 } as const;
export const QUESTION = { min: 3, max: 200, most: 8 } as const;
export const MOST_PHOTOS = 4;
export const MOST_PEOPLE = 50;

export type FlowPerson = { personId: string; name: string; phoneHint: string; ready: boolean; blocked: Blocked | null };
/** `itemName` and `thumbUrl` are null for now (C1, 2 Dec: the name and picture are read from the catalogue by `photoId`): the screen says "Photo 1" until it has a name. */
export type FlowPhoto = { photoId: string; itemName: string | null; thumbUrl: string | null };
export type SetupFlow = {
  id: string;
  state: FlowState;
  sentence: string;
  channel: FlowChannel;
  /** "more_detail": the sentence could not be made into a plan; the screen asks for more detail and never invents people. */
  needs: "more_detail" | null;
  people: { count: number; ready: number; notReady: Record<string, number>; preview: FlowPerson[] };
  questions: string[];
  photos: FlowPhoto[];
  createdAt: string;
  approvedAt: string | null;
  run: { startedAt: string | null; finishedAt: string | null } | null;
};
export const REPLIES = ["yes", "no", "maybe", "unclear"] as const;
export const PERSON_STATES = ["waiting", "called", "no_answer", "messaged", "skipped"] as const;
export type PersonResult = { personId: string; name: string; phoneHint: string; state: (typeof PERSON_STATES)[number]; reply: (typeof REPLIES)[number] | null; note: string | null; blocked: Blocked | null };
export type FlowTotals = { people: number; ready: number; called: number; answered: number; yes: number; no: number; maybe: number; noAnswer: number; messaged: number; notReady: number };
export type FlowResults = { totals: FlowTotals; people: PersonResult[] };
export type FlowPage = { items: SetupFlow[]; nextCursor: string | null };
export type PeoplePage = { people: FlowPerson[]; nextCursor: string | null };
/** `removePersonIds` takes these people off (C1, 2 Dec: ignored when not in the plan). It is sent ALONE, never with `personIds`: both together are a 422 plan_conflict. */
export type PlanPatch = { questions?: string[]; photoIds?: string[]; personIds?: string[]; removePersonIds?: string[] };

const base = (tenantId: string): string => {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("tenant id");
  return `/v1/tenants/${tenantId}/setup-flows`;
};
const flowPath = (tenantId: string, flowId: string, tail = ""): string => {
  if (!isCanonicalUuid(flowId)) throw new ApiContractError("flow id");
  return `${base(tenantId)}/${flowId}${tail}`;
};
const blocked = (v: unknown): Blocked | null => (v === null || v === undefined ? null : oneOf(v, BLOCKED, "blocked"));
/** A picture address: https, short, nothing else (a thumbnail is only ever shown as a picture). */
const thumb = (v: unknown): string | null => (typeof v === "string" && v.length <= 600 && /^https:\/\/[^\s"'<>]+$/.test(v) ? v : null);

/** One person of the plan: C1's built shape names the id `id` (the text of the contract said `person_id`): either is read. Only a hint of the number, never the number. */
function parsePerson(p: unknown): FlowPerson {
  const r = rec(p, "person");
  return { personId: uuid(r.id ?? r.person_id, "person id"), name: str(r.name, "name", 200), phoneHint: str(r.phone_hint, "phone_hint", 20), ready: r.ready === true, blocked: blocked(r.blocked) };
}

export function parseSetupFlow(raw: unknown): SetupFlow {
  const x = rec(raw, "setup flow");
  const plan = rec(x.plan, "plan");
  const people = rec(plan.people, "plan people");
  const notReady: Record<string, number> = {};
  const nr = people.not_ready === undefined || people.not_ready === null ? {} : rec(people.not_ready, "not_ready");
  for (const [k, v] of Object.entries(nr).slice(0, 20)) notReady[word(k, "not_ready key")] = int(v, "not_ready count", 0, 100_000);
  const run = x.run === null || x.run === undefined ? null : rec(x.run, "run");
  return {
    id: uuid(x.id, "id"),
    state: oneOf(x.state, FLOW_STATES, "state"),
    sentence: str(x.sentence, "sentence", 600),
    channel: oneOf(x.channel, FLOW_CHANNELS, "channel"),
    needs: x.needs === "more_detail" ? "more_detail" : null,
    people: {
      count: int(people.count, "people count", 0, 100_000),
      ready: int(people.ready, "people ready", 0, 100_000),
      notReady,
      preview: list(people.preview ?? [], "people preview", 20).map(parsePerson),
    },
    questions: list(plan.questions ?? [], "questions", QUESTION.most).map((q) => str(q, "question", QUESTION.max)),
    photos: list(plan.photos ?? [], "photos", MOST_PHOTOS).map((p): FlowPhoto => {
      const r = rec(p, "photo");
      return { photoId: uuid(r.photo_id, "photo_id"), itemName: optStr(r.item_name, "item_name", 200), thumbUrl: thumb(r.thumb_url) };
    }),
    createdAt: iso(x.created_at, "created_at"),
    approvedAt: optIso(x.approved_at, "approved_at"),
    run: run ? { startedAt: optIso(run.started_at, "started_at"), finishedAt: optIso(run.finished_at, "finished_at") } : null,
  };
}
export function parseFlowPage(raw: unknown): FlowPage {
  const x = rec(raw, "setup flows");
  // C1's built list is `{flows: [...]}` (the text of the contract said `items`): either is read
  return { items: list(x.flows ?? x.items, "flows", 100).map(parseSetupFlow), nextCursor: optStr(x.next_cursor, "next_cursor", 500) };
}
export function parsePeoplePage(raw: unknown): PeoplePage {
  const x = rec(raw, "setup flow people");
  return { people: list(x.people, "people", 100).map(parsePerson), nextCursor: optStr(x.next_cursor, "next_cursor", 500) };
}
export function parseFlowResults(raw: unknown): FlowResults {
  const x = rec(raw, "results");
  const t = rec(x.totals, "totals");
  const n = (k: string) => int(t[k], k, 0, 100_000);
  return {
    totals: { people: n("people"), ready: n("ready"), called: n("called"), answered: n("answered"), yes: n("yes"), no: n("no"), maybe: n("maybe"), noAnswer: n("no_answer"), messaged: n("messaged"), notReady: n("not_ready") },
    people: list(x.people ?? [], "people", 200).map((p): PersonResult => {
      const r = rec(p, "person result");
      return {
        personId: uuid(r.person_id, "person_id"),
        name: str(r.name, "name", 200),
        phoneHint: str(r.phone_hint, "phone_hint", 20),
        state: oneOf(r.state, PERSON_STATES, "state"),
        reply: r.reply === null || r.reply === undefined ? null : oneOf(r.reply, REPLIES, "reply"),
        note: optStr(r.note, "note", 300),
        blocked: blocked(r.blocked),
      };
    }),
  };
}
/** What a change sends: only what changed; a question outside 3 to 200 characters, more than 8, more than 4 photos, or an id that is not one is refused here. */
export function planBody(p: PlanPatch): Record<string, unknown> {
  const body: Record<string, unknown> = {};
  if (p.questions) {
    if (p.questions.length < 1 || p.questions.length > QUESTION.most || p.questions.some((q) => q.trim().length < QUESTION.min || q.trim().length > QUESTION.max)) bad("questions");
    body.questions = p.questions.map((q) => q.trim());
  }
  if (p.photoIds) {
    if (p.photoIds.length > MOST_PHOTOS || p.photoIds.some((i) => !isCanonicalUuid(i))) bad("photo ids");
    body.photo_ids = p.photoIds;
  }
  if (p.personIds) {
    if (p.personIds.length > MOST_PEOPLE || p.personIds.some((i) => !isCanonicalUuid(i))) bad("person ids");
    body.person_ids = p.personIds;
  }
  if (p.removePersonIds) {
    if (p.personIds) bad("person_ids and remove_person_ids together");
    if (p.removePersonIds.length > MOST_PEOPLE || p.removePersonIds.some((i) => !isCanonicalUuid(i))) bad("remove person ids");
    body.remove_person_ids = p.removePersonIds;
  }
  if (Object.keys(body).length === 0) bad("plan change");
  return body;
}
const post = (token: string, path: string, body?: unknown) => apiRequest(path, token, { method: "POST", ...(body === undefined ? {} : { body: JSON.stringify(body) }) });

/** `id` (a uuid made once for the form) makes a repeated press the same request: C1 answers the same flow without asking the model again (2 Dec 2026). */
export async function createSetupFlow(token: string, tenantId: string, sentence: string, channel: FlowChannel, id?: string): Promise<SetupFlow> {
  const s = sentence.trim();
  if (s.length < SENTENCE.min || s.length > SENTENCE.max) bad("sentence");
  if (id !== undefined && !isCanonicalUuid(id)) bad("request id");
  return parseSetupFlow(await post(token, base(tenantId), { sentence: s, channel: oneOf(channel, FLOW_CHANNELS, "channel"), ...(id ? { id } : {}) }));
}
export const listSetupFlows = async (token: string, tenantId: string): Promise<FlowPage> => parseFlowPage(await apiRequest(`${base(tenantId)}?limit=10`, token));
export const getSetupFlow = async (token: string, tenantId: string, flowId: string): Promise<SetupFlow> => parseSetupFlow(await apiRequest(flowPath(tenantId, flowId), token));
export const putFlowPlan = async (token: string, tenantId: string, flowId: string, patch: PlanPatch): Promise<SetupFlow> => parseSetupFlow(await apiRequest(flowPath(tenantId, flowId, "/plan"), token, { method: "PUT", body: JSON.stringify(planBody(patch)) }));
export const approveSetupFlow = async (token: string, tenantId: string, flowId: string): Promise<SetupFlow> => parseSetupFlow(await post(token, flowPath(tenantId, flowId, "/approve")));
/** `run` answers 202 with the flow (state `running`); the screen then reads the flow again. */
export async function runSetupFlow(token: string, tenantId: string, flowId: string): Promise<void> {
  await post(token, flowPath(tenantId, flowId, "/run"));
}
export async function cancelSetupFlow(token: string, tenantId: string, flowId: string): Promise<void> {
  await post(token, flowPath(tenantId, flowId, "/cancel"));
}
/** The whole list of people, paged (`GET /{id}/people`, at most 100 a page): the plan itself shows only the first 20. */
export const getFlowPeople = async (token: string, tenantId: string, flowId: string, cursor: string | null): Promise<PeoplePage> =>
  parsePeoplePage(await apiRequest(`${flowPath(tenantId, flowId, "/people")}?${new URLSearchParams({ limit: "100", ...(cursor ? { cursor } : {}) })}`, token));
export const getFlowResults = async (token: string, tenantId: string, flowId: string): Promise<FlowResults> => parseFlowResults(await apiRequest(flowPath(tenantId, flowId, "/results"), token));
