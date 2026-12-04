"use client";

import * as React from "react";

import { AGREEMENT_WORDS_MAX, GOAL_MAX, GOAL_MIN, HOW_AGREED, NO_AGREEMENT, PERSON_NAME_MAX, agreementProblem, callRefusalKey, indianMobile, todayInIndia, type Agreement, type CallDone, type CallList, type CallPerson, type CallRefusal, type HowAgreed } from "@/lib/employees/outgoing";

import { Tick } from "../../ds/Tick";
import { alertBox, btnMain, btnQuiet, fieldHelp, fieldInput, fieldLabel, fieldTextarea, noteBox, pillAmber, pillGreen } from "../../ui";
import { makeT, type Words } from "../../words";
import { OutgoingPractice } from "./OutgoingPractice";
import { Card, type CallActions, type TabProps } from "./shared";

type T = ReturnType<typeof makeT>;
const day = (iso: string, lang: string): string => {
  const d = new Date(`${iso}T00:00:00Z`);
  return Number.isNaN(d.getTime()) ? iso : new Intl.DateTimeFormat(`${lang}-IN`, { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }).format(d);
};

type Draft = { ticked: boolean; how: HowAgreed | ""; on: string; words: string };
const draftOf = (a: Agreement | null): Draft => ({ ticked: Boolean(a?.how && a.agreedOn), how: a?.how ?? "", on: a?.agreedOn ?? "", words: a?.words ?? "" });
/** The tick unticked records NO agreement (the person is listed and not called); ticked, it needs how and the day. */
const agreementOf = (d: Draft): Agreement => (d.ticked ? { how: d.how === "" ? null : d.how, agreedOn: d.on === "" ? null : d.on, words: d.words.trim() === "" ? null : d.words.trim() } : NO_AGREEMENT);
const incomplete = (d: Draft): boolean => d.ticked && (d.how === "" || d.on === "" || agreementProblem(agreementOf(d), todayInIndia()) !== null);

