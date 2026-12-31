"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { audienceTo } from "@/components/v2/app/campaigns/audience-to";
import { addDays, check, compose, indiaClock, nameOf, plan, whenProblem, type Fields, type MessageKind, type Problem, type When } from "@/components/v2/app/campaigns/school-message";
import { appT } from "@/i18n/app";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { addRecipientsFromLedger, approveCampaign, clearRecipients, getCampaign, putCampaign } from "@/lib/api/campaigns";
import { isCanonicalUuid } from "@/lib/api/crm";
import { listProgrammes, putAnnouncementAudience } from "@/lib/api/education";
import { requireUser } from "@/lib/auth/session";
import { schoolMessagesEnabled } from "@/lib/screens/school-messages";

import { campaignStateAction } from "../campaigns/actions";
import { campaignRefusalOf } from "../campaigns/campaign-refusals";

const KINDS: readonly MessageKind[] = ["exam", "event", "holiday", "ptm", "info", "fee_due"];
type Failed = { ok: false; error: string; field?: keyof Fields; problem?: Problem };
export type PrepareInput = { kind: MessageKind; fields: Fields; when: When; audience: { mode: "all" | "class"; programmeId: string; groupId: string } };
export type Prepared = { ok: true; campaignId: string; added: number; skipped: number; className: string } | Failed;

/**
 * "Check and send" of the simple message form (31 Dec 2026): the campaign is made HERE from the answers, with the same functions the form drew the bubble with (the browser's own text is never used): its name, its words in the school's language (C1's fixed texts), its steps from
 * the day and time chosen, and its audience (the whole school, or one class or section; a fee reminder: the parents who still owe). The page makes the campaign's id, so a second press is a retry. Nothing is sent here: the next page asks the Owner to send.
 */
export async function prepareMessageAction(tenantId: string, campaignId: string, input: PrepareInput): Promise<Prepared> {
  const user = await requireUser();
  const lang = await getLang();
  const t = appT(lang);
  if (!isCanonicalUuid(tenantId) || !(await schoolMessagesEnabled(user.accessToken, tenantId)) || !isCanonicalUuid(campaignId) || !KINDS.includes(input?.kind)) return { ok: false, error: t("camp.err.invalid") };
  const fields = input.fields as Fields;
  const problems = check(input.kind, fields, indiaClock().day);
  const bad = Object.keys(problems)[0] as keyof Fields | undefined;
  if (bad) return { ok: false, error: t("msf.f.err"), field: bad, problem: problems[bad] };
  const mode = input.audience?.mode;
  if (input.kind !== "fee_due" && mode !== "all" && mode !== "class") return { ok: false, error: t("camp.err.invalid") };
  try {
    // the class's name comes from the school's own list, not from the browser
    let className = "";
    let target: { scope: "all" } | { scope: "programme"; programmeId: string } | { scope: "group"; groupId: string } = { scope: "all" };
    if (input.kind !== "fee_due" && mode === "class") {
      const programmes = await listProgrammes(user.accessToken, tenantId);
      const prog = programmes.find((p) => p.id === input.audience.programmeId);
      if (!prog) return { ok: false, error: t("camp.err.invalid") };
      const group = input.audience.groupId ? prog.groups.find((g) => g.id === input.audience.groupId) : undefined;
      if (input.audience.groupId && !group) return { ok: false, error: t("camp.err.invalid") };
      className = group ? `${prog.name} ${group.label}` : prog.name;
      target = group ? { scope: "group", groupId: group.id } : { scope: "programme", programmeId: prog.id };
    }
    // a message that is already approved, running or done is never changed from here: only a draft is made again
    const existing = await getCampaign(user.accessToken, tenantId, campaignId).catch((e: unknown) => (e instanceof ApiRequestError && e.status === 404 ? null : Promise.reject(e)));
    if (existing && (existing.status !== "draft" || existing.kind !== input.kind)) return { ok: false, error: t("camp.err.invalid") };
    const wp = whenProblem(input.kind, fields, input.when, indiaClock());
    if (wp) return { ok: false, error: t(`msf.err.${wp}` as "msf.err.past") };
    const p = plan(input.kind, fields, input.when, indiaClock());
    if (!p) return { ok: false, error: t("msf.f.err"), field: "first" };
    const text = compose(input.kind, fields, lang as "en" | "te" | "hi" | "kn", className);
    const name = nameOf(input.kind, fields, className, t(`msg.kind.${input.kind}` as "msg.title"));
    // the same draft again: its old list goes FIRST (if that fails nothing else has changed), then the message is saved and the list made anew
    if (existing) await clearRecipients(user.accessToken, tenantId, campaignId);
    const saved = await putCampaign(user.accessToken, tenantId, campaignId, { name, kind: input.kind, language: lang as "en", waTemplateId: null, messageText: text, steps: p.steps, callAfterStep: null, callWaitHours: 24 });
    let added = 0;
    let skipped = 0;
    if (input.kind === "fee_due") {
      // the parents who still owe AND whose due day has not gone by: a reminder goes ON or BEFORE the due day, so a parent already past it would get nothing (and must not be counted). The day counts from today, or from tomorrow when today's time has gone by.
      const clock = indiaClock();
      const [h, m] = (p.steps[p.steps.length - 1]?.time ?? "10:00").split(":").map(Number);
      const from = clock.minutes < h * 60 + m ? clock.day : addDays(clock.day, 1);
      const out = await addRecipientsFromLedger(user.accessToken, tenantId, saved.campaign.id, { due_from: from, due_to: addDays(from, 365), party: "student" });
      added = out.added;
      skipped = out.skipped.length;
    } else {
      const out = await putAnnouncementAudience(user.accessToken, tenantId, saved.campaign.id, { ...target, date: p.anchor });
      added = out.added;
      skipped = out.skipped.length;
    }
    revalidatePath(`/app/tenants/${tenantId}/announcements`);
    return { ok: true, campaignId: saved.campaign.id, added, skipped, className };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    try {
      return { ok: false, error: t(campaignRefusalOf(error).key as "today.err.generic") };
    } catch (e) {
      if (e instanceof ApiAuthError) redirect("/login");
      throw e;
    }
  }
}

