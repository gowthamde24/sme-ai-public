"use client";

import * as React from "react";

import { makeCardsPost, type CardsPost } from "../lead-desk/cards-post";
import { ConsentTick } from "../lead-desk/ConsentTick";
import { CopyBox } from "../lead-desk/CopyBox";
import type { Done, SourceError, TestResult, WebsiteForm } from "@/lib/sources/types";

import { btnMain, btnQuiet } from "../ui";
import { makeT, type Words } from "../words";
import { FormShare } from "./FormShare";
import { Result, Step, Steps, TechLine } from "./steps";

/** Website form, two steps: put the snippet on the site (the address is made once, with the consent tick where JOBS is on), then Test it (one marked test lead). Under them, once it is connected: the form's own page as a link and a QR code to print. Calls only this app's own cards route. */
export function FormSteps({ words, endpoint, connected, consentTick, post: given }: { words?: Words; endpoint: string; connected: boolean; consentTick: boolean; post?: CardsPost }) {
  const t = makeT(words);
  const post = React.useMemo(() => given ?? makeCardsPost(endpoint), [given, endpoint]);
  const [site, setSite] = React.useState<WebsiteForm | null>(null);
  const [step, setStep] = React.useState<1 | 2>(1);
  const [agreed, setAgreed] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<SourceError | null>(null);
  const [result, setResult] = React.useState<{ ok: boolean; why: string | null } | null>(null);
  const [wait, setWait] = React.useState(false);
  React.useEffect(() => {
    if (!connected) return;
    let live = true;
    void (async () => {
      const r = (await post({ op: "website" })) as Done<WebsiteForm>;
      if (!live) return;
      if (r.ok) setSite(r.data);
      else setError(r.error);
    })();
    return () => {
      live = false;
    };
  }, [connected, post]);
  const get = async () => {
    setBusy(true);
    setError(null);
    const c = (await post({ op: "connect", card: "website", ...(consentTick ? { consentConfirmed: true as const } : {}) })) as Done<unknown>;
    if (!c.ok) {
      setError(c.error);
      return setBusy(false);
    }
    const r = (await post({ op: "website" })) as Done<WebsiteForm>;
    if (r.ok) setSite(r.data);
    else setError(r.error);
    setBusy(false);
  };
  const test = async () => {
    setBusy(true);
    setResult(null);
    const r = (await post({ op: "test", card: "website" })) as Done<TestResult>;
    if (r.ok) setResult({ ok: r.data.result === "lead_created" || r.data.result === "reachable", why: r.data.result === "rate_limited" ? t("cx.r.slow") : null });
    else setResult({ ok: false, why: r.error === "slow" ? t("cx.r.slow") : t(`sc.err.${r.error}` as "sc.err.down") });
    setBusy(false);
    setWait(true);
    window.setTimeout(() => setWait(false), 5000); // 6 presses a minute on the API side: one every 5 seconds is safe
  };
  return (
    <>
      <Steps>
        <Step n={1} title={t("cx.form.s1")} state={step === 1 ? "now" : "done"} words={words}>
          <p className="m-0 text-base">{t("cx.form.s1p")}</p>
          {site ? <CopyBox words={words ?? {}} id="cx-form-snippet" label={t("cx.form.snippet")} value={site.snippet} multiline /> : null}
          {!site && consentTick ? <ConsentTick words={words} id="cx-consent-form" checked={agreed} onChange={setAgreed} /> : null}
          {error && !site ? <p role="alert" className="m-0 text-base font-semibold text-amber-text">{t(`sc.err.${error}` as "sc.err.down")}</p> : null}
          <div className="flex flex-wrap gap-2">
            {!site ? (
              <button type="button" className={btnMain} disabled={busy || (consentTick && !agreed)} onClick={() => void get()}>
                {t("sc.act.copy_snippet")}
              </button>
            ) : (
              <button type="button" className={btnMain} onClick={() => setStep(2)}>
                {t("cx.s.next")}
              </button>
            )}
          </div>
        </Step>
        <Step n={2} title={t("cx.form.s2")} state={step === 2 ? "now" : "later"} words={words}>
          <p className="m-0 text-base">{t("cx.form.s2p")}</p>
          <div>
            <button type="button" className={btnMain} disabled={busy || wait} onClick={() => void test()}>
              {busy ? t("cx.s.testing") : t("cx.s.test")}
            </button>
          </div>
          {result ? (
            <Result ok={result.ok} title={result.ok ? t("cx.s.ok") : t("cx.s.none")} why={result.ok ? t("cx.form.ok") : result.why ? `${t("cx.s.why")} ${result.why}` : null} />
          ) : null}
          <div>
            <button type="button" className={btnQuiet} onClick={() => setStep(1)}>
              {t("cx.form.s1")}
            </button>
          </div>
        </Step>
      </Steps>
      {site ? <FormShare words={words} site={site} /> : null}
      <TechLine words={words} text={t("cx.form.adv")} />
    </>
  );
}
