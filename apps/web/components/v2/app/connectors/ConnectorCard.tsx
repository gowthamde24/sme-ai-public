"use client";

import { useRouter } from "next/navigation";
import * as React from "react";

import { ERROR_WORDS, type Card, type Connection, type Deliveries, type Fail } from "@/lib/api/crm-push";

import { SetUpForMe, type SetupBox } from "../connect/SetUpForMe";
import { SignInStatus } from "../connect/SignInStatus";
import { useSignInTab } from "../connect/sign-in-tab";
import { copyToClipboard } from "../lead-desk/CopyBox";
import { btnMain, btnQuiet, fieldInput, fieldLabel } from "../ui";
import { makeT, type Words } from "../words";
import type { ConnectorActions, Ok } from "./actions";

const when = (iso: string) => new Date(iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "numeric", minute: "2-digit", hour12: true });
const OTHER = "__other";

/** The state line of a card: a dot and one sentence, never an alarm. */
export function stateOf(card: Card): "connected" | "not" | "setup" | "failing" | "paused" {
  if (card.state === "needs_setup") return "setup";
  if (!card.connection) return "not";
  if (card.connection.failing) return "failing";
  return card.connection.active ? "connected" : "paused";
}

/**
 * One connector: a boxed card (it is a thing you connect) with its state, and when opened the steps to do in the other tool, the plain connect form (a labelled field for each key and setting), then, once connected, when to send, the field table,
 * Test connection, Pause, the delivery log and Disconnect. A key lives in this component's state only while it is being typed: it is cleared the moment it is sent, and no answer ever carries one.
 */