/** "Stop this message": a planned or running message is cancelled (messages not yet sent do not go; nothing sent is taken back). The same call as the campaign page's Cancel, kept to the Owner by the API. */
export async function stopMessageAction(tenantId: string, campaignId: string): Promise<{ ok: true } | { ok: false; error: string }> {
  const out = await campaignStateAction(tenantId, campaignId, "cancel");
  if (out.ok) {
    revalidatePath(`/app/tenants/${tenantId}/announcements`);
    return { ok: true };
  }
  return { ok: false, error: out.error };
}

/**
 * "Send to N parents" (the Owner): the SERVER looks at who the saved message goes to once more before it approves, not only the button on the page: a message of a school (flag on) that is still a draft, and whose saved audience can be shown (the whole school, or a class or section that is still in the school's list), is approved with the hash the Owner saw; anything else is refused in plain words and nothing is approved. A fee reminder has the ledger's own audience (no class). Everything else (the second code, a changed message) is the campaign approval's own.
 */
export async function approveMessageAction(tenantId: string, campaignId: string, samplesSha256: string): Promise<{ ok: true; planned: number; past: number; sendingOn: boolean } | { ok: false; error: string; mfa?: boolean; changed?: boolean }> {
  const user = await requireUser();
  const t = appT(await getLang());
  if (!isCanonicalUuid(tenantId) || !isCanonicalUuid(campaignId) || !(await schoolMessagesEnabled(user.accessToken, tenantId))) return { ok: false, error: t("camp.err.invalid") };
  try {
    const campaign = await getCampaign(user.accessToken, tenantId, campaignId);
    if (campaign.status !== "draft" || !KINDS.includes(campaign.kind as MessageKind)) return { ok: false, error: t("camp.err.invalid") };
    if (campaign.kind !== "fee_due") {
      // a class list that cannot be read is "try again" (it may be only a slow moment); an id that is not in it is "choose it again"
      const programmes = await listProgrammes(user.accessToken, tenantId).catch((e: unknown) => { if (e instanceof ApiAuthError) throw e; return null; });
      const to = audienceTo(campaign.audience_filter, programmes ?? []);
      if (to.kind === "unknown") return { ok: false, error: t(programmes === null ? "msf.c.class.retry" : "msf.c.class.unknown") };
    }
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    return { ok: false, error: t("today.err.generic") };
  }
  if (typeof samplesSha256 !== "string" || !/^[0-9a-f]{64}$/.test(samplesSha256)) return { ok: false, error: t("camp.err.invalid") };
  try {
    const out = await approveCampaign(user.accessToken, tenantId, campaignId, samplesSha256);
    revalidatePath(`/app/tenants/${tenantId}/campaigns`);
    revalidatePath(`/app/tenants/${tenantId}/campaigns/${campaignId}`);
    revalidatePath(`/app/tenants/${tenantId}/announcements`);
    return { ok: true, planned: out.planned_steps, past: out.past_steps, sendingOn: out.sending_on };
  } catch (error) {
    try {
      const r = campaignRefusalOf(error);
      return { ok: false, error: t(r.key as "today.err.generic"), ...(r.mfa ? { mfa: true } : {}), ...(r.changed ? { changed: true } : {}) };
    } catch (e) {
      if (e instanceof ApiAuthError) redirect("/login");
      throw e;
    }
  }
}
