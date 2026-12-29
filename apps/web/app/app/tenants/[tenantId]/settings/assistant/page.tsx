import { notFound } from "next/navigation";
import type { Metadata } from "next";
import Link from "next/link";

import { PageTop } from "@/components/v2/app/parts";
import { GroupPage, ValueRows, type ValueRow } from "@/components/v2/app/settings-groups/SettingsRows";
import { AutonomyChoice } from "@/components/v2/app/assistant-autonomy/LazyAutonomyChoice";
import { AssistantNameCard } from "@/components/v2/app/settings/LazyAssistantNameCard";
import { pageMain, surface } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { wordsFor } from "@/i18n/app-words";
import { getWorkspaceProfile } from "@/lib/api/workspace";
import { requireUser } from "@/lib/auth/session";
import { readAssistantNameForEdit } from "@/lib/assistant/source";
import { CALL_LANG_NAMES, type CallLang } from "@/lib/assistant/types";
import { autonomyChoice } from "@/lib/assistant/autonomy";
import { getAutonomy } from "@/lib/api/autonomy";
import { readReplyPrice } from "@/lib/api/reply-price";
import { ReplyPriceForOwner } from "@/components/v2/app/billing/ReplyPriceForOwner";
import { getHowSpeaks } from "@/lib/api/how-speaks";
import { getOutboxSettings } from "@/lib/api/outbox";
import { readAutoReply } from "@/lib/auto-reply/source";
import { readLimitsRaw } from "@/lib/limits/source";
import { appV4, assistantScreens, employeeScreens, speaksPanelScreens, voicePickerScreens } from "@/lib/screens/flag";
import { LIVE_LANGS, inForce, type PickerLang } from "@/lib/voice-picker/types";
import { readVoicePicker } from "@/lib/voice-picker/source";

import { renameAssistantAction } from "../../assistant-actions";
import { saveAutonomyAction } from "../../autonomy-actions";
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
 * (the automatic-replies switch, in words). Nothing changes meaning: each button opens the editor that holds the setting today. Knowledge, a practice call, employees, quote rules, the follow-up policy (the Owner's: with follow-ups off, the
 * Follow-ups tab where it is linked is hidden, so Settings is the way there) and "Everything it did" are behind More.
 */
