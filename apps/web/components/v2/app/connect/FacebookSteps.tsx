"use client";

import * as React from "react";

import type { Done, MetaFetched, MetaOutcome, MetaPage, SourceError } from "@/lib/sources/types";

import { makeCardsPost, type CardsPost } from "../lead-desk/cards-post";
import { ConsentTick } from "../lead-desk/ConsentTick";
import { CopyBox } from "../lead-desk/CopyBox";
import { btnMain, btnQuiet } from "../ui";
import { makeT, type Words } from "../words";
import { Result, Step, Steps, TechLine } from "./steps";

type T = ReturnType<typeof makeT>;

/** What a press of "read the waiting leads" came to, in plain words (the words of the old Facebook card, so a shop meets the same sentence): ok = leads were kept; a line of facts under it. */
export function outcomeResult(t: T, outcome: MetaOutcome | null, fetched: MetaFetched | null): { ok: boolean; title: string; line: string | null } | null {
  const one = (n: number, key: string, vars: Record<string, string | number> = {}) => t(`${key}.${n === 1 ? "one" : "other"}` as "sc.meta", { n, ...vars });
  if (outcome && outcome.summary !== "nothing") {
    const skipped = outcome.skipped.no_contact + outcome.skipped.invalid + outcome.skipped.other;
    const why = t(`sc.meta.why.${outcome.reason ?? "other"}` as "sc.meta.why.other");
    if (outcome.summary === "waiting") return { ok: false, title: t("cx.s.testing"), line: one(outcome.queued, "sc.meta.s.found") };
    if (outcome.summary === "all_stored") return { ok: true, title: t("cx.s.ok"), line: one(outcome.stored, "sc.meta.s.added") };
    if (outcome.summary === "some_stored") return { ok: true, title: t("cx.s.ok"), line: t("sc.meta.s.some", { a: outcome.stored, b: skipped, why }) };
    return { ok: false, title: t("cx.s.none"), line: `${one(skipped, "sc.meta.s.cannot", { why })}${outcome.reason === "no_contact" ? ` ${t("sc.meta.fix.no_contact")}` : ""}` };
  }
  if (fetched && outcome === null) return { ok: true, title: t("cx.s.ok"), line: t("sc.meta.s.asked") };
  if (fetched && fetched.already > 0) return { ok: true, title: t("cx.s.ok"), line: t("sc.meta.s.already", { n: fetched.already }) };
  if (fetched) return { ok: false, title: t("cx.s.none"), line: null };
  return null;
}

/**
 * Facebook and Instagram lead ads, three steps: sign in with Facebook (the old card's own calls, with its consent tick and the words for the form's tick box), pick the Page, then Test it (read the leads that wait and say what became of
 * them). Calls only this app's own cards route. Instagram messages are not part of this.
 */
