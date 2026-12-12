"use client";

import { useState, useTransition } from "react";

import type { FlowError, FlowReply } from "@/app/app/tenants/[tenantId]/my-assistant/setup-flow/actions";
import { BLOCKED, FLOW_CHANNELS, MOST_PHOTOS, QUESTION, SENTENCE, type FlowChannel, type FlowPerson, type FlowResults, type PlanPatch, type SetupFlow } from "@/lib/api/setup-flow";

import { alertBox, btnMain, btnQuiet, fieldHelp, noteBox, okBox, pageH2 } from "../ui";
import { makeT, type Words } from "../words";

export type FlowActions = {
  start: (sentence: string, channel: string, requestId: string) => Promise<FlowReply>;
  save: (flowId: string, patch: PlanPatch) => Promise<FlowReply>;
  approve: (flowId: string) => Promise<FlowReply>;
  run: (flowId: string) => Promise<FlowReply>;
  cancel: (flowId: string) => Promise<FlowReply>;
  refresh: (flowId: string) => Promise<FlowReply>;
  /** The next page of the plan's people (the plan itself shows the first 20); `cursor` null = from the start. */
  more: (flowId: string, cursor: string | null) => Promise<{ ok: true; people: FlowPerson[]; next: string | null } | { ok: false; error: FlowError }>;
};

/**
 * The one easy setup flow (C1's setup-flow.md): Tell, Review, Approve, Results on one screen. The plan is the server's: the people are chosen there (never typed here), a person who is not ready is listed with the reason and is never
 * called or messaged. Approve, Start and Stop are the Owner's (the API also asks for the second factor). `actions` is absent in the mock: the screen is drawn and nothing changes. A refusal is drawn as the closed word it is.
 */