export function ConnectorCard({ card, words, events, actions, readOnly, open, onToggle, setup = null }: { card: Card; words: Words; events: readonly string[]; actions: ConnectorActions; readOnly: boolean; open: boolean; onToggle: () => void; /** "Have us set it up" can store a request (the API has it): the action and each tool's state */ setup?: SetupBox | null }) {
  const t = makeT(words);
  const [conn, setConn] = React.useState<Connection | null>(card.connection);
  // the page's list is replaced when the server sends a new one (a refresh after a save)
  // eslint-disable-next-line react-hooks/set-state-in-effect
  React.useEffect(() => setConn(card.connection), [card.connection]);
  const [busy, setBusy] = React.useState(false);
  const [problem, setProblem] = React.useState<string | null>(null);
  const [note, setNote] = React.useState<string | null>(null);
  const live: Card = { ...card, connection: conn, state: card.state === "needs_setup" ? "needs_setup" : conn ? "connected" : "not_connected" };
  const st = stateOf(live);
  // `step` (the Connect buttons only) names which step failed, in small print, so a screenshot tells us the cause; it is also written to the browser console (no address, no key)
  const say = (f: Fail): string => {
    if (f.step) console.warn("connect failed at", f.step);
    return `${t(`crm.fail.${f.error}` as "crm.fail.other")}${f.step ? ` (${f.step})` : ""}`;
  };
  const run = async <T,>(go: () => Promise<Ok<T>>, done: (r: { ok: true } & T) => void) => {
    setBusy(true);
    setProblem(null);
    setNote(null);
    const r = await go();
    setBusy(false);
    if (r.ok) done(r);
    else setProblem(say(r));
  };
  const dot = st === "failing" || st === "paused" ? "bg-brand" : st === "connected" ? "bg-green-text" : "bg-muted";
  return (
    <li className="flex flex-col gap-3 rounded-xl border border-line bg-surface p-4" data-part="connector" data-type={card.type}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <h2 lang="en" className="m-0 text-[17px] font-semibold text-ink">
            {card.label}
          </h2>
          <p className="m-0 mt-1 flex items-center gap-2 text-[14px] text-muted" data-part="connector-state">
            <span aria-hidden="true" className={`size-2 shrink-0 rounded-full ${dot}`} />
            {t(`crm.state.${st}` as "crm.state.not")}
          </p>
        </div>
        <button type="button" className={btnQuiet} aria-expanded={open} onClick={onToggle}>
          {open ? t("crm.close") : t("crm.open")}
        </button>
      </div>
      {open ? (
        <div className="flex flex-col gap-4 border-t border-line pt-4" data-part="connector-panel">
          {problem ? (
            <p role="alert" className="m-0 text-[15px] font-semibold text-ink">
              {problem}
            </p>
          ) : null}
          {note ? (
            <p role="status" className="m-0 text-[15px] text-muted">
              {note}
            </p>
          ) : null}
          {card.state === "needs_setup" ? (
            <p role="note" className="m-0 flex items-start gap-2 text-[15px] text-ink">
              <span aria-hidden="true" className="mt-2 size-2 shrink-0 rounded-full bg-muted" />
              <span lang="en">{card.needsSetup}</span>
            </p>
          ) : (
            <>
              {conn?.failing ? (
                <p role="status" className="m-0 flex items-start gap-2 text-[15px] font-semibold text-ink">
                  <span aria-hidden="true" className="mt-2 size-2 shrink-0 rounded-full bg-brand" />
                  <span>{card.oauthStart ? t("crm.oauth.look", { tool: SHORT[card.type] ?? card.label }) : t("crm.failing", { tool: card.label })}</span>
                </p>
              ) : null}
              {conn && !conn.active ? <p className="m-0 text-[15px] text-muted">{t("crm.paused")}</p> : null}
              {card.setupSteps.length > 0 && !conn ? (
                <div lang="en">
                  <h3 className="m-0 text-[15px] font-semibold text-ink">{t("crm.before")}</h3>
                  <ol className="m-0 mt-1 list-decimal pl-5 text-[15px] text-muted">
                    {card.setupSteps.map((s) => (
                      <li key={s}>{s}</li>
                    ))}
                  </ol>
                </div>
              ) : null}
              {card.script ? <ScriptBox script={card.script} words={words} /> : null}
              {card.oauthStart ? (
                <>
                  <OauthConnect card={card} conn={conn} words={words} busy={busy || readOnly} start={actions.start} onProblem={(f) => setProblem(f ? say({ ok: false, error: f.error as Fail["error"], step: f.step }) : null)} />
                  {card.credentials.length > 0 || card.settings.length > 0 ? (
                    <details data-part="connector-key-way">
                      <summary className="min-h-11 cursor-pointer py-2.5 text-[15px] font-semibold text-muted">{t("crm.oauth.key")}</summary>
                      <div className="mt-2">
                        <ConnectForm card={card} conn={conn} words={words} busy={busy || readOnly} onSave={(v) => void run(() => actions.connect(card.type, v), (r) => { setConn(r.connection); setNote(t("crm.saved")); })} />
                      </div>
                    </details>
                  ) : null}
                </>
              ) : (
                <ConnectForm card={card} conn={conn} words={words} busy={busy || readOnly} onSave={(v) => void run(() => actions.connect(card.type, v), (r) => { setConn(r.connection); setNote(t("crm.saved")); })} />
              )}
              {conn ? (
                <>
                  {card.canPull ? <PullSwitch card={card} conn={conn} words={words} busy={busy || readOnly} actions={actions} run={run} setConn={setConn} /> : null}
                  <EventsForm words={words} events={events} conn={conn} busy={busy || readOnly} onSave={(ev) => void run(() => actions.change(card.type, { events: ev }), (r) => { setConn(r.connection); setNote(t("crm.saved")); })} />
                  <MappingTable card={card} conn={conn} words={words} busy={busy || readOnly} onSave={(m) => void run(() => actions.change(card.type, { mapping: m }), (r) => { setConn(r.connection); setNote(t("crm.saved")); })} />
                  <Actions card={card} conn={conn} words={words} busy={busy || readOnly} actions={actions} run={run} setConn={setConn} setNote={setNote} />
                </>
              ) : (
                <SetUpForMe tool={card.type} words={words} box={setup} />
              )}
            </>
          )}
        </div>
      ) : null}
    </li>
  );
}

