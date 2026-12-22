import { withPackGoalWords } from "@/lib/outreach/goals";
import Link from "next/link";

import { RulesPanel, type RuleStart } from "@/components/v2/app/outreach/RulesPanel";
import { PageTop } from "@/components/v2/app/parts";
import { btnQuiet, mutedText, noteBox, pageH2, pageMain, surface } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { goalsForPack, withBusinessName } from "@/lib/outreach/goals";
import { readPolicy, readRuleTemplates, readRules } from "@/lib/outreach/source";
import { goalNames, languageNames, sourceNames, clockText } from "@/lib/outreach/words";
import { buildSteps, retryPhrase } from "@/components/v2/app/outreach/plan-text";
import { makeT } from "@/components/v2/app/words";
import { ApiAuthError } from "@/lib/api/client";
import { readPlan } from "@/lib/api/jobs";
import { getCards } from "@/lib/api/source-cards";
import { redirectToJob } from "@/lib/jobs/redirect";
import { hoursPlace } from "@/lib/outreach/hours-place";
import { WRITTEN_SOURCES, startSource } from "@/lib/outreach/start-source";
import { jobsScreens, outreachScreens, sentenceForms } from "@/lib/screens/flag";
import { PolicySentences } from "@/components/v2/app/jobs/rules/LazyPolicySentences";

import { leadContext } from "../../lead-context";
import { ruleControlAction, saveRuleAction } from "../../outreach-actions";

