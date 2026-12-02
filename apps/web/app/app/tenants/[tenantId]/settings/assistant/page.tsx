import { notFound } from "next/navigation";
import Link from "next/link";
import type { Metadata } from "next";

import { PageTop } from "@/components/v2/app/parts";
import { GroupPage, ValueRows, type ValueRow } from "@/components/v2/app/settings-groups/SettingsRows";
import { AssistantNameCard } from "@/components/v2/app/settings/LazyAssistantNameCard";
import { link, pageMain } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { wordsFor } from "@/i18n/app-words";
import { getWorkspaceProfile } from "@/lib/api/workspace";
import { requireUser } from "@/lib/auth/session";
import { readAssistantName } from "@/lib/assistant/source";
import { CALL_LANG_NAMES, type CallLang } from "@/lib/assistant/types";
import { readAutoReply } from "@/lib/auto-reply/source";
import { appV4, assistantScreens, employeeScreens, voicePickerScreens } from "@/lib/screens/flag";
import { LIVE_LANGS, inForce, type PickerLang } from "@/lib/voice-picker/types";
import { readVoicePicker } from "@/lib/voice-picker/source";

import { renameAssistantAction } from "../../assistant-actions";
import { groupContext, rowOf } from "../group";

export const metadata: Metadata = { title: `Your assistant · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/** A read that fails is null (the row says "Could not be read just now", never a guess); a rejected session is not handled here: the group's context already sent that person to sign in. */
const soft = async <T,>(run: () => Promise<T>): Promise<T | null> => {
  try {
    return await run();
  } catch {
    return null;
  }
};

/**
 * Settings > Your assistant (Owner and Admin). The first level is four rows that SAY where things stand and have one way to change them: its name (the field itself), the languages it speaks, its voice, and what it may do on its own
 * (the automatic-replies switch, in words). Nothing changes meaning: each button opens the editor that holds the setting today. Knowledge, a practice call, employees, quote rules and "Everything it did" are behind More.
 */
export default async function AssistantGroup({ params }: PageProps<"/app/tenants/[tenantId]/settings/assistant">) {
  const { tenantId } = await params;
  const { words, admin, role, base, lang } = await groupContext(tenantId);
  if (!admin) notFound();
  const user = await requireUser();
  const ctx = { token: user.accessToken, tenantId };
  const t = (k: string, vars?: Record<string, string>) => (words[k] ?? k).replace(/\{(\w+)\}/g, (_m, n: string) => vars?.[n] ?? "");
  const training = `${base}/ai-team/training`;
  const [profile, name, picker, auto] = await Promise.all([
    soft(() => getWorkspaceProfile(user.accessToken, tenantId)),
    assistantScreens() === "on" ? soft(() => readAssistantName(ctx)) : Promise.resolve(null),
    voicePickerScreens() !== "off" ? soft(() => readVoicePicker(ctx)) : Promise.resolve(null),
    soft(() => readAutoReply(ctx)),
  ]);
  const langs = profile?.languages.filter((l): l is CallLang => (l as string) in CALL_LANG_NAMES) ?? null;
  const live = (langs ?? []).find((l) => (LIVE_LANGS as readonly string[]).includes(l)) as PickerLang | undefined;
  const voice = picker && picker.mode === "ok" ? inForce(picker.data, live ?? "en") : null;
  const rows: ValueRow[] = [
    { id: "langs", label: t("sg.v.langs"), value: langs && langs.length > 0 ? langs.map((l) => CALL_LANG_NAMES[l]).join(", ") : null, action: { label: t("sg.v.change"), href: `${base}/settings/all?section=business` } },
    { id: "voice", label: t("sg.v.voice"), value: voice ? t(voice.gender === "male" ? "sg.v.voice.man" : "sg.v.voice.woman", { name: voice.name }) : null, action: { label: t("sg.v.change"), href: `${training}?section=voice` } },
    { id: "auto", label: t("sg.v.auto"), value: auto && auto.mode === "ok" ? t(auto.data.enabled ? "sg.v.auto.on" : "sg.v.auto.off") : null, action: { label: t("sg.v.change"), href: `${training}?section=rules` } },
  ];
  const more = [rowOf(words, "knowledge", `${training}?section=knowledge`), rowOf(words, "practice", `${training}?section=practice`), ...(employeeScreens() !== "off" ? [rowOf(words, "employees", `${base}/employees`)] : []), rowOf(words, "quotes", `${base}/settings/all?section=quotes`), ...(appV4() ? [rowOf(words, "activity", `${base}/everything`)] : [])];
  const lead = (
    <>
      {assistantScreens() === "on" ? (
        <section data-part="assistant-name" className="rounded-xl border border-line bg-surface p-4 shadow-[var(--v2-shadow)]">
          <AssistantNameCard words={wordsFor(lang, ["sv6.asst.", "jobs.set.b."])} name={name} rename={renameAssistantAction.bind(null, tenantId)} setupHref={`${base}/settings/all?section=assistant`} />
        </section>
      ) : null}
      <ValueRows rows={rows} label={t("sg.v.values")} unread={t("sg.v.unread")} />
    </>
  );
  void role;
  return (
    <main className={pageMain} lang={lang}>
      <PageTop title={words["sg.g.assistant"] ?? "Your assistant"} />
      <GroupPage words={words} promise={words["sg.p.assistant"] ?? ""} lead={lead} rows={[]} more={more} back={<Link href={`${base}/settings`} className={link}>{words["sg.back"]}</Link>} />
    </main>
  );
}