/** What the person knows the tool as (the card's own label is the long form: "Zoho CRM"). */
const SHORT: Record<string, string> = { zoho_crm: "Zoho", salesforce: "Salesforce", hubspot: "HubSpot", pipedrive: "Pipedrive" };

/**
 * A tool you connect by signing in at the other tool (Zoho, Salesforce): ONE button, no keys to type. The button sends the browser to the tool's own sign-in page; the person says yes there and comes back to this page, which
 * saves the connection (OauthReturn). Salesforce has one small tick for a business with a test account. A connection that needs a fresh sign-in gets the same button, worded "again".
 */
function OauthConnect({ card, conn, words, busy, start, onProblem }: { card: Card; conn: Connection | null; words: Words; busy: boolean; start: ConnectorActions["start"]; onProblem: (f: { error: string; step?: string } | null) => void }) {
  const t = makeT(words);
  const router = useRouter();
  const variant = card.oauthVariants.find((v) => v !== "my_domain"); // the one tick this tool may carry: HubSpot "eu", Salesforce "sandbox"
  const hasAddress = card.oauthVariants.includes("my_domain"); // Salesforce: "My Salesforce address is different", under Advanced
  const [ticked, setTicked] = React.useState(false);
  const [address, setAddress] = React.useState("");
  const tool = SHORT[card.type] ?? card.label;
  const again = conn !== null;
  const signIn = useSignInTab({ tool: card.type, onChange: () => router.refresh(), connected: conn !== null && !conn.failing });
  const waiting = signIn.phase.kind === "waiting";
  // the sign-in opens in a NEW TAB: `begin` opens a blank one inside this click, before anything is awaited; this tab waits and turns Connected by itself
  const press = async (choice?: string, host?: string) => {
    onProblem(null);
    const r = await signIn.begin(() => (host === undefined ? start(card.type, choice) : start(card.type, choice, host)));
    if (!r.ok) onProblem(r);
  };
  return (
    <div className="flex flex-col gap-3" data-part="connector-oauth">
      {again ? null : <p className="m-0 text-[15px] text-muted">{t("crm.oauth.hint", { tool })}</p>}
      <div>
        <button type="button" disabled={busy || waiting} className={btnMain} onClick={() => void press(variant && ticked ? variant : undefined)}>
          {again ? t("crm.oauth.again", { tool }) : t("crm.oauth.connect", { tool })}
        </button>
      </div>
      {variant && !again ? (
        <label className="flex min-h-11 items-center gap-2 text-[15px] text-ink">
          <input type="checkbox" checked={ticked} disabled={busy || waiting} onChange={(e) => setTicked(e.target.checked)} className="size-5" />
          {t(`crm.oauth.variant.${variant}` as "crm.oauth.variant.eu")}
        </label>
      ) : null}
      {hasAddress ? (
        <details data-part="connector-oauth-advanced">
          <summary className="min-h-11 cursor-pointer py-2.5 text-[15px] font-semibold text-muted">{t("crm.oauth.advanced")}</summary>
          <div className="mt-1 flex flex-col gap-2">
            <label htmlFor={`oauth-address-${card.type}`} className={fieldLabel}>
              {t("crm.oauth.address.label")}
            </label>
            <input id={`oauth-address-${card.type}`} type="text" inputMode="url" autoComplete="off" spellCheck={false} lang="en" value={address} disabled={busy || waiting} onChange={(e) => setAddress(e.target.value)} placeholder="yourcompany.my.salesforce.com" maxLength={300} className={fieldInput} />
            <p className="m-0 text-sm text-muted">{t("crm.oauth.address.hint")}</p>
            <div>
              <button type="button" disabled={busy || waiting || address.trim() === ""} className={btnQuiet} onClick={() => void press("my_domain", address)}>
                {t("crm.oauth.address.go")}
              </button>
            </div>
          </div>
        </details>
      ) : null}
      <SignInStatus phase={signIn.phase} tool={tool} words={words} onCancel={signIn.cancel} tabGone={signIn.tabGone} />
    </div>
  );
}

