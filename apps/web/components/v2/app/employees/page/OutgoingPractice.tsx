"use client";

import * as React from "react";

import { isVoiceLang } from "@/lib/browser-voice/protocol";
import { primeAudio } from "@/lib/browser-voice/audio-io";
import { PERSON_NAME_MAX } from "@/lib/employees/outgoing";
import type { Employee } from "@/lib/employees/types";

import { AskVoiceContext } from "../../today/ask/ask-store";
import { PracticeOutcome } from "../../practice/PracticeOutcome";
import { TalkLiveBody } from "../../ds/talk/TalkLive";
import { useTalkLive } from "../../ds/talk/use-talk-live";
import { btnMain, fieldInput, fieldLabel } from "../../ui";
import { makeT, type Words } from "../../words";
import { Card } from "./shared";

/**
 * Practise the call this employee would make: it speaks first, the person at the screen answers as the one being called; nobody is dialled and nothing is saved, so the calling rules do not stand in its way. It is offered ONLY when the API
 * can do it (the employee carries `outgoing`): an older API would ignore the request and answer as on an incoming call. Without a real voice here it says so; the made-up conversation of other screens is never played.
 */
export function OutgoingPractice({ emp, words, sample, unsaved }: { emp: Employee; words: Words; sample: boolean; unsaved: boolean }) {
  const t = makeT(words);
  const voice = React.useContext(AskVoiceContext);
  const why = sample || !emp.outgoing ? "emp.calls.try.sample" : !voice ? "emp.calls.try.no_voice" : !emp.outgoing.goal || unsaved ? "emp.calls.try.save_first" : null;
  return (
    <Card title={t("emp.calls.try.title")} desc={t("emp.calls.try.help", { name: emp.name })}>
      {why ? (
        <p data-part="calls-try-off" className="m-0 text-base text-ink">{t(why)}</p>
      ) : (
        <Live emp={emp} words={words} />
      )}
    </Card>
  );
}

function Live({ emp, words }: { emp: Employee; words: Words }) {
  const t = makeT(words);
  const [person, setPerson] = React.useState("");
  const spoken = emp.languages.find((l) => isVoiceLang(l));
  const live = useTalkLive("practice", { ...(spoken && isVoiceLang(spoken) ? { language: spoken } : {}), practice: { employeeId: emp.id, rehearse: { personName: person.trim() || null } } });
  const { finished, end } = live;
  React.useEffect(() => {
    if (finished) end();
  }, [finished, end]);
  const said = live.reply ? (
    <div role="status" data-part="calls-try-reply" className="flex flex-col gap-1 rounded-lg border border-line bg-surface-2 px-3 py-2">
      <p className="m-0 text-sm font-semibold text-ink">{t("emp.calls.try.reply", { reply: t(`emp.calls.reply.${live.reply.answer}`) })}</p>
      {live.reply.note ? <p className="m-0 break-words text-sm text-muted">{live.reply.note}</p> : null}
    </div>
  ) : null;
  if (live.active) {
    return (
      <div className="flex flex-col gap-3">
        <TalkLiveBody live={live} words={words} language={emp.name} />
        {said}
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-3">
      {said}
      <PracticeOutcome outcome={live.outcome} followUp={live.followUp} words={(k) => t(k)} prefix="tv6.talk.outcome" />
      <div className="max-w-sm">
        <label htmlFor="emp-try-person" className={fieldLabel}>{t("emp.calls.try.person")}</label>
        <input id="emp-try-person" maxLength={PERSON_NAME_MAX} value={person} onChange={(e) => setPerson(e.target.value)} className={fieldInput} />
      </div>
      <button
        type="button"
        data-part="calls-try"
        onClick={() => {
          primeAudio(); // the microphone is asked for IN this tap
          live.start();
        }}
        className={`${btnMain} self-start`}
      >
        {t("emp.calls.try.start")}
      </button>
    </div>
  );
}