export const metadata = { title: `Rules · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

const DAY_KEYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"] as const;

/**
 * /app/tenants/[tenantId]/outreach/rules (owner, 17 Nov): the tab next to Campaigns. The STANDING RULES per lead source (approved once, then nobody clicks per lead) and the calling hours and tries, which used to sit in a folded block under the
 * campaigns. Owner and Admin change the rules; a Sales member reads the hours and tries. Same reads and the same actions as before: nothing was removed, only moved.
 */
export default async function OutreachRulesPage({ params, searchParams }: PageProps<"/app/tenants/[tenantId]/outreach/rules">) {
  const { tenantId } = await params;
  const got = await leadContext(tenantId, { roles: ["owner", "admin", "sales"], on: outreachScreens() !== "off" });
  if (!got.ok) return got.page;
  await redirectToJob(got.ctx.accessToken, tenantId, "speed_to_lead", (await searchParams).all); // JOBS on: the standing rules are the speed-to-lead job's
  const { accessToken, userId, tenant, pack } = got.ctx;
  const lang = await getLang();
  const simple = sentenceForms();
  const words = withPackGoalWords(wordsFor(lang, ["ol.", "pc.", "ld.goal.", "ld.source.", "asst.day.", "today.lang.", "cv6.", ...(simple ? ["jobs.rules."] : [])]), pack?.packId);
  const base = `/app/tenants/${tenantId}`;
  const ctx = { token: accessToken, tenantId, userId };
  const decider = tenant.role === "owner" || tenant.role === "admin";
  const query = await searchParams;
  // from a new team member's "give your OK" (lib/jobs/ok-place.ts): the form is open and filled in from the plan; without the plan (it is kept 30 minutes) from the lead source that is connected
  const adding = decider && query.add === "1";
  const [rules, policy, templates, plan, cards] = await Promise.all([
    decider ? readRules(ctx) : Promise.resolve(null),
    readPolicy(ctx),
    decider ? readRuleTemplates(ctx) : Promise.resolve(null),
    adding && typeof query.plan === "string" ? readPlan(accessToken, tenantId, query.plan) : Promise.resolve(null),
    adding ? getCards(accessToken, tenantId).catch((e) => (e instanceof ApiAuthError ? Promise.reject(e) : null)) : Promise.resolve(null),
  ]);
  const asked = plan?.rule ?? null;
  // null = the sources could not be read: nothing is claimed about them
  const connected = asked ? asked.sources : cards ? cards.filter((c) => c.state !== "off").flatMap((c) => WRITTEN_SOURCES.filter((s) => s === c.costSource)) : null;
  const start: RuleStart | null = adding && tenant.role === "owner" ? { source: startSource(asked?.source ?? null, connected ?? [], (rules ?? []).map((r) => r.source)), ...(asked ? { withinMinutes: asked.withinMinutes, goal: asked.goal, channel: asked.channel, language: asked.language, questions: asked.questions } : {}) } : null;
  const retryLine = policy ? (policy.retrySteps ? words["ol.policy.retry_steps"]?.replace("{steps}", retryPhrase(makeT(words), buildSteps(0, policy.retrySteps, null)) ?? "") : words["ol.policy.retry"]?.replace("{n}", String(policy.maxAttempts)).replace("{h}", String(policy.retryGapHours))) : null;
  const shown = templates ? templates.map((x) => ({ ...x, preview: withBusinessName(x.preview, tenant.name) })) : null;
  const gn = goalNames(words);
  const sn = sourceNames(words);
  const ln = languageNames();
  return (
    <main className={pageMain} lang={lang}>
      <PageTop title={words["cv6.rules.title"] ?? ""} sub={words["cv6.rules.sub"] ?? ""} />
          {decider || policy ? (
            <div data-part="campaign-rules">
              
              {decider ? (
                <>
          <h2 className={pageH2}>{words["ol.rules.title"]}</h2>
                  <p className={`${mutedText} !mt-0 mb-3`}>{words["ol.rules.sub"]}</p>
                  {rules === null ? (
                    <p className={mutedText}>{words["ol.na"]}</p>
                  ) : (
                    <>
                      {adding ? (
                        <div id="new-rule" data-part="rule-start" className={`${noteBox} mb-3 scroll-mt-24`}>
                          {connected?.length === 0 ? (
                            <p className="m-0 font-semibold">
                              {words["ol.rule.start.nosource"]}{" "}
                              <Link href={`${base}/lead-sources`} className="text-brand-text underline underline-offset-4">
                                {words["ol.rule.start.connect"]}
                              </Link>
                            </p>
                          ) : null}
                          <p className="m-0">{start ? words["ol.rule.start.check"]?.replace("{button}", words["ol.rule.approve"] ?? "") : words["ol.rule.start.owner"]}</p>
                          {asked?.askedHours && asked.hours ? (
                            <p className="m-0" data-part="rule-hours">
                              {words["ol.rule.start.hours"]?.replace("{a}", clockText(asked.askedHours.fromMinute)).replace("{b}", clockText(asked.askedHours.toMinute)).replace("{from}", clockText(asked.hours.fromMinute)).replace("{to}", clockText(asked.hours.toMinute))}{" "}
                              <Link href={hoursPlace(base, policy?.hours.from ?? "default")} className="text-brand-text underline underline-offset-4">
                                {words["ol.policy.change"]}
                              </Link>
                            </p>
                          ) : null}
                        </div>
                      ) : null}
                      <RulesPanel start={start} templatesHref={tenant.role === "owner" || tenant.role === "admin" ? `${base}/chats/templates` : null} words={words} rules={rules} canAdd={tenant.role === "owner"} canControl sourceNames={sn} goalNames={gn} languageNames={ln} actions={{ save: saveRuleAction.bind(null, tenantId), control: ruleControlAction.bind(null, tenantId) }} securityHref="/app/security" defaultLanguage="en" templates={shown} retrySteps={policy?.retrySteps ?? null} goals={goalsForPack(pack?.packId)} simple={simple} hours={policy ? { fromMinute: policy.hours.fromMinute, toMinute: policy.hours.toMinute, nightCallMinute: policy.nightCallMinute } : null} />
                    </>
                  )}
                </>
              ) : null}
              {policy && simple ? (
                <>
                  <h2 className={pageH2}>{words["cv6.rules.hours"]}</h2>
                  <PolicySentences words={words} policy={policy} changeHref={hoursPlace(base, policy.hours.from)} />
                </>
              ) : policy ? (
                <>
          <h2 className={pageH2}>{words["cv6.rules.hours"]}</h2>
                  <section data-part="policy" className={`${surface} flex flex-col gap-2 text-base`}>
                    <p>{words["ol.policy.hours"]?.replace("{days}", policy.hours.days.map((d) => words[`asst.day.${DAY_KEYS[d - 1]}`] ?? "").join(", ")).replace("{from}", clockText(policy.hours.fromMinute)).replace("{to}", clockText(policy.hours.toMinute))}</p>
                    <p>{words["ol.policy.night"]?.replace("{time}", clockText(policy.nightCallMinute))}</p>
                    <p>{retryLine}</p>
                    <p>{words["ol.policy.handoff"]?.replace("{n}", String(policy.handoffReminderMinutes))}</p>
                    <p className={`${mutedText} !mt-0`}>{words["ol.policy.stop"]}</p>
                    <div>
                      <Link href={hoursPlace(base, policy.hours.from)} className={btnQuiet}>
                        {words["ol.policy.change"]}
                      </Link>
                    </div>
                  </section>
                </>
              ) : null}
            </div>
          ) : null}
    </main>
  );
}
