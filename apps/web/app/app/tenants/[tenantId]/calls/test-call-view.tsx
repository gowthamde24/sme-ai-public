import Link from "next/link";
import { redirect } from "next/navigation";

import { Repoll } from "@/components/v2/app/calls/CallClient";
import { TestCallForm } from "@/components/v2/app/calls/LazyTestCallForm";
import { TestCallIntroduce } from "@/components/v2/app/calls/LazyTestCallIntroduce";
import { PageTop } from "@/components/v2/app/parts";
import { alertBox, btnMain, btnQuiet, noteBox, pageMain, pillAmber, pillGreen, pillNeutral, surface } from "@/components/v2/app/ui";
import { wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { getCall, listTestNumbers, type CallDetail, type TestNumber } from "@/lib/api/calls";
import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { refusedText, TEST_LANGUAGES } from "@/lib/calls/test-call";

import { getTalkTraining } from "@/lib/api/talk-training";
import { readSpeaks } from "@/lib/talk-training/speaks-source";
import type { TalkTraining } from "@/lib/talk-training/types";
import { talkTrainingScreens, testCallTone } from "@/lib/screens/flag";
import { INTRODUCE_DEFAULT, type IntroduceAs } from "@/lib/talk-training/introduce";
import { readFacts } from "../ai-team/training/speaks-facts";
import { saveSpeaksAction } from "../ai-team/training/speaks-actions";
import { saveTalkTrainingAction } from "../talk-training-actions";
import { placeTestCallAction } from "./actions";

/**
 * The owner's "Place a test call" (job test-call, 10 Nov 2026), drawn by the Calls page itself when it is asked for `?test=1` (a page of its own would be a new route, and every new route adds to the first-load script of all of them: the
 * route-JS budget of /outbox has 29 B of room). Only with APP_V4 and TEST_CALL_SCREENS, only for the Owner (the page checks both before it calls this). `&call=<id>` shows that call's state, read again every few seconds while it is live,
 * with a link to the call under Phone calls (tagged "Test call"). The phones that may be rung come from C1's masked list; a full number never reaches the browser.
 */
export async function TestCallView({ token, tenantId, callId, business = null, userId = null }: { token: string; tenantId: string; callId: string | null; business?: string | null; userId?: string | null }) {
  let call: CallDetail | null = null;
  if (callId) {
    try {
      call = await getCall(token, tenantId, callId);
    } catch (error) {
      if (error instanceof ApiAuthError) redirect("/login");
      // the call could not be read: the status says so below
    }
  }
  // the phones that may be rung (masked): read only for the form, never for a status page
  let numbers: TestNumber[] | null = null;
  let introduceDefault: IntroduceAs | null = null; // what the form starts with (C1, PR #457: the saved choice, else the Owner's first name, else the business); null = the API does not say
  let off = false;
  if (!callId) {
    try {
      const got = await listTestNumbers(token, tenantId);
      numbers = got.items;
      introduceDefault = got.defaultIntroduceAs;
    } catch (error) {
      if (error instanceof ApiAuthError) redirect("/login");
      off = error instanceof ApiRequestError && error.code === "calls_unavailable";
    }
  }
  // "Introduce as" (C1, 11 Nov): the saved setting, read only where the API has the field (an older API: nothing is offered, nothing is sent)
  let introduceSaved: IntroduceAs | null = null;
  let trainingDoc: TalkTraining | null = null;
  if (!callId && talkTrainingScreens()) {
    try {
      trainingDoc = (await getTalkTraining(token, tenantId)).training;
      introduceSaved = trainingDoc.introduceAs;
    } catch (error) {
      if (error instanceof ApiAuthError) redirect("/login");
    }
  }
  // the saved "Introduce as" is drawn HERE now (owner, 19 Nov 2026: it left Voice & tone): saved with "How your assistant speaks" when that is on, else with the whole Talk training document, as before
  let introduceCard: { initial: IntroduceAs; ownerName: string | null | undefined; via: "speaks" | "training" } | null = null;
  if (!callId && trainingDoc) {
    try {
      const facts = userId ? await readFacts(token, tenantId, userId).catch(() => null) : null;
      const speaksRead = await readSpeaks({ token, tenantId }, facts ?? { legacyAddress: null, packDefault: "friendly", ownerName: null });
      if (speaksRead.mode === "ok") introduceCard = { initial: speaksRead.data.introduceAs, ownerName: speaksRead.data.introduceAs.ownerName, via: "speaks" };
      else if (trainingDoc.introduceAs !== null) introduceCard = { initial: trainingDoc.introduceAs, ownerName: undefined, via: "training" };
    } catch (error) {
      if (error instanceof ApiAuthError) redirect("/login");
    }
  }
  const lang = await getLang();
  const w = wordsFor(lang, ["tc.", "ph.state.", "ph.test", "tt.intro.", "vt.", "sp.err.", "tt.err."], ["sp.save", "sp.saving", "sp.saved", "today.err.mfa.link"]);
  const names = (() => {
    try {
      return new Intl.DisplayNames([lang], { type: "language" });
    } catch {
      return null;
    }
  })();
  const languages = TEST_LANGUAGES.map((code) => ({ code, label: names?.of(code) ?? code }));
  const base = `/app/tenants/${tenantId}`;
  const live = call !== null && (call.live || call.state === "queued" || call.state === "ringing");
  return (
    <main className={pageMain} lang={lang}>
      <PageTop title={w["tc.title"]} sub={w["tc.sub"]} />
      <div className="mt-6 flex max-w-3xl flex-col gap-6">
        {callId ? (
          <section className={`${surface} flex flex-col gap-3`} data-part="test-call-status" aria-labelledby="tc-status-h">
            <h2 id="tc-status-h" className="m-0 font-display text-xl font-bold">
              {w["tc.status.title"]}
            </h2>
            {call ? (
              <>
                <p className="m-0 flex flex-wrap items-center gap-2" role="status" aria-live="polite">
                  <span className={call.state === "completed" ? pillGreen : call.state === "refused" || call.state === "failed" ? pillAmber : pillNeutral}>{w[`ph.state.${call.state}`]}</span>
                  <span className={pillNeutral}>{w["ph.test"]}</span>
                </p>
                {call.state === "refused" ? <p className={`${alertBox} m-0`}>{refusedText(w, call.refuseReason)}</p> : null}
                {live ? <p className="m-0 text-sm text-muted">{w["tc.status.live"]}</p> : <p className="m-0 text-sm text-muted">{w["tc.status.over"]}</p>}
                <p className="m-0 text-sm text-muted">{w["tc.status.where"]}</p>
                <div className="flex flex-wrap gap-2">
                  <Link href={`${base}/calls/${callId}`} className={btnMain} data-part="test-call-open">
                    {w["tc.status.open"]}
                  </Link>
                  <Link href={`${base}/calls`} className={btnQuiet}>
                    {w["tc.status.all"]}
                  </Link>
                  <Link href={`${base}/calls?test=1`} className={btnQuiet} data-part="test-call-again">
                    {w["tc.again"]}
                  </Link>
                </div>
              </>
            ) : (
              <p role="alert" className={`${alertBox} m-0`}>
                {w["tc.err.down"]}
              </p>
            )}
          </section>
        ) : numbers === null ? (
          <p role="alert" className={`${alertBox} m-0`} data-part="test-call-off">
            {off ? w["tc.err.off"] : w["tc.err.down"]}
          </p>
        ) : numbers.length === 0 ? (
          <p role="status" className={`${noteBox} m-0`} data-part="test-call-nonumbers">
            {w["tc.nonumbers"]}
          </p>
        ) : (
          <>
          {introduceCard ? <TestCallIntroduce words={w} initial={introduceCard.initial} ownerName={introduceCard.ownerName} business={business} securityHref="/app/security" via={introduceCard.via === "speaks" ? { kind: "speaks", save: saveSpeaksAction.bind(null, tenantId) as never } : { kind: "training", doc: trainingDoc as TalkTraining, save: saveTalkTrainingAction.bind(null, tenantId) as never }} /> : null}
          <TestCallForm w={w} base={base} numbers={numbers} languages={languages} place={placeTestCallAction.bind(null, tenantId)} introduce={introduceSaved || introduceDefault ? { saved: introduceSaved ?? INTRODUCE_DEFAULT, business, suggested: introduceDefault } : null} tone={testCallTone()} />
          </>
        )}
      </div>
      {live ? <Repoll seconds={3} /> : null}
    </main>
  );
}
