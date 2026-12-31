"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { ApiAuthError, ApiContractError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import {
  approveSetupFlow,
  cancelSetupFlow,
  createSetupFlow,
  FLOW_CHANNELS,
  getFlowPeople,
  getFlowResults,
  getSetupFlow,
  putFlowPlan,
  runSetupFlow,
  type FlowChannel,
  type FlowPerson,
  type FlowResults,
  type PlanPatch,
  type SetupFlow,
} from "@/lib/api/setup-flow";
import { requireUser } from "@/lib/auth/session";
import { setupFlowScreens } from "@/lib/screens/flag";

/** The closed words a refusal can be drawn as (`sf.err.*`): C1's setup-flow.md codes, plus our own. */
export type FlowError = "forbidden" | "mfa" | "invalid" | "down" | "plan_not_allowed" | "plan_too_short" | "plan_too_long" | "plan_limit" | "nobody_ready" | "outbound_off" | "not_approved" | "too_many_people" | "planner_unavailable" | "ai_limit" | "not_approvable" | "stale";
export type FlowReply = { ok: true; flow: SetupFlow; results: FlowResults | null } | { ok: false; error: FlowError };

const CODES: readonly string[] = ["plan_not_allowed", "nobody_ready", "outbound_off", "not_approved", "too_many_people", "planner_unavailable", "ai_limit", "not_approvable"];

/** Who may do what: write = Owner and Admin; approve, run and cancel = the Owner alone (the API also asks for the second factor). Only while the screen is really on (`mock` changes nothing). */
async function gate(tenantId: string, ownerOnly: boolean): Promise<{ token: string } | FlowError> {
  const user = await requireUser();
  if (!isCanonicalUuid(tenantId) || setupFlowScreens() !== "on") return "forbidden";
  try {
    const role = (await fetchTenant(user.accessToken, tenantId)).role;
    if (role !== "owner" && !(role === "admin" && !ownerOnly)) return "forbidden";
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    return "down";
  }
  return { token: user.accessToken };
}
function refused(error: unknown): FlowReply {
  if (error instanceof ApiAuthError) redirect("/login");
  if (error instanceof ApiContractError) return { ok: false, error: "invalid" };
  if (error instanceof ApiRequestError) {
    const word = error.code === "mfa_required" ? "mfa_required" : (error.reason ?? error.code);
    if (word === "mfa_required") return { ok: false, error: "mfa" };
    // C1, 2 Dec 2026: ten new plans an hour for a workspace (`429 ai_limit`, reason plan_limit_reached); a refused sentence says why (too_short, too_long, not_allowed)
    if (word === "plan_limit_reached") return { ok: false, error: "plan_limit" };
    if (error.code === "plan_not_allowed") return { ok: false, error: error.reason === "too_short" ? "plan_too_short" : error.reason === "too_long" ? "plan_too_long" : "plan_not_allowed" };
    if (CODES.includes(word)) return { ok: false, error: word as FlowError };
    if (error.status === 403) return { ok: false, error: "forbidden" };
    if (word === "plan_conflict" || word === "not_editable") return { ok: false, error: "stale" };
    if (error.status === 409) return { ok: false, error: "stale" };
    if (error.status === 422) return { ok: false, error: "invalid" };
  }
  return { ok: false, error: "down" };
}
const back = (tenantId: string) => revalidatePath(`/app/tenants/${tenantId}/my-assistant/setup-flow`);

export async function startFlowAction(tenantId: string, sentence: string, channel: string, requestId?: string): Promise<FlowReply> {
  const g = await gate(tenantId, false);
  if (typeof g === "string") return { ok: false, error: g };
  if (!(FLOW_CHANNELS as readonly string[]).includes(channel)) return { ok: false, error: "invalid" };
  try {
    const flow = await createSetupFlow(g.token, tenantId, sentence, channel as FlowChannel, typeof requestId === "string" ? requestId : undefined);
    back(tenantId);
    return { ok: true, flow, results: null };
  } catch (error) {
    return refused(error);
  }
}
export async function savePlanAction(tenantId: string, flowId: string, patch: PlanPatch): Promise<FlowReply> {
  const g = await gate(tenantId, false);
  if (typeof g === "string") return { ok: false, error: g };
  try {
    const flow = await putFlowPlan(g.token, tenantId, flowId, patch);
    back(tenantId);
    return { ok: true, flow, results: null };
  } catch (error) {
    return refused(error);
  }
}
export async function approveFlowAction(tenantId: string, flowId: string): Promise<FlowReply> {
  const g = await gate(tenantId, true);
  if (typeof g === "string") return { ok: false, error: g };
  try {
    const flow = await approveSetupFlow(g.token, tenantId, flowId);
    back(tenantId);
    return { ok: true, flow, results: null };
  } catch (error) {
    return refused(error);
  }
}
/** Run and cancel answer without the flow the screen needs: it is read again, with its results. */
async function again(token: string, tenantId: string, flowId: string): Promise<FlowReply> {
  const flow = await getSetupFlow(token, tenantId, flowId);
  const results = await getFlowResults(token, tenantId, flowId).catch(() => null);
  back(tenantId);
  return { ok: true, flow, results };
}
export async function runFlowAction(tenantId: string, flowId: string): Promise<FlowReply> {
  const g = await gate(tenantId, true);
  if (typeof g === "string") return { ok: false, error: g };
  try {
    await runSetupFlow(g.token, tenantId, flowId);
    return await again(g.token, tenantId, flowId);
  } catch (error) {
    return refused(error);
  }
}
export async function cancelFlowAction(tenantId: string, flowId: string): Promise<FlowReply> {
  const g = await gate(tenantId, true);
  if (typeof g === "string") return { ok: false, error: g };
  try {
    await cancelSetupFlow(g.token, tenantId, flowId);
    return await again(g.token, tenantId, flowId);
  } catch (error) {
    return refused(error);
  }
}
/** "Refresh" while it runs: the flow and its results as they are now (Owner, Admin). */
export async function refreshFlowAction(tenantId: string, flowId: string): Promise<FlowReply> {
  const g = await gate(tenantId, false);
  if (typeof g === "string") return { ok: false, error: g };
  try {
    return await again(g.token, tenantId, flowId);
  } catch (error) {
    return refused(error);
  }
}

/** "Show the rest": the next page of the plan's people (Owner, Admin). */
export async function morePeopleAction(tenantId: string, flowId: string, cursor: string | null): Promise<{ ok: true; people: FlowPerson[]; next: string | null } | { ok: false; error: FlowError }> {
  const g = await gate(tenantId, false);
  if (typeof g === "string") return { ok: false, error: g };
  try {
    const page = await getFlowPeople(g.token, tenantId, flowId, cursor);
    return { ok: true, people: page.people, next: page.nextCursor };
  } catch (error) {
    const r = refused(error);
    return { ok: false, error: r.ok ? "down" : r.error };
  }
}