function AgreementFields({ t, value, onChange, id }: { t: T; value: Draft; onChange: (d: Draft) => void; id: string }) {
  return (
    <fieldset className="m-0 flex min-w-0 flex-col gap-3 border-0 p-0">
      <Tick label={t("emp.calls.agree.tick")} checked={value.ticked} onChange={(e) => onChange({ ...value, ticked: e.target.checked })} />
      {value.ticked ? (
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label htmlFor={`${id}-how`} className={fieldLabel}>{t("emp.calls.agree.how")}</label>
            <select id={`${id}-how`} value={value.how} onChange={(e) => onChange({ ...value, how: e.target.value as HowAgreed | "" })} className={fieldInput}>
              <option value="">{t("emp.calls.agree.choose")}</option>
              {HOW_AGREED.map((h) => (
                <option key={h} value={h}>{t(`emp.calls.agree.how.${h}`)}</option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor={`${id}-on`} className={fieldLabel}>{t("emp.calls.agree.on")}</label>
            <input id={`${id}-on`} type="date" max={todayInIndia()} value={value.on} onChange={(e) => onChange({ ...value, on: e.target.value })} className={fieldInput} />
          </div>
          <div className="sm:col-span-2">
            <label htmlFor={`${id}-words`} className={fieldLabel}>{t("emp.calls.agree.words")}</label>
            <input id={`${id}-words`} maxLength={AGREEMENT_WORDS_MAX} value={value.words} onChange={(e) => onChange({ ...value, words: e.target.value })} className={fieldInput} />
          </div>
        </div>
      ) : (
        <p className="m-0 text-sm text-muted">{t("emp.calls.agree.none")}</p>
      )}
    </fieldset>
  );
}

/** One write of the call list: busy, or the closed refusal in plain words; a good answer is the list read again. */
function useMove(onList: (l: CallList) => void) {
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<CallRefusal | null>(null);
  const run = async (move: () => Promise<CallDone<CallList>>): Promise<boolean> => {
    setBusy(true);
    setError(null);
    try {
      const out = await move();
      if (out.ok) onList(out.data);
      else setError(out.error);
      return out.ok;
    } catch {
      setError("unavailable");
      return false;
    } finally {
      setBusy(false);
    }
  };
  return { busy, error, run, clear: () => setError(null), fail: setError };
}
const Refused = ({ t, error }: { t: T; error: CallRefusal | null }) => (error ? <p role="alert" data-part="calls-error" className={`${alertBox} m-0`}>{t(callRefusalKey(error))}</p> : null);

function Person({ t, lang, person, calls, canEdit, onList }: { t: T; lang: string; person: CallPerson; calls: CallActions; canEdit: boolean; onList: (l: CallList) => void }) {
  const [open, setOpen] = React.useState<"agreement" | "remove" | null>(null);
  const [draft, setDraft] = React.useState<Draft>(() => draftOf(person.agreement));
  const move = useMove(onList);
  const id = React.useId();
  const a = person.agreement;
  const save = async () => {
    if (incomplete(draft)) return move.fail("validation_error");
    if (await move.run(() => calls.agree(person.id, agreementOf(draft)))) setOpen(null);
  };
  const toggle = (what: "agreement" | "remove") => {
    move.clear();
    setDraft(draftOf(person.agreement));
    setOpen((o) => (o === what ? null : what));
  };
  return (
    <li data-part="calls-person" data-ready={person.ready} className="flex flex-col gap-2 border-t border-line py-3">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="min-w-0 break-words text-base font-semibold text-ink">{person.name}</span>
        {person.phoneHint ? <span className="text-[15px] text-muted">{person.phoneHint}</span> : null}
        <span className={person.ready ? pillGreen : `${pillAmber} whitespace-normal`}>{person.ready ? t("emp.calls.ready") : t(`emp.calls.blocked.${person.blocked ?? "other"}`)}</span>
      </div>
      <p className="m-0 text-sm text-muted">{a?.how && a.agreedOn ? t("emp.calls.agree.summary", { how: t(`emp.calls.agree.how.${a.how}`), date: day(a.agreedOn, lang) }) : t("emp.calls.agree.missing")}</p>
      {person.result ? (
        <p data-part="calls-result" className="m-0 text-[15px] text-ink">
          {t(`emp.calls.result.${person.result.state}`)}
          {person.result.reply ? ` · ${t("emp.calls.try.reply", { reply: t(`emp.calls.reply.${person.result.reply}`) })}` : ""}
          {person.result.note ? ` · ${person.result.note}` : ""}
        </p>
      ) : null}
      {canEdit ? (
        <div className="flex flex-wrap gap-2">
          <button type="button" aria-expanded={open === "agreement"} onClick={() => toggle("agreement")} className={btnQuiet}>{t("emp.calls.agree.edit")}</button>
          <button type="button" aria-expanded={open === "remove"} onClick={() => toggle("remove")} className={btnQuiet}>{t("emp.calls.remove")}</button>
        </div>
      ) : null}
      {open === "agreement" ? (
        <div className="flex flex-col gap-3">
          <AgreementFields t={t} value={draft} onChange={setDraft} id={id} />
          {incomplete(draft) ? <p className="m-0 text-sm font-semibold text-ink">{t("emp.calls.agree.need")}</p> : null}
          <button type="button" disabled={move.busy || incomplete(draft)} onClick={() => void save()} className={`${btnMain} self-start`}>{t("emp.page.save")}</button>
        </div>
      ) : null}
      {open === "remove" ? (
        <div className="flex flex-wrap items-center gap-3" data-part="calls-remove">
          <p className="m-0 text-base text-ink">{t("emp.calls.remove.confirm", { person: person.name })}</p>
          <button type="button" disabled={move.busy} onClick={() => void move.run(() => calls.release(person.id))} className={btnMain}>{t("emp.calls.remove.yes")}</button>
          <button type="button" onClick={() => setOpen(null)} className={btnQuiet}>{t("emp.calls.cancel")}</button>
        </div>
      ) : null}
      <Refused t={t} error={move.error} />
    </li>
  );
}

function AddPerson({ t, calls, onList }: { t: T; calls: CallActions; onList: (l: CallList) => void }) {
  const [name, setName] = React.useState("");
  const [phone, setPhone] = React.useState("");
  const [draft, setDraft] = React.useState<Draft>(() => draftOf(null));
  const move = useMove(onList);
  const id = React.useId();
  const ready = name.trim() !== "" && phone.trim() !== "" && !incomplete(draft);
  return (
    <form
      noValidate
      data-part="calls-add"
      className="flex flex-col gap-3 border-t border-line pt-4"
      onSubmit={(e) => {
        e.preventDefault();
        if (!ready || move.busy) return;
        void move.run(() => calls.add({ name: name.trim(), phone: indianMobile(phone), agreement: agreementOf(draft) })).then((ok) => {
          if (!ok) return;
          setName("");
          setPhone("");
          setDraft(draftOf(null));
        });
      }}
    >
      <h3 className="m-0 font-display text-base font-bold text-ink">{t("emp.calls.add.title")}</h3>
      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <label htmlFor={`${id}-name`} className={fieldLabel}>{t("emp.calls.add.name")}</label>
          <input id={`${id}-name`} maxLength={PERSON_NAME_MAX} value={name} onChange={(e) => setName(e.target.value)} className={fieldInput} />
        </div>
        <div>
          <label htmlFor={`${id}-phone`} className={fieldLabel}>{t("emp.calls.add.phone")}</label>
          <input id={`${id}-phone`} inputMode="tel" maxLength={20} value={phone} onChange={(e) => setPhone(e.target.value)} className={fieldInput} />
        </div>
      </div>
      <AgreementFields t={t} value={draft} onChange={setDraft} id={id} />
      {incomplete(draft) ? <p className="m-0 text-sm font-semibold text-ink">{t("emp.calls.agree.need")}</p> : null}
      <button type="submit" disabled={!ready || move.busy} className={`${btnMain} self-start`}>{t("emp.calls.add.button")}</button>
      <Refused t={t} error={move.error} />
    </form>
  );
}

/** Start is offered only while calling is switched on, only to the Owner, and asks once more with the number of people it will phone. */
function Start({ t, list, calls, isOwner, onList }: { t: T; list: CallList; calls: CallActions; isOwner: boolean; onList: (l: CallList) => void }) {
  const [asking, setAsking] = React.useState(false);
  const [started, setStarted] = React.useState(false);
  const move = useMove(onList);
  const ready = list.people.filter((p) => p.ready).length;
  if (!list.callingOn || !isOwner) return null;
  return (
    <div className="flex flex-col gap-3 border-t border-line pt-4" data-part="calls-start">
      {asking ? (
        <div className="flex flex-wrap items-center gap-3">
          <p className="m-0 text-base font-semibold text-ink">{t("emp.calls.start.confirm", { n: ready })}</p>
          <button
            type="button"
            disabled={move.busy}
            onClick={() => void move.run(() => calls.start()).then((ok) => {
              setAsking(false);
              setStarted(ok);
            })}
            className={btnMain}
          >
            {t("emp.calls.start.yes")}
          </button>
          <button type="button" onClick={() => setAsking(false)} className={btnQuiet}>{t("emp.calls.cancel")}</button>
        </div>
      ) : (
        <button type="button" disabled={ready === 0} onClick={() => { setStarted(false); move.clear(); setAsking(true); }} className={`${btnMain} self-start`}>{t("emp.calls.start.button")}</button>
      )}
      {ready === 0 ? <p className="m-0 text-sm text-muted">{t("emp.calls.err.nobody_ready")}</p> : null}
      {started ? <p role="status" className="m-0 text-base font-semibold text-green-text">{t("emp.calls.start.done")}</p> : null}
      <Refused t={t} error={move.error} />
    </div>
  );
}

function Goal({ t, emp, words, canEdit, calls, sample, onChange }: { t: T; emp: TabProps["emp"]; words: Words; canEdit: boolean; calls: CallActions; sample: boolean; onChange: TabProps["onChange"] }) {
  const saved = emp.outgoing?.goal ?? "";
  const [text, setText] = React.useState(saved);
  const [busy, setBusy] = React.useState(false);
  const [done, setDone] = React.useState(false);
  const [error, setError] = React.useState<CallRefusal | null>(null);
  const editable = canEdit && !sample;
  const put = async (goal: string | null) => {
    if (goal !== null && goal.length < GOAL_MIN) return setError("too_short");
    setBusy(true);
    setError(null);
    setDone(false);
    try {
      const out = await calls.saveGoal(goal);
      if (out.ok) {
        onChange({ ...emp, outgoing: { goal: out.data.goal } });
        setText(out.data.goal ?? "");
        setDone(true);
      } else setError(out.error);
    } catch {
      setError("unavailable");
    } finally {
      setBusy(false);
    }
  };
  const dirty = text.trim() !== saved;
  return (
    <>
      <Card title={t("emp.calls.goal.title", { name: emp.name })} desc={t("emp.calls.goal.help")}>
        <div>
          <label htmlFor="emp-goal" className={fieldLabel}>{t("emp.calls.goal.label")}</label>
          <textarea id="emp-goal" rows={3} maxLength={GOAL_MAX} disabled={!editable} value={text} onChange={(e) => { setDone(false); setText(e.target.value); }} aria-describedby="emp-goal-rules" className={fieldTextarea} />
          <p id="emp-goal-rules" className={fieldHelp}>{t("emp.calls.goal.rules")}</p>
        </div>
        {editable ? (
          <div className="flex flex-wrap items-center gap-3">
            <button type="button" disabled={busy || !dirty || text.trim() === ""} onClick={() => void put(text.trim())} className={btnMain}>{t("emp.page.save")}</button>
            {saved !== "" ? <button type="button" disabled={busy} onClick={() => void put(null)} className={btnQuiet}>{t("emp.calls.goal.clear")}</button> : null}
            <span role="status" aria-live="polite" className="text-[15px] font-semibold text-green-text">{done ? t("emp.page.saved") : ""}</span>
          </div>
        ) : null}
        <Refused t={t} error={error} />
      </Card>
      {canEdit ? <OutgoingPractice emp={emp} words={words} sample={sample} unsaved={dirty} /> : null}
    </>
  );
}

/**
 * Calls to people (C1's docs/contracts/outgoing-employee.md): what this employee should call about, a practice of that call, and the people the owner chose. Whether anyone may be called is the API's answer (`ready`, and `calling.on`):
 * the screen shows the published calling rule, never works it out, and offers Start only while the API says calling is switched on. `sample` = made-up people, labelled, with nothing to change.
 */
export function CallsTab({ emp, words, canEdit, onChange, calls, sample, isOwner, lang }: TabProps & { calls: CallActions; sample: boolean; isOwner: boolean; lang: string }) {
  const t = makeT(words);
  const [list, setList] = React.useState<CallList | null>(null);
  const [failed, setFailed] = React.useState<CallRefusal | null>(null);
  const [tries, setTries] = React.useState(0);
  const { load } = calls;
  const actions = React.useRef(load);
  React.useEffect(() => {
    actions.current = load;
  }, [load]);
  React.useEffect(() => {
    if (!canEdit) return; // the list is the Owner's and Admin's
    let gone = false;
    void actions.current().then(
      (out) => {
        if (gone) return;
        if (out.ok) setList(out.data);
        else setFailed(out.error);
      },
      () => {
        if (!gone) setFailed("unavailable");
      },
    );
    return () => {
      gone = true;
    };
  }, [canEdit, tries]);
  return (
    <>
      {sample ? <p data-part="calls-sample" className={`${noteBox} m-0`}>{t("emp.calls.sample")}</p> : null}
      <Goal t={t} emp={emp} words={words} canEdit={canEdit} calls={calls} sample={sample} onChange={onChange} />
      {canEdit ? (
        <Card title={t("emp.calls.people.title")}>
          <p data-part="calls-rule" className="m-0 text-base text-ink">{t("calling.rules.1")}</p>
          <p className="m-0 text-[15px] text-muted">{t("emp.calls.rule.tick")}</p>
          {list ? (
            <>
              {!list.callingOn ? <p data-part="calls-off" className={`${noteBox} m-0`}>{t("emp.calls.off")}</p> : null}
              <p className="m-0 text-[15px] text-muted">{t("emp.calls.people.help", { from: list.hours.from, to: list.hours.to })}</p>
              {list.people.length === 0 ? (
                <p className="m-0 text-base text-ink">{t("emp.calls.people.empty")}</p>
              ) : (
                <ul className="m-0 list-none p-0">
                  {list.people.map((p) => (
                    <Person key={p.id} t={t} lang={lang} person={p} calls={calls} canEdit={!sample} onList={setList} />
                  ))}
                </ul>
              )}
              {sample ? null : <AddPerson t={t} calls={calls} onList={setList} />}
              <Start t={t} list={list} calls={calls} isOwner={isOwner && !sample} onList={setList} />
            </>
          ) : failed ? (
            <div className="flex flex-col items-start gap-3">
              <Refused t={t} error={failed} />
              <button type="button" onClick={() => { setFailed(null); setTries((n) => n + 1); }} className={btnQuiet}>{t("emp.calls.retry")}</button>
            </div>
          ) : (
            <p role="status" className="m-0 text-base text-muted">{t("emp.calls.people.loading")}</p>
          )}
        </Card>
      ) : null}
    </>
  );
}