export default async function AssistantGroup({ params }: PageProps<"/app/tenants/[tenantId]/settings/assistant">) {
  const { tenantId } = await params;
  const { words, admin, role, base, lang } = await groupContext(tenantId);
  if (!admin) notFound();
  const user = await requireUser();
  const ctx = { token: user.accessToken, tenantId };
  const t = (k: string, vars?: Record<string, string>) => (words[k] ?? k).replace(/\{(\w+)\}/g, (_m, n: string) => vars?.[n] ?? "");
  const training = `${base}/ai-team/training`;
  const tw = wordsFor(lang, ["vo.style.d."], ["vc.tone.friendly", "vc.tone.respectful", "vc.tone.quick", "otp.style.professional", "otp.style.calm_caring", "otp.style.cheerful", "otp.style.confident"]);
  const [profile, name, picker, auto, speaks, limits, autonomy, sending, replyPrice] = await Promise.all([
    soft(() => getWorkspaceProfile(user.accessToken, tenantId)),
    assistantScreens() === "on" ? soft(() => readAssistantNameForEdit(ctx)) : Promise.resolve(null),
    voicePickerScreens() !== "off" ? soft(() => readVoicePicker(ctx)) : Promise.resolve(null),
    soft(() => readAutoReply(ctx)),
    speaksPanelScreens() === "on" ? soft(() => getHowSpeaks(user.accessToken, tenantId)) : Promise.resolve(null),
    soft(() => readLimitsRaw(ctx)),
    soft(() => getAutonomy(user.accessToken, tenantId)),
    soft(() => getOutboxSettings(user.accessToken, tenantId)),
    soft(() => readReplyPrice(user.accessToken, tenantId)),
  ]);
  // the one tone: `talk_training.doc.tone` (the voice card's How it talks, Talk training and Adjust all write it); an old value stays readable (warm is friendly)
  const toneName = (id: string) => (tw[`vc.tone.${id}`] ?? tw[`otp.style.${id}`] ?? id);
  const tone = speaks ? { id: speaks.tone.value as string, source: speaks.tone.source as string } : null;
  const langs = profile?.languages.filter((l): l is CallLang => (l as string) in CALL_LANG_NAMES) ?? null;
  const live = (langs ?? []).find((l) => (LIVE_LANGS as readonly string[]).includes(l)) as PickerLang | undefined;
  const voice = picker && picker.mode === "ok" ? inForce(picker.data, live ?? "en") : null;
  const visits = limits?.kinds?.find((k) => k.kind === "call_visits")?.mode ?? null;
  const choiceKey = autonomyChoice(auto && auto.mode === "ok" ? auto.data.enabled : null, visits);
  // the choice says it answers routine WhatsApp by itself, but with automatic sending off (Automation) every message waits for the Owner: say so here too, so the two pages agree (app audit 22 Dec, item 7). Nothing sent changes.
  const sendingOff = sending !== null && !(sending.platform_switch_on && sending.auto_send_enabled) && (autonomy !== null || choiceKey === "routine" || choiceKey === "visits");
  const rows: ValueRow[] = [
    { id: "langs", label: t("sg.v.langs"), value: langs === null ? null : langs.length > 0 ? langs.map((l) => CALL_LANG_NAMES[l]).join(", ") : t("sg.v.langs.none"), action: { label: t("sg.v.change"), href: `${base}/settings/all?section=business` } },
    { id: "voice", label: t("sg.v.voice"), value: voice ? t(voice.gender === "male" ? "sg.v.voice.man" : "sg.v.voice.woman", { name: voice.name }) : null, action: { label: t("sg.v.change"), href: `${training}?section=voice` } },
    ...(speaksPanelScreens() !== "off" ? [{ id: "tone", label: t("sg.v.tone"), value: tone ? `${tone.id === "warm" ? toneName("friendly") : toneName(tone.id)}. ${tw[`vo.style.d.${tone.id === "warm" ? "friendly" : tone.id}`] ?? ""}${tone.source === "pack_default" ? ` ${t("sg.v.tone.usual")}` : ""}`.trim() : null, action: { label: t("sg.v.change"), href: `${training}?section=voice` } } as ValueRow] : []),
    ...(autonomy ? [] : [
    {
        id: "auto",
        label: t("sg.v.auto"),
        value: choiceKey ? `${t(`sg.v.auto.${choiceKey}`)}. ${t(`sg.v.auto.${choiceKey}.d`)}` : null,
        mark: choiceKey === "routine" ? { kind: "recommended", text: t("sg.v.recommended") } : null,
        action: { label: t("sg.v.change"), href: `${training}?section=rules` },
      },
    ] as ValueRow[]),  ];
  const more = [rowOf(words, "knowledge", `${training}?section=knowledge`), rowOf(words, "practice", `${training}?section=practice`), ...(employeeScreens() !== "off" ? [rowOf(words, "employees", `${base}/jobs`)] : []), rowOf(words, "quotes", `${base}/settings/all?section=quotes`), ...(role === "owner" ? [rowOf(words, "followups", `${base}/followups/policy`)] : []), ...(appV4() ? [rowOf(words, "activity", `${base}/everything`)] : [])];
  const lead = (
    <>
      {assistantScreens() === "on" ? (
        <section data-part="assistant-name" className={surface}>
          <AssistantNameCard words={wordsFor(lang, ["sv6.asst.", "jobs.set.b."])} name={name?.name ?? null} unread={name === null} rename={renameAssistantAction.bind(null, tenantId)} setupHref={`${base}/settings/all?section=assistant`} />
        </section>
      ) : null}
      <ValueRows rows={rows} label={t("sg.v.values")} unread={t("sg.v.unread")} />
      {sendingOff ? (
        <p role="note" data-part="auto-send-off" className="m-0 text-[15px] text-ink">
          {t("sg.v.auto.sendoff")}{" "}
          {role === "owner" && sending?.platform_switch_on ? (
            <Link href={`${base}/settings/all?from=assistant&section=agent`} className="font-semibold text-brand-text underline underline-offset-4">
              {t("sg.v.turnon")}
            </Link>
          ) : null}
        </p>
      ) : null}
      {autonomy ? (
        <section data-part="autonomy-section" className={surface}>
          <AutonomyChoice words={words} initial={autonomy} canEdit={role === "owner"} save={saveAutonomyAction.bind(null, tenantId)} cost={replyPrice ? <ReplyPriceForOwner price={replyPrice} lang={lang} base={base} owner={role === "owner"} /> : null} rulesHref={`${training}?section=rules`} setupHref={`${base}/settings/all?section=assistant`} />
        </section>
      ) : null}
    </>
  );
  return (
    <main className={pageMain} lang={lang}>
      <PageTop title={words["sg.g.assistant"] ?? "Your assistant"} />
      <GroupPage words={words} promise={words["sg.p.assistant"] ?? ""} lead={lead} rows={[]} more={more} />
    </main>
  );
}