/**
 * "Also bring new leads from <tool>" (C1's lead pull; only a connected card whose API says `can_pull`, today Zoho): collapsed by default, ONE switch, one small tick for the last 30 days, the last read in one line, and ALWAYS the sentence
 * that these people arrive without permission to contact (the shop decides in Leads). The switch changes at the API (the second factor, said in plain words if it is missing); a closed word explains a failed read.
 */
function PullSwitch({ card, conn, words, busy, actions, run, setConn }: { card: Card; conn: Connection; words: Words; busy: boolean; actions: ConnectorActions; run: <T>(go: () => Promise<Ok<T>>, done: (r: { ok: true } & T) => void) => Promise<void>; setConn: (c: Connection) => void }) {
  const t = makeT(words);
  const tool = SHORT[card.type] ?? card.label;
  const pull = conn.pull;
  const on = pull?.on === true;
  const [back, setBack] = React.useState(false);
  const problem = pull?.lastError ?? null;
  const line = problem
    ? t(problem === "auth" ? "crm.pull.err.auth" : problem === "rate_limited" ? "crm.pull.err.rate" : "crm.pull.err.other", { tool })
    : pull?.lastAt
      ? t("crm.pull.last", { when: when(pull.lastAt), n: pull.received })
      : t("crm.pull.never");
  return (
    <details data-part="connector-pull" data-on={on ? "1" : "0"} className="border-t border-line pt-1">
      <summary className="min-h-11 cursor-pointer py-2.5 text-[15px] font-semibold text-ink">
        {t("crm.pull.title", { tool })} · <span className="text-muted">{on ? t("crm.pull.on") : t("crm.pull.off")}</span>
      </summary>
      <div className="mt-1 flex flex-col gap-2">
        <label className="flex min-h-11 items-center gap-2 text-[15px] text-ink">
          <input
            type="checkbox"
            role="switch"
            checked={on}
            disabled={busy}
            onChange={(e) => void run(() => actions.pull(card.type, e.target.checked, e.target.checked && back ? 30 : undefined), (r) => setConn(r.connection))}
            className="size-5"
          />
          {t("crm.pull.title", { tool })}
        </label>
        {!on ? (
          <label className="flex min-h-11 items-center gap-2 text-[15px] text-ink">
            <input type="checkbox" checked={back} disabled={busy} onChange={(e) => setBack(e.target.checked)} className="size-5" />
            {t("crm.pull.back")}
          </label>
        ) : null}
        <p className="m-0 text-[15px] text-ink">{t("crm.pull.note")}</p>
        {on ? <p className="m-0 text-sm text-muted" data-part="pull-last">{line}</p> : null}
      </div>
    </details>
  );
}

function ScriptBox({ script, words }: { script: string; words: Words }) {
  const t = makeT(words);
  const [copied, setCopied] = React.useState(false);
  return (
    <div data-part="connector-script">
      <label htmlFor="crm-script" className={fieldLabel}>
        {t("crm.script.title")}
      </label>
      <textarea id="crm-script" readOnly lang="en" spellCheck={false} rows={8} value={script} className="min-h-12 w-full rounded-lg border border-edge bg-surface px-3 py-2 font-mono text-[13px] text-ink" />
      <button type="button" className={`${btnQuiet} mt-2`} onClick={async () => setCopied(await copyToClipboard(script))}>
        {copied ? t("crm.script.copied") : t("crm.script.copy")}
      </button>
    </div>
  );
}