export function FacebookSteps({ words, endpoint, connected, consentTick, returned, canDisconnect = false, post: given }: { words?: Words; endpoint: string; connected: boolean; consentTick: boolean; /** Owner or Admin: the API lets only them disconnect. */ canDisconnect?: boolean; returned: "connected" | "denied" | "missing_permission" | "expired" | "error" | null; post?: CardsPost }) {
  const t = makeT(words);
  const post = React.useMemo(() => given ?? makeCardsPost(endpoint), [given, endpoint]);
  const [gone, setGone] = React.useState(false);
  const [asking, setAsking] = React.useState(false);
  const signedIn = !gone && (connected || returned === "connected");
  const [step, setStep] = React.useState<1 | 2 | 3>(signedIn ? 2 : 1);
  const [pages, setPages] = React.useState<MetaPage[] | null>(null);
  const [agreed, setAgreed] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<SourceError | null>(null);
  const [fetched, setFetched] = React.useState<MetaFetched | null>(null);
  const [outcome, setOutcome] = React.useState<MetaOutcome | null>(null);
  const polls = React.useRef(0);
  React.useEffect(() => {
    if (!signedIn) return;
    let live = true;
    void (async () => {
      const r = (await post({ op: "meta_pages" })) as Done<MetaPage[]>;
      if (!live) return;
      if (!r.ok) return setError(r.error);
      setPages(r.data);
      if (r.data.some((p) => p.selected)) setStep(3);
    })();
    return () => {
      live = false;
    };
  }, [signedIn, post]);
  const waiting = outcome?.summary === "waiting";
  React.useEffect(() => {
    if (!waiting || polls.current >= 60) return;
    const timer = window.setTimeout(() => {
      polls.current += 1;
      void (async () => {
        const r = (await post({ op: "meta_outcome" })) as Done<MetaOutcome | null>;
        if (r.ok && r.data) setOutcome(r.data);
      })();
    }, 2000);
    return () => window.clearTimeout(timer);
  }, [waiting, outcome, post]);
  const go = async () => {
    setBusy(true);
    setError(null);
    const r = (await post({ op: "meta_connect", ...(consentTick ? { consentConfirmed: true as const } : {}) })) as Done<string>;
    if (r.ok) window.location.assign(r.data);
    else {
      setError(r.error);
      setBusy(false);
    }
  };
  const choose = async (id: string) => {
    setBusy(true);
    setError(null);
    const r = (await post({ op: "meta_select", pageId: id })) as Done<null>;
    if (r.ok) {
      setPages((all) => (all ?? []).map((p) => ({ ...p, selected: p.id === id })));
      setStep(3);
    } else setError(r.error);
    setBusy(false);
  };
  const test = async () => {
    setBusy(true);
    setError(null);
    setFetched(null);
    setOutcome(null);
    polls.current = 0;
    const r = (await post({ op: "meta_fetch" })) as Done<MetaFetched>;
    if (r.ok) {
      setFetched(r.data);
      setOutcome(r.data.outcome);
    } else setError(r.error);
    setBusy(false);
  };
  // the privacy notice and the data-deletion page tell the owner to press Disconnect here (22 Dec 2026): the key is deleted, leads already received stay (C1's POST .../meta/disconnect)
  const disconnect = async () => {
    setBusy(true);
    setError(null);
    const r = (await post({ op: "meta_disconnect" })) as Done<unknown>;
    setBusy(false);
    setAsking(false);
    if (!r.ok) return setError(r.error);
    setGone(true);
    setPages(null);
    setFetched(null);
    setOutcome(null);
    setStep(1);
  };
  const said = (e: SourceError) => (e === "slow" ? t("sc.meta.fetch.slow") : e === "notconnected" ? t("sc.meta.fetch.none") : t(`sc.err.${e}` as "sc.err.down"));
  const res = outcomeResult(t, outcome, fetched);
  return (
    <>
      <Steps>
        <Step n={1} title={t("cx.fb.s1")} state={step === 1 ? "now" : "done"} words={words}>
          <p className="m-0 text-base">{t("cx.fb.s1p")}</p>
          {returned && returned !== "connected" ? <p role="alert" className="m-0 text-base font-semibold text-amber-text" data-part="meta-return">{t(`sc.meta.ret.${returned}` as "sc.meta.ret.error")}</p> : null}
          <p className="m-0 text-sm text-muted">{t("sc.meta.how")}</p>
          <CopyBox words={words ?? {}} id="cx-meta-box" label={t("sc.meta.box.l")} value={t("sc.meta.box")} multiline />
          {consentTick ? <ConsentTick words={words} id="cx-consent-meta" checked={agreed} onChange={setAgreed} /> : null}
          {error && step === 1 ? <p role="alert" className="m-0 text-base font-semibold text-amber-text">{said(error)}</p> : null}
          <div>
            <button type="button" className={btnMain} disabled={busy || (consentTick && !agreed)} onClick={() => void go()}>
              {t("sc.meta.go")}
            </button>
          </div>
        </Step>
        <Step n={2} title={t("cx.fb.s2")} state={step === 2 ? "now" : step === 3 ? "done" : "later"} words={words}>
          {pages !== null && pages.length === 0 ? <p role="alert" className="m-0 text-base font-semibold text-amber-text" data-part="meta-nopage">{t("sc.meta.nopage")}</p> : <p className="m-0 text-base">{t("sc.meta.pick")}</p>}
          <ul className="m-0 flex list-none flex-col gap-2 p-0">
            {(pages ?? []).map((p) => (
              <li key={p.id} className="flex flex-wrap items-center justify-between gap-2 text-base">
                <span>{p.name}{p.selected ? ` · ${t("sc.meta.chosen")}` : ""}</span>
                {!p.selected ? (
                  <button type="button" className={`${btnQuiet} !min-h-11 text-sm`} disabled={busy} onClick={() => void choose(p.id)}>
                    {t("cx.s.next")}
                  </button>
                ) : null}
              </li>
            ))}
          </ul>
          {error && step === 2 ? <p role="alert" className="m-0 text-base font-semibold text-amber-text">{said(error)}</p> : null}
          {error === "meta_signin" || (pages !== null && pages.length === 0) ? (
            <div>
              <button type="button" className={btnQuiet} disabled={busy} onClick={() => void go()}>
                {t("cx.fb.recheck")}
              </button>
            </div>
          ) : null}
        </Step>
        <Step n={3} title={t("cx.fb.s3")} state={step === 3 ? "now" : "later"} words={words}>
          <p className="m-0 text-base">{t("cx.fb.s3p")}</p>
          <div>
            <button type="button" className={btnMain} disabled={busy || waiting} onClick={() => void test()}>
              {busy ? t("cx.s.testing") : t("cx.s.test")}
            </button>
          </div>
          {res ? <Result ok={res.ok} title={res.title} why={res.line} /> : null}
          {error && step === 3 ? <p role="alert" className="m-0 text-base font-semibold text-amber-text">{said(error)}</p> : null}
        </Step>
      </Steps>
      {gone ? (
        <p role="status" data-part="fb-disconnected" className="m-0 text-base font-semibold">
          {t("cx.fb.off.done")}
        </p>
      ) : null}
      {signedIn && canDisconnect ? (
        <section data-part="fb-disconnect" className="flex flex-col gap-2 border-t border-line pt-4">
          <p className="m-0 text-base text-muted">{t("cx.fb.off.p")}</p>
          {asking ? (
            <div role="group" aria-label={t("cx.fb.off.ask")} className="flex flex-col gap-2">
              <p className="m-0 text-base font-semibold">{t("cx.fb.off.ask")}</p>
              <div className="flex flex-wrap gap-2">
                <button type="button" className={btnMain} disabled={busy} onClick={() => void disconnect()}>
                  {t("cx.fb.off.yes")}
                </button>
                <button type="button" className={btnQuiet} disabled={busy} onClick={() => setAsking(false)}>
                  {t("cx.fb.off.no")}
                </button>
              </div>
            </div>
          ) : (
            <div>
              <button type="button" className={btnQuiet} disabled={busy} onClick={() => setAsking(true)}>
                {t("cx.fb.off")}
              </button>
            </div>
          )}
        </section>
      ) : null}
      <TechLine words={words} text={t("cx.fb.adv")} />
    </>
  );
}