export function SetupFlowView({ words, initial, results: initialResults, canWrite, isOwner, actions, base }: { words: Words; initial: SetupFlow | null; results: FlowResults | null; canWrite: boolean; isOwner: boolean; actions?: FlowActions; base: string }) {
  const t = makeT(words);
  const [flow, setFlow] = useState<SetupFlow | null>(initial);
  const [results, setResults] = useState<FlowResults | null>(initialResults);
  const [error, setError] = useState<FlowError | null>(null);
  const [saved, setSaved] = useState(false);
  const [busy, startBusy] = useTransition();
  const [sentence, setSentence] = useState("");
  const [channel, setChannel] = useState<FlowChannel>("either");
  // one id for this form: a second press of "Make a plan" is the same request (C1 answers the same flow, no second model call); a new id after a plan was made
  const [requestId, setRequestId] = useState(() => crypto.randomUUID());
  const [questions, setQuestions] = useState<string[]>(initial?.questions ?? []);
  const [dropPeople, setDropPeople] = useState<ReadonlySet<string>>(new Set());
  const [dropPhotos, setDropPhotos] = useState<ReadonlySet<string>>(new Set());
  const live = actions !== undefined;
  // the plan shows its first 20 people; "Show the rest" reads the whole list, a page at a time
  const [allPeople, setAllPeople] = useState<FlowPerson[] | null>(null);
  const [nextPeople, setNextPeople] = useState<string | null>(null);

  const take = (r: FlowReply, keepEdits = false) => {
    if (!r.ok) return setError(r.error);
    setError(null);
    setFlow(r.flow);
    setResults(r.results ?? results);
    if (!keepEdits) {
      setQuestions(r.flow.questions);
      setDropPeople(new Set());
      setDropPhotos(new Set());
    }
  };
  const go = (fn: () => Promise<FlowReply>, after?: (r: FlowReply) => void) =>
    startBusy(async () => {
      setSaved(false);
      const r = await fn().catch((): FlowReply => ({ ok: false, error: "down" }));
      take(r);
      after?.(r);
    });
  const toggle = (set: ReadonlySet<string>, id: string): ReadonlySet<string> => {
    const next = new Set(set);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    return next;
  };
  const errorBox = error ? (
    <p role="alert" data-part="sf-error" className={alertBox}>
      {t(`sf.err.${error}`)}
    </p>
  ) : null;

  // ---- Tell
  const tell = (
    <form
      data-part="sf-tell"
      className="flex flex-col gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (actions) go(() => actions.start(sentence, channel, requestId), (r) => r.ok && setRequestId(crypto.randomUUID()));
      }}
    >
      <label htmlFor="sf-sentence" className="text-base font-semibold">
        {t("sf.tell.h")}
      </label>
      <textarea id="sf-sentence" value={sentence} onChange={(e) => setSentence(e.target.value)} rows={3} maxLength={SENTENCE.max} placeholder={t("sf.tell.ph")} className="w-full rounded-lg border border-edge bg-surface p-3 text-base" disabled={!canWrite || !live || busy} />
      <label htmlFor="sf-channel" className="text-sm font-semibold">
        {t("sf.tell.channel")}
      </label>
      <select id="sf-channel" value={channel} onChange={(e) => setChannel(e.target.value as FlowChannel)} className="min-h-11 rounded-lg border border-edge bg-surface px-3 text-base" disabled={!canWrite || !live || busy}>
        {FLOW_CHANNELS.map((c) => (
          <option key={c} value={c}>
            {t(`sf.ch.${c}`)}
          </option>
        ))}
      </select>
      <button type="submit" className={btnMain} disabled={!canWrite || !live || busy || sentence.trim().length < SENTENCE.min}>
        {busy ? t("sf.tell.working") : t("sf.tell.go")}
      </button>
    </form>
  );
  if (!flow) return <div>{tell}{errorBox}</div>;

  const editable = flow.state === "drafted" || flow.state === "reviewing";
  const patch = (): PlanPatch => ({
    questions: questions.map((q) => q.trim()).filter((q) => q !== ""),
    photoIds: flow.photos.filter((p) => !dropPhotos.has(p.photoId)).map((p) => p.photoId),
    // the people taken off (C1's `remove_person_ids`: the first 20 are shown, the server keeps everyone else as they are)
    ...(dropPeople.size > 0 ? { removePersonIds: [...dropPeople] } : {}),
  });
  const questionsOk = questions.map((q) => q.trim()).filter((q) => q !== "").every((q) => q.length >= QUESTION.min && q.length <= QUESTION.max) && questions.some((q) => q.trim() !== "");

  return (
    <div className="flex flex-col gap-5" data-state={flow.state}>
      <header className="flex flex-wrap items-baseline gap-3">
        <span data-part="sf-state" className="rounded-md border border-line bg-surface-2 px-2.5 py-0.5 text-sm font-semibold">
          {t(`sf.state.${flow.state}`)}
        </span>
        <p className="m-0 text-base [overflow-wrap:anywhere]" lang="en">
          {flow.sentence}
        </p>
      </header>
      {flow.needs === "more_detail" ? (
        <div data-part="sf-more" className={noteBox}>
          <p className="m-0 mb-3">{t("sf.more")}</p>
          {tell}
        </div>
      ) : null}
      {errorBox}

      {flow.needs === "more_detail" ? null : (
        <>
          <section aria-labelledby="sf-people" data-part="sf-people" className="flex flex-col gap-2">
            <h2 id="sf-people" className={`${pageH2} !mt-0`}>
              {t("sf.people.h")}
            </h2>
            <p className="m-0 text-base">{t("sf.people.sub", { ready: flow.people.ready, count: flow.people.count })}</p>
            {Object.keys(flow.people.notReady).length > 0 ? (
              <ul data-part="sf-left-out" className="m-0 list-none p-0 text-sm text-muted">
                {Object.entries(flow.people.notReady).map(([reason, n]) => (
                  <li key={reason}>{t("sf.people.left", { n, reason: (BLOCKED as readonly string[]).includes(reason) ? t(`sf.blocked.${reason}`) : reason })}</li>
                ))}
              </ul>
            ) : null}
            <ul className="m-0 flex list-none flex-col gap-1 p-0">
              {(allPeople ?? flow.people.preview).map((p) => (
                <li key={p.personId} data-person={p.personId} className="flex min-h-11 flex-wrap items-center gap-x-3 gap-y-1 border-t border-line py-1.5">
                  <span className={`font-semibold ${dropPeople.has(p.personId) ? "line-through opacity-60" : ""}`}>{p.name}</span>
                  <span dir="ltr" className="text-sm text-muted">{p.phoneHint}</span>
                  {p.ready ? null : <span className="text-sm text-amber-text">{p.blocked ? t(`sf.blocked.${p.blocked}`) : t("sf.blocked.other")}</span>}
                  {editable && canWrite && live ? (
                    <button type="button" className={`${btnQuiet} ml-auto !min-h-11`} aria-pressed={dropPeople.has(p.personId)} onClick={() => setDropPeople((s) => toggle(s, p.personId))}>
                      {t(dropPeople.has(p.personId) ? "sf.people.keep" : "sf.people.remove")}
                    </button>
                  ) : null}
                </li>
              ))}
            </ul>
            {flow.people.count > (allPeople ?? flow.people.preview).length ? (
              <div className="flex flex-wrap items-center gap-3">
                <p className={`${fieldHelp} m-0`}>{t("sf.people.more", { n: flow.people.count - (allPeople ?? flow.people.preview).length })}</p>
                {live && actions && (allPeople === null || nextPeople !== null) ? (
                  <button
                    type="button"
                    className={`${btnQuiet} !min-h-11`}
                    disabled={busy}
                    onClick={() =>
                      startBusy(async () => {
                        const r = await actions.more(flow.id, allPeople === null ? null : nextPeople).catch((): { ok: false; error: FlowError } => ({ ok: false, error: "down" }));
                        if (!r.ok) return setError(r.error);
                        setError(null);
                        setAllPeople((all) => (all === null ? r.people : [...all, ...r.people]));
                        setNextPeople(r.next);
                      })
                    }
                  >
                    {t("sf.people.rest")}
                  </button>
                ) : null}
              </div>
            ) : null}
          </section>

          <section aria-labelledby="sf-questions" data-part="sf-questions" className="flex flex-col gap-2">
            <h2 id="sf-questions" className={`${pageH2} !mt-0`}>
              {t("sf.q.h")}
            </h2>
            {editable ? (
              <>
                {questions.map((q, i) => (
                  <div key={i} className="flex items-start gap-2">
                    <textarea aria-label={t("sf.q.n", { n: i + 1 })} value={q} rows={2} maxLength={QUESTION.max} onChange={(e) => setQuestions((all) => all.map((x, j) => (j === i ? e.target.value : x)))} className="min-w-0 flex-1 rounded-lg border border-edge bg-surface p-2 text-base" disabled={!canWrite || !live || busy} />
                    <button type="button" className={`${btnQuiet} !min-h-11`} onClick={() => setQuestions((all) => all.filter((_, j) => j !== i))} disabled={!canWrite || !live || busy || questions.length <= 1}>
                      {t("sf.q.remove")}
                    </button>
                  </div>
                ))}
                {questions.length < QUESTION.most ? (
                  <button type="button" className={`${btnQuiet} self-start`} onClick={() => setQuestions((all) => [...all, ""])} disabled={!canWrite || !live || busy}>
                    {t("sf.q.add")}
                  </button>
                ) : null}
                <p className={fieldHelp}>{t("sf.q.hint")}</p>
              </>
            ) : (
              <ol className="m-0 pl-5">
                {flow.questions.map((q, i) => (
                  <li key={i} lang="en">{q}</li>
                ))}
              </ol>
            )}
          </section>

          <section aria-labelledby="sf-photos" data-part="sf-photos" className="flex flex-col gap-2">
            <h2 id="sf-photos" className={`${pageH2} !mt-0`}>
              {t("sf.photos.h")}
            </h2>
            {flow.photos.length === 0 ? (
              <p className="m-0 text-sm text-muted">{t("sf.photos.none")}</p>
            ) : (
              <ul className="m-0 flex list-none flex-wrap gap-3 p-0">
                {flow.photos.slice(0, MOST_PHOTOS).map((p) => (
                  <li key={p.photoId} data-photo={p.photoId} className="flex w-28 flex-col gap-1">
                    {p.thumbUrl ? (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img src={p.thumbUrl} alt={p.itemName ?? t("sf.photo.n", { n: flow.photos.indexOf(p) + 1 })} referrerPolicy="no-referrer" className={`h-28 w-28 rounded-lg object-cover ${dropPhotos.has(p.photoId) ? "opacity-40" : ""}`} />
                    ) : (
                      <span className="grid h-28 w-28 place-items-center rounded-lg bg-surface-2 text-center text-xs text-muted">{p.itemName ?? t("sf.photo.n", { n: flow.photos.indexOf(p) + 1 })}</span>
                    )}
                    <span className="text-sm [overflow-wrap:anywhere]">{p.itemName ?? t("sf.photo.n", { n: flow.photos.indexOf(p) + 1 })}</span>
                    {editable && canWrite && live ? (
                      <button type="button" className={`${btnQuiet} !min-h-11`} aria-pressed={dropPhotos.has(p.photoId)} onClick={() => setDropPhotos((s) => toggle(s, p.photoId))}>
                        {t(dropPhotos.has(p.photoId) ? "sf.people.keep" : "sf.photos.remove")}
                      </button>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
          </section>

          {editable && canWrite ? (
            <div className="flex flex-wrap items-center gap-3">
              <button type="button" className={btnQuiet} disabled={!live || busy || !questionsOk} onClick={() => actions && go(() => actions.save(flow.id, patch()), (r) => setSaved(r.ok))}>
                {t("sf.save")}
              </button>
              {saved ? <span role="status" className="text-sm text-green-text">{t("sf.saved")}</span> : null}
            </div>
          ) : null}

          {editable ? (
            <section aria-labelledby="sf-approve" data-part="sf-approve" className="flex flex-col gap-3 border-t border-line pt-4">
              <h2 id="sf-approve" className={`${pageH2} !mt-0`}>
                {t("sf.approve.h")}
              </h2>
              <p className="m-0 text-base">{t("sf.approve.text")}</p>
              <p data-part="sf-check" className="m-0 text-base font-semibold">
                {t("sf.approve.check")}
              </p>
              {flow.state !== "reviewing" ? <p className={fieldHelp}>{t("sf.approve.first")}</p> : null}
              {isOwner ? (
                <button type="button" className={btnMain} disabled={!live || busy || flow.state !== "reviewing" || flow.people.ready === 0} onClick={() => actions && go(() => actions.approve(flow.id))}>
                  {t("sf.approve.go")}
                </button>
              ) : (
                <p className={fieldHelp}>{t("sf.approve.owner")}</p>
              )}
              {flow.people.ready === 0 ? <p className={fieldHelp}>{t("sf.approve.nobody")}</p> : null}
            </section>
          ) : null}
        </>
      )}

      {flow.state === "approved" ? (
        <section data-part="sf-run" className="flex flex-col gap-3 border-t border-line pt-4">
          <p className="m-0 text-base">{t("sf.run.text")}</p>
          {isOwner ? (
            <div className="flex flex-wrap gap-3">
              <button type="button" className={btnMain} disabled={!live || busy} onClick={() => actions && go(() => actions.run(flow.id))}>
                {t("sf.run.go")}
              </button>
              <button type="button" className={btnQuiet} disabled={!live || busy} onClick={() => actions && go(() => actions.cancel(flow.id))}>
                {t("sf.cancel")}
              </button>
            </div>
          ) : (
            <p className={fieldHelp}>{t("sf.approve.owner")}</p>
          )}
        </section>
      ) : null}

      {flow.state === "running" || flow.state === "done" || flow.state === "cancelled" || flow.state === "failed" ? (
        <section aria-labelledby="sf-results" data-part="sf-results" className="flex flex-col gap-3">
          <h2 id="sf-results" className={`${pageH2} !mt-0`}>
            {t("sf.results.h")}
          </h2>
          {flow.state === "running" ? <p className={okBox}>{t("sf.results.running")}</p> : null}
          {flow.state === "failed" ? <p role="alert" className={alertBox}>{t("sf.results.failed")}</p> : null}
          {results ? (
            <>
              <dl data-part="sf-totals" className="m-0 grid grid-cols-2 gap-3 sm:grid-cols-5">
                {(["people", "ready", "called", "answered", "yes", "no", "maybe", "noAnswer", "messaged", "notReady"] as const).map((k) => (
                  <div key={k}>
                    <dt className="text-sm text-muted">{t(`sf.tot.${k}`)}</dt>
                    <dd className="m-0 font-display text-2xl font-bold tabular-nums">{results.totals[k]}</dd>
                  </div>
                ))}
              </dl>
              <ul className="m-0 flex list-none flex-col gap-1 p-0">
                {results.people.map((p) => (
                  <li key={p.personId} data-result={p.personId} className="flex flex-wrap items-baseline gap-x-3 gap-y-1 border-t border-line py-1.5">
                    <span className="font-semibold">{p.name}</span>
                    <span dir="ltr" className="text-sm text-muted">{p.phoneHint}</span>
                    <span className="text-sm">{t(`sf.st.${p.state}`)}</span>
                    {p.reply ? <span className="text-sm font-semibold">{t(`sf.reply.${p.reply}`)}</span> : null}
                    {p.blocked ? <span className="text-sm text-amber-text">{t(`sf.blocked.${p.blocked}`)}</span> : null}
                    {p.note ? <span lang="en" className="text-sm text-muted [overflow-wrap:anywhere]">{p.note}</span> : null}
                  </li>
                ))}
              </ul>
            </>
          ) : null}
          <div className="flex flex-wrap gap-3">
            {flow.state === "running" ? (
              <>
                <button type="button" className={btnQuiet} disabled={!live || busy} onClick={() => actions && go(() => actions.refresh(flow.id))}>
                  {t("sf.refresh")}
                </button>
                {isOwner ? (
                  <button type="button" className={btnQuiet} disabled={!live || busy} onClick={() => actions && go(() => actions.cancel(flow.id))}>
                    {t("sf.cancel")}
                  </button>
                ) : null}
              </>
            ) : null}
            <a className={btnQuiet} href={base}>
              {t("sf.again")}
            </a>
          </div>
        </section>
      ) : null}
    </div>
  );
}