function ConnectForm({ card, conn, words, busy, onSave }: { card: Card; conn: Connection | null; words: Words; busy: boolean; onSave: (v: { credentials: Record<string, string>; settings: Record<string, string>; mapping?: Record<string, string> }) => void }) {
  const t = makeT(words);
  const [creds, setCreds] = React.useState<Record<string, string>>({});
  const [sets, setSets] = React.useState<Record<string, string>>(conn?.config ?? {});
  const valid = card.credentials.every((c) => (creds[c.key] ?? "").trim().length > 0) && card.settings.every((s) => (sets[s.key] ?? "").trim().length > 0);
  return (
    <form
      className="flex flex-col gap-3"
      autoComplete="off"
      onSubmit={(e) => {
        e.preventDefault();
        if (!valid) return;
        onSave({ credentials: creds, settings: sets, ...(conn ? { mapping: conn.mapping } : {}) });
        setCreds({});   // a key is never kept after it is sent
      }}
    >
      {conn ? <p className="m-0 text-[14px] text-muted">{t("crm.keys.saved")}</p> : <p className="m-0 text-[14px] text-muted">{t("crm.keys.note")}</p>}
      {card.settings.map((s) => (
        <div key={s.key} className="flex flex-col">
          <label htmlFor={`${card.type}-${s.key}`} lang="en" className={fieldLabel}>
            {s.label}
          </label>
          <input id={`${card.type}-${s.key}`} lang="en" autoComplete="off" spellCheck={false} maxLength={200} placeholder={s.example} value={sets[s.key] ?? ""} onChange={(e) => setSets((c) => ({ ...c, [s.key]: e.target.value }))} className={fieldInput} />
          {s.help ? (
            <span lang="en" className="mt-1 text-[14px] text-muted">
              {s.help}
            </span>
          ) : null}
        </div>
      ))}
      {card.credentials.map((c) => (
        <div key={c.key} className="flex flex-col">
          <label htmlFor={`${card.type}-${c.key}`} lang="en" className={fieldLabel}>
            {c.label}
          </label>
          <input id={`${card.type}-${c.key}`} type="password" lang="en" autoComplete="off" spellCheck={false} maxLength={600} placeholder={conn ? "••••••••" : c.example} value={creds[c.key] ?? ""} onChange={(e) => setCreds((v) => ({ ...v, [c.key]: e.target.value }))} className={fieldInput} />
          {c.help ? (
            <span lang="en" className="mt-1 text-[14px] text-muted">
              {c.help}
            </span>
          ) : null}
        </div>
      ))}
      <div>
        <button type="submit" disabled={busy || !valid} className={btnMain}>
          {conn ? t("crm.save.key") : t("crm.save.connect")}
        </button>
      </div>
    </form>
  );
}

function EventsForm({ words, events, conn, busy, onSave }: { words: Words; events: readonly string[]; conn: Connection; busy: boolean; onSave: (events: string[]) => void }) {
  const t = makeT(words);
  const [picked, setPicked] = React.useState<readonly string[]>(conn.events);
  const changed = picked.length > 0 && (picked.length !== conn.events.length || picked.some((e) => !conn.events.includes(e)));
  return (
    <fieldset className="m-0 flex flex-col gap-1 border-0 p-0" data-part="connector-events">
      <legend className={fieldLabel}>{t("crm.events")}</legend>
      {events.map((e) => (
        <label key={e} className="flex min-h-11 items-center gap-3 py-1 text-[15px] text-ink">
          <input type="checkbox" className="size-5" checked={picked.includes(e)} onChange={(x) => setPicked((c) => (x.target.checked ? [...c, e] : c.filter((v) => v !== e)))} />
          <span>{t(`crm.ev.${e}` as "crm.ev.call.completed")}</span>
        </label>
      ))}
      <div>
        <button type="button" disabled={busy || !changed} className={btnQuiet} onClick={() => onSave([...picked])}>
          {t("crm.save.events")}
        </button>
      </div>
    </fieldset>
  );
}

