"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { addDays, check, compose, nameOf, plan, type Fields, type MessageKind, type When } from "@/components/v2/app/campaigns/school-message";
import { appT } from "@/i18n/app";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError } from "@/lib/api/client";
import { addRecipientsFromLedger, putCampaign } from "@/lib/api/campaigns";
import { isCanonicalUuid } from "@/lib/api/crm";
import { listProgrammes, putAnnouncementAudience } from "@/lib/api/education";
import { requireUser } from "@/lib/auth/session";
import { schoolMessagesScreens } from "@/lib/screens/flag";

import { campaignRefusalOf } from "../campaigns/campaign-refusals";

const KINDS: readonly MessageKind[] = ["exam", "event", "holiday", "ptm", "info", "fee_due"];
type Failed = { ok: false; error: string; field?: keyof Fields };
export type PrepareInput = { kind: MessageKind; fields: Fields; when: When; audience: { mode: "all" | "class"; programmeId: string; groupId: string } };
export type Prepared = { ok: true; campaignId: string; added: number; skipped: number } | Failed;

/** The India clock now: the day (YYYY-MM-DD) and the minutes since midnight. */
export function nowInIndia(now: Date = new Date()): { day: string; minutes: number } {
  const p = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).formatToParts(now);
  const g = (t: string) => p.find((x) => x.type === t)?.value ?? "0";
  return { day: `${g("year")}-${g("month")}-${g("day")}`, minutes: Number(g("hour")) * 60 + Number(g("minute")) };
}

/**
 * "Check and send" of the simple message form (31 Dec 2026): the campaign is made HERE from the answers, with the same functions the form drew the bubble with (the browser's own text is never used): its name, its words in the school's language (C1's fixed texts), its steps from
 * the day and time chosen, and its audience (the whole school, or one class or section; a fee reminder: the parents who still owe). The page makes the campaign's id, so a second press is a retry. Nothing is sent here: the next page asks the Owner to send.
 */
export async function prepareMessageAction(tenantId: string, campaignId: string, input: PrepareInput): Promise<Prepared> {
  const user = await requireUser();
  const lang = await getLang();
  const t = appT(lang);
  if (schoolMessagesScreens() === "off" || !isCanonicalUuid(tenantId) || !isCanonicalUuid(campaignId) || !KINDS.includes(input?.kind)) return { ok: false, error: t("camp.err.invalid") };
  const fields = input.fields as Fields;
  const problems = check(input.kind, fields);
  const bad = Object.keys(problems)[0] as keyof Fields | undefined;
  if (bad) return { ok: false, error: t("msf.f.err"), field: bad };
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
    const p = plan(input.kind, fields, input.when, nowInIndia());
    if (!p) return { ok: false, error: t("msf.f.err"), field: "first" };
    const text = compose(input.kind, fields, lang as "en" | "te" | "hi" | "kn", className);
    const name = nameOf(input.kind, fields, className, t(`msg.kind.${input.kind}` as "msg.title"));
    const saved = await putCampaign(user.accessToken, tenantId, campaignId, { name, kind: input.kind, language: lang as "en", waTemplateId: null, messageText: text, steps: p.steps, callAfterStep: null, callWaitHours: 24 });
    let added = 0;
    let skipped = 0;
    if (input.kind === "fee_due") {
      // the parents who still owe: every open fee, each counted from its own due day
      const today = nowInIndia().day;
      const out = await addRecipientsFromLedger(user.accessToken, tenantId, saved.campaign.id, { due_from: addDays(today, -365), due_to: addDays(today, 365), party: "student" });
      added = out.added;
      skipped = out.skipped.length;
    } else {
      const out = await putAnnouncementAudience(user.accessToken, tenantId, saved.campaign.id, { ...target, date: p.anchor });
      added = out.added;
      skipped = out.skipped.length;
    }
    revalidatePath(`/app/tenants/${tenantId}/announcements`);
    return { ok: true, campaignId: saved.campaign.id, added, skipped };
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
