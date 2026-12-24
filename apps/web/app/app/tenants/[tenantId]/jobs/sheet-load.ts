import { sheetItem } from "@/lib/jobs/templates";
import { getLang } from "@/i18n/get-lang";
import { fetchTenant } from "@/lib/api/client";
import { readNewJobSheet } from "@/lib/api/job-templates";
import { readJobsToday } from "@/lib/api/jobs";
import { getProfile } from "@/lib/api/profile";
import { businessLanguage } from "@/lib/assistant/business-language";
import { personaOf } from "@/lib/jobs/sample-fixtures";
import type { NewJobSheetData, PackJobs, SheetLoad } from "@/lib/jobs/templates";
import { previewSample } from "@/lib/screens/preview";

/** Does any template of the answer have a recorded sample voice? (Only then is the business's language needed: the player picks the person's language, then the business's, then Telugu, then English.) */
const hasSample = (data: NewJobSheetData): boolean => [data.own, ...data.others.map((o) => o.jobs)].some((p) => p.templates.some((t) => t.sampleAudio !== null));

/**
 * The ideas of the New job sheet and what the previews are filled with (the shop's name, the main assistant's name, the person's language). NOT an action (it takes a token): only the server's own pages and `loadNewJobSheetAction` call it.
 * null = the API has no ideas yet.
 */
export async function readSheetLoad(token: string, tenantId: string): Promise<SheetLoad | null> {
  const [all, tenant, today, lang] = await Promise.all([readNewJobSheet(token, tenantId), fetchTenant(token, tenantId), readJobsToday(token, tenantId).catch(() => null), getLang()]);
  if (!all) return null;
  // the Lead finder is not offered at launch (owner, 23 Dec 2026; lib/jobs/types.ts shownJobs)
  const without = (p: PackJobs): PackJobs => ({ ...p, templates: p.templates.filter((t) => t.kind !== "researcher") });
  const read = { ...all, own: without(all.own), others: all.others.map((o) => ({ ...o, jobs: without(o.jobs) })) };
  const businessLang = hasSample(read) ? businessLanguage((await getProfile(token, tenantId).catch(() => null))?.languages ?? []) : null;
  // a SAMPLE business of the staging preview (lib/screens/preview.ts) fills the previews with its own name
  const sample = previewSample();
  // C1 #1709 item_fallback: when the shop names no sample item, the API's word for {item} in the person's OWN language fills it here, on the server (the sheet's client code stays as on main: its route budget)
  const item = read.sampleItem ? null : sheetItem(read, lang);
  const data = item ? { ...read, sampleItem: { en: item, [lang]: item } as NonNullable<typeof read.sampleItem> } : read;
  return { data, lang, business: sample ? personaOf(sample).business : tenant.name, assistant: today?.assistantName ?? null, businessLang };
}