/** The field table: a row for each of our fields and where it goes in the other tool (a pick from that tool's fields, "Put in the note", "Don't send", or another field's name typed in). */
function MappingTable({ card, conn, words, busy, onSave }: { card: Card; conn: Connection; words: Words; busy: boolean; onSave: (m: Record<string, string>) => void }) {
  const t = makeT(words);
  const [map, setMap] = React.useState<Record<string, string>>(() => ({ ...card.defaultMapping, ...conn.mapping }));
  const known = new Set(card.targets.map((x) => x.field));
  const selectValue = (v: string): string => (v === "" || v === card.noteValue || known.has(v) ? v : OTHER);
  const [typing, setTyping] = React.useState<Record<string, boolean>>({});
  const changed = JSON.stringify(map) !== JSON.stringify({ ...card.defaultMapping, ...conn.mapping });
  return (
    <div data-part="connector-mapping">
      <h3 className="m-0 text-[15px] font-semibold text-ink">{t("crm.map.title")}</h3>
      <div className="mt-2 overflow-x-auto">
        <table className="w-full border-collapse text-left text-[15px]">
          <thead>
            <tr>
              <th scope="col" className="border-b border-line px-2 py-2 text-[14px] font-semibold text-muted">
                {t("crm.map.ours")}
              </th>
              <th scope="col" className="border-b border-line px-2 py-2 text-[14px] font-semibold text-muted">
                {t("crm.map.theirs")}
              </th>
            </tr>
          </thead>
          <tbody>
            {card.ourFields.map((f) => {
              const value = map[f.key] ?? "";
              const other = typing[f.key] === true || selectValue(value) === OTHER;
              const id = `${card.type}-map-${f.key}`;
              return (
                <tr key={f.key}>
                  <th scope="row" className="border-b border-line px-2 py-2 align-top text-[15px] font-normal text-ink">
                    <label htmlFor={id}>{t(`crm.field.${f.key}` as "crm.field.name")}</label>
                  </th>
                  <td className="border-b border-line px-2 py-2 align-top">
                    <select
                      id={id}
                      lang="en"
                      className={fieldInput}
                      value={other ? OTHER : selectValue(value)}
                      onChange={(e) => {
                        const v = e.target.value;
                        if (v === OTHER) {
                          setTyping((c) => ({ ...c, [f.key]: true }));
                          setMap((c) => ({ ...c, [f.key]: known.has(value) || value === card.noteValue ? "" : value }));
                        } else {
                          setTyping((c) => ({ ...c, [f.key]: false }));
                          setMap((c) => ({ ...c, [f.key]: v }));
                        }
                      }}
                    >
                      <option value="">{t("crm.map.skip")}</option>
                      {card.usesNotes && f.key !== "name" && f.key !== "phone" && f.key !== "email" ? <option value={card.noteValue}>{t("crm.map.note")}</option> : null}
                      {card.targets.map((x) => (
                        <option key={x.field} value={x.field}>
                          {x.label}
                        </option>
                      ))}
                      <option value={OTHER}>{t("crm.map.other")}</option>
                    </select>
                    {other ? (
                      <input lang="en" aria-label={t("crm.map.other.label")} autoComplete="off" spellCheck={false} maxLength={60} placeholder={t("crm.map.other.label")} value={known.has(value) || value === card.noteValue ? "" : value} onChange={(e) => setMap((c) => ({ ...c, [f.key]: e.target.value }))} className={`${fieldInput} mt-2`} />
                    ) : null}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <button type="button" disabled={busy || !changed} className={`${btnQuiet} mt-3`} onClick={() => onSave(map)}>
        {t("crm.map.save")}
      </button>
    </div>
  );
}

type RunFn = <T>(go: () => Promise<Ok<T>>, done: (r: { ok: true } & T) => void) => Promise<void>;
function Actions({ card, conn, words, busy, actions, run, setConn, setNote }: { card: Card; conn: Connection; words: Words; busy: boolean; actions: ConnectorActions; run: RunFn; setConn: (c: Connection | null) => void; setNote: (s: string | null) => void }) {
  const t = makeT(words);
  const [logOpen, setLogOpen] = React.useState(false);
  const [log, setLog] = React.useState<Deliveries | null>(null);
  const [confirm, setConfirm] = React.useState(false);
  const [tested, setTested] = React.useState<{ ok: boolean; why: string | null } | null>(null);
  const why = (word: string | null): string => (word && (ERROR_WORDS as readonly string[]).includes(word) ? t(`crm.err.${word}` as "crm.err.auth") : t("crm.fail.other"));
  const more = (before: string | null) => run(() => actions.log(card.type, before), (r) => setLog((cur) => (before && cur ? { items: [...cur.items, ...r.log.items], nextBefore: r.log.nextBefore } : r.log)));
  const lastTest = tested ?? (conn.lastTest ? { ok: conn.lastTest.ok, why: conn.lastTest.reason } : null);
  return (
    <div className="flex flex-col gap-3" data-part="connector-actions">
      <div className="flex flex-wrap gap-x-1 gap-y-1">
        <button type="button" disabled={busy} className={btnMain} onClick={() => void run(() => actions.test(card.type), (r) => setTested({ ok: r.result.ok, why: r.result.reason }))}>
          {t("crm.test")}
        </button>
        <button type="button" disabled={busy} className={btnQuiet} onClick={() => void run(() => actions.change(card.type, { active: !conn.active }), (r) => setConn(r.connection))}>
          {conn.active ? t("crm.pause") : t("crm.resume")}
        </button>
        <button type="button" className={btnQuiet} onClick={() => { const next = !logOpen; setLogOpen(next); if (next && !log) void more(null); }}>
          {logOpen ? t("crm.log.hide") : t("crm.log")}
        </button>
        {conn.failing ? (
          <button type="button" disabled={busy} className={btnQuiet} onClick={() => void run(() => actions.retry(card.type), (r) => { setNote(t("crm.retry.done", { n: r.requeued })); setLog(null); setLogOpen(false); })}>
            {t("crm.retry")}
          </button>
        ) : null}
        <button type="button" className={btnQuiet} onClick={() => setConfirm(true)}>
          {t("crm.disconnect")}
        </button>
      </div>
      {lastTest ? (
        <p role="status" className="m-0 flex items-start gap-2 text-[15px] text-ink" data-part="connector-test">
          <span aria-hidden="true" className={`mt-2 size-2 shrink-0 rounded-full ${lastTest.ok ? "bg-green-text" : "bg-brand"}`} />
          <span>{lastTest.ok ? t("crm.test.ok", { tool: card.label }) : t("crm.test.bad", { why: why(lastTest.why) })}</span>
        </p>
      ) : null}
      <p className="m-0 text-[14px] text-muted">{conn.lastDeliveredAt ? t("crm.last", { when: when(conn.lastDeliveredAt) }) : t("crm.log.none")}</p>
      {confirm ? (
        <p className="m-0 flex flex-wrap items-center gap-3 text-[15px] text-muted">
          {t("crm.disconnect.t", { tool: card.label })}
          <button type="button" disabled={busy} className={btnMain} onClick={() => void run(() => actions.disconnect(card.type), () => { setConfirm(false); setConn(null); setTested(null); setLog(null); setLogOpen(false); })}>
            {t("crm.disconnect.yes")}
          </button>
          <button type="button" className={btnQuiet} onClick={() => setConfirm(false)}>
            {t("crm.cancel")}
          </button>
        </p>
      ) : null}
      {logOpen ? (
        <div data-part="connector-log">
          {log && log.items.length === 0 ? <p className="m-0 text-[15px] text-muted">{t("crm.log.none")}</p> : null}
          <ul className="m-0 flex list-none flex-col p-0">
            {(log?.items ?? []).map((d) => (
              <li key={d.id} className="flex flex-wrap items-baseline justify-between gap-x-3 border-t border-line py-2 text-[14px]">
                <span lang="en" className="font-mono text-ink">
                  {d.event}
                </span>
                <span className="text-muted">
                  {t(`crm.st.${d.status}` as "crm.st.pending")}
                  {d.result && d.status === "delivered" ? ` · ${t(`crm.res.${d.result}` as "crm.res.created")}` : ""} · {t("crm.log.tries", { n: d.attempts })}
                  {d.code ? ` · ${d.code}` : ""}
                  {d.error ? ` · ${t(`crm.err.${d.error}` as "crm.err.auth")}` : ""} · {when(d.createdAt)}
                </span>
              </li>
            ))}
          </ul>
          {log?.nextBefore ? (
            <button type="button" disabled={busy} className={btnQuiet} onClick={() => void more(log.nextBefore)}>
              {t("crm.log.more")}
            </button>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
