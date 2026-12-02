"use client";

import { useRouter } from "next/navigation";
import * as React from "react";

import type { LimitsOut } from "@/lib/api/limits";
import { hourWords, minuteWords } from "@/lib/limits/model";
import { tighter } from "@/lib/limits/put";

import { alertBox, btnMain, btnQuiet, fieldHelp, fieldInput, fieldLabel, okBox } from "../ui";
import { makeT, type Words } from "../words";

type Result = { ok: true } | { ok: false; error: string; field?: string };
export type PutLimits = (body: Record<string, unknown>) => Promise<Result>;
const DAY_WORD = ["sun", "mon", "tue", "wed", "thu", "fri", "sat", "sun"] as const;

/**
 * Settings > Limits: make a limit TIGHTER (owner, 2 Dec 2026; C1's `PUT /limits`, docs/contracts/activity-limits.md). Only the Owner; only the tighter direction (a switch can only go off, a number only down, hours only shorter, a quiet time only
 * longer), so every choice offered is already tighter than what is in force and the API checks it again (`would_loosen`). Nothing here allows more: that stays in the settings page that holds the limit (with its second factor). All or nothing:
 * each control sends ONE change. A locked kind (quotes, price changes, payments, deleting data, a sensitive message) has no control at all: it always asks the Owner. After a save the page is read again; a failure that may have saved it says so.
 */
export function LimitsControls({ words, limits, isOwner, put }: { words: Words; limits: LimitsOut; isOwner: boolean; put: PutLimits }) {
  const t = makeT(words);
  const router = useRouter();
  const [busy, startBusy] = React.useTransition();
  const [said, setSaid] = React.useState<{ id: string; result: Result } | null>(null);
  const [confirmOff, setConfirmOff] = React.useState(false);
  const save = (id: string, body: Record<string, unknown>) => {
    setSaid(null);
    startBusy(async () => {
      const result = await put(body).catch(() => ({ ok: false as const, error: "unconfirmed" }));
      setSaid({ id, result });
      if (result.ok || (!result.ok && result.error === "unconfirmed")) router.refresh();
    });
  };
  const note = (id: string) => {
    if (!said || said.id !== id) return null;
    if (said.result.ok) return <p role="status" className={`${okBox} m-0 !mt-2`} data-part="limit-saved">{t("lim.ctl.saved")}</p>;
    const e = said.result.error;
    const key = `lim.ctl.err.${e}`;
    return (
      <div role="alert" className={`${alertBox} !mt-2`} data-part="limit-error">
        <p className="m-0">{t(t(key) === key ? "lim.ctl.err.invalid" : key)}</p>
        {e === "unconfirmed" ? <button type="button" className={`${btnQuiet} mt-2`} onClick={() => window.location.reload()}>{t("li.reload")}</button> : null}
      </div>
    );
  };

  if (!isOwner) return <p className="m-0 rounded-xl border border-line bg-surface p-4 text-sm text-muted" data-part="limits-owner-only">{t("lim.ctl.owneronly")}</p>;

  const askFirst = limits.kinds.filter((k) => !k.locked && k.mode === "alone" && k.canTighten && k.field);
  const msgCap = limits.caps.find((c) => c.key === "messages_per_customer_per_day" && c.canTighten && c.field);
  const discCap = limits.caps.find((c) => c.key === "call_discount_percent" && c.canTighten && c.field);
  const bigCap = limits.caps.find((c) => c.key === "call_big_order_paise" && c.canTighten && c.field);
  const hoursMsg = limits.messageHours;
  const hoursCall = limits.callHours;
  return (
    <section aria-label={t("lim.ctl.title")} data-part="limits-controls" className="flex flex-col gap-4 rounded-xl border border-line bg-surface p-4 shadow-[var(--v2-shadow)] sm:p-5">
      <div>
        <h2 className="m-0 font-display text-xl font-bold">{t("lim.ctl.title")}</h2>
        <p className={`${fieldHelp} m-0`}>{t("lim.ctl.sub")}</p>
      </div>

      {limits.workspaceOn && limits.platformOn ? (
        <div data-part="ctl-workspace" className="flex flex-col gap-2">
          {confirmOff ? (
            <div role="group" aria-label={t("lim.ctl.ws.off")} className="flex flex-col gap-2 rounded-lg border border-line bg-surface-2 p-3">
              <p className="m-0 text-base">{t("lim.ctl.ws.sure")}</p>
              <div className="flex flex-wrap gap-2">
                <button type="button" className={btnMain} disabled={busy} onClick={() => (setConfirmOff(false), save("ws", { workspace_on: false }))}>{t("lim.ctl.ws.yes")}</button>
                <button type="button" className={btnQuiet} onClick={() => setConfirmOff(false)}>{t("lim.ctl.ws.no")}</button>
              </div>
            </div>
          ) : (
            <div><button type="button" className={btnQuiet} disabled={busy} onClick={() => setConfirmOff(true)}>{t("lim.ctl.ws.off")}</button></div>
          )}
          {note("ws")}
        </div>
      ) : null}

      {askFirst.length > 0 ? (
        <ul className="m-0 flex list-none flex-col gap-3 p-0" data-part="ctl-ask">
          {askFirst.map((k) => (
            <li key={k.kind} data-kind={k.kind} className="flex flex-col gap-1">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-base">{t(`lim.kind.${k.kind}`)}</span>
                <button type="button" className={btnQuiet} disabled={busy} onClick={() => save(k.kind, { [k.field as string]: false })}>{t("lim.ctl.ask")}</button>
              </div>
              {note(k.kind)}
            </li>
          ))}
        </ul>
      ) : null}

      {msgCap ? (
        <NumberControl id="msg" label={t("lim.ctl.msg")} help={t("lim.ctl.msg.help")} options={msgCap.value === null ? Array.from({ length: 20 }, (_, i) => i + 1) : tighter.messageDaily(msgCap.value)} none={t("lim.ctl.nolower")} pick={t("lim.ctl.pick")} button={t("lim.ctl.lower")} busy={busy} onSave={(n) => save("msg", { message_daily_limit: n })} note={note("msg")} />
      ) : null}
      {discCap ? (
        <NumberControl id="disc" label={t("lim.ctl.disc")} help={t("lim.ctl.disc.help")} options={discCap.value === null ? Array.from({ length: 51 }, (_, i) => i) : tighter.discount(discCap.value)} unit="%" none={t("lim.ctl.nolower")} pick={t("lim.ctl.pick")} button={t("lim.ctl.lower")} busy={busy} onSave={(n) => save("disc", { call_discount_percent: n })} note={note("disc")} />
      ) : null}
      {bigCap ? <BigOrder label={t("lim.ctl.big")} help={t("lim.ctl.big.help")} current={bigCap.value} t={t} busy={busy} onSave={(paise) => save("big", { call_big_order_paise: paise })} note={note("big")} /> : null}

      {hoursMsg ? (
        <QuietHours t={t} start={hoursMsg.start} end={hoursMsg.end} busy={busy} onSave={(s, e) => save("quiet", { message_quiet_hours: { start_hour: s, end_hour: e } })} note={note("quiet")} />
      ) : null}
      {hoursCall ? (
        hoursCall.canTighten ? (
          <CallHoursControl t={t} days={hoursCall.days} from={hoursCall.from} to={hoursCall.to} busy={busy} onSave={(days, from, to) => save("calls", { call_hours: { days, from_minute: from, to_minute: to } })} note={note("calls")} />
        ) : hoursCall.source === "call_settings" ? (
          <p className="m-0 text-sm text-muted" data-part="ctl-hours-elsewhere">{t("lim.ctl.err.limits_elsewhere")}</p>
        ) : null
      ) : null}
      {!limits.assistantSaved ? <p className="m-0 text-sm text-muted">{t("lim.notsaved")}</p> : null}
      <p className="m-0 text-sm text-muted" data-part="ctl-never">{t("lim.ctl.never")}</p>
    </section>
  );
}

function NumberControl({ id, label, help, options, unit = "", none, pick, button, busy, onSave, note }: { id: string; label: string; help: string; options: number[]; unit?: string; none: string; pick: string; button: string; busy: boolean; onSave: (n: number) => void; note: React.ReactNode }) {
  const [v, setV] = React.useState<string>("");
  if (options.length === 0) return <p className="m-0 text-sm text-muted" data-control={id}>{label}: {none}</p>;
  return (
    <div className="flex flex-col gap-1.5" data-control={id}>
      <label htmlFor={`lim-${id}`} className={fieldLabel}>{label}</label>
      <div className="flex flex-wrap items-center gap-2">
        <select id={`lim-${id}`} className={`${fieldInput} !w-auto min-w-28`} value={v} disabled={busy} onChange={(e) => setV(e.target.value)}>
          <option value="">{pick}</option>
          {options.map((o) => (
            <option key={o} value={o}>{o}{unit}</option>
          ))}
        </select>
        <button type="button" className={btnQuiet} disabled={busy || v === ""} onClick={() => onSave(Number(v))}>{button}</button>
      </div>
      <p className={`${fieldHelp} m-0`}>{help}</p>
      {note}
    </div>
  );
}

function BigOrder({ label, help, current, t, busy, onSave, note }: { label: string; help: string; current: number | null; t: (k: string, v?: Record<string, string | number>) => string; busy: boolean; onSave: (paise: number) => void; note: React.ReactNode }) {
  const [v, setV] = React.useState("");
  const rupees = v.trim() === "" ? null : /^\d{1,9}$/.test(v.trim()) ? Number(v.trim()) : NaN;
  const above = rupees !== null && !Number.isNaN(rupees) && current !== null && rupees * 100 > current;
  const bad = rupees !== null && Number.isNaN(rupees);
  return (
    <div className="flex flex-col gap-1.5" data-control="big">
      <label htmlFor="lim-big" className={fieldLabel}>{label}</label>
      <div className="flex flex-wrap items-center gap-2">
        <input id="lim-big" inputMode="numeric" className={`${fieldInput} !w-40`} value={v} disabled={busy} placeholder={current === null ? t("lim.ctl.big.none") : String(Math.floor(current / 100))} onChange={(e) => setV(e.target.value)} aria-invalid={bad || above} />
        <button type="button" className={btnQuiet} disabled={busy || rupees === null || bad || above} onClick={() => rupees !== null && onSave(rupees * 100)}>{t("lim.ctl.big.set")}</button>
      </div>
      <p className={`${fieldHelp} m-0`}>{bad ? t("lim.ctl.big.bad") : above ? t("lim.ctl.big.above") : help}</p>
      {note}
    </div>
  );
}

function QuietHours({ t, start, end, busy, onSave, note }: { t: (k: string, v?: Record<string, string | number>) => string; start: number; end: number; busy: boolean; onSave: (s: number, e: number) => void; note: React.ReactNode }) {
  const [s, setS] = React.useState(String(start));
  const [e, setE] = React.useState(String(end));
  const starts = tighter.quietStart(start);
  const ends = tighter.quietEnd(end);
  if (starts.length <= 1 && ends.length <= 1) return <p className="m-0 text-sm text-muted" data-control="quiet">{t("lim.ctl.quiet")}: {t("lim.ctl.nolower")}</p>;
  const changed = Number(s) !== start || Number(e) !== end;
  return (
    <div className="flex flex-col gap-1.5" data-control="quiet">
      <p className={`${fieldLabel} !mb-0`}>{t("lim.ctl.quiet")}</p>
      <div className="flex flex-wrap items-center gap-2">
        <label className="flex items-center gap-2 text-sm">{t("lim.ctl.quiet.from")}
          <select className={`${fieldInput} !w-auto`} value={s} disabled={busy} onChange={(x) => setS(x.target.value)}>
            {starts.map((h) => (<option key={h} value={h}>{hourWords(h)}</option>))}
          </select>
        </label>
        <label className="flex items-center gap-2 text-sm">{t("lim.ctl.quiet.to")}
          <select className={`${fieldInput} !w-auto`} value={e} disabled={busy} onChange={(x) => setE(x.target.value)}>
            {ends.map((h) => (<option key={h} value={h}>{hourWords(h)}</option>))}
          </select>
        </label>
        <button type="button" className={btnQuiet} disabled={busy || !changed} onClick={() => onSave(Number(s), Number(e))}>{t("lim.ctl.quiet.go")}</button>
      </div>
      <p className={`${fieldHelp} m-0`}>{t("lim.ctl.quiet.help")}</p>
      {note}
    </div>
  );
}

function CallHoursControl({ t, days, from, to, busy, onSave, note }: { t: (k: string, v?: Record<string, string | number>) => string; days: number[]; from: number; to: number; busy: boolean; onSave: (days: number[], from: number, to: number) => void; note: React.ReactNode }) {
  const current = [...new Set(days)].sort((a, b) => a - b);
  const [on, setOn] = React.useState<number[]>(current);
  const [f, setF] = React.useState(String(from));
  const [e, setE] = React.useState(String(to));
  const fromOpts = tighter.callFrom(from, Number(e));
  const toOpts = tighter.callTo(Number(f), to);
  const changed = on.length !== current.length || Number(f) !== from || Number(e) !== to;
  return (
    <div className="flex flex-col gap-1.5" data-control="calls">
      <p className={`${fieldLabel} !mb-0`}>{t("lim.ctl.calls")}</p>
      <div className="flex flex-wrap gap-2" role="group" aria-label={t("lim.ctl.calls.days")}>
        {current.map((d) => (
          <label key={d} className="flex min-h-11 items-center gap-1.5 rounded-md border border-edge px-3 text-sm">
            <input type="checkbox" className="size-4 accent-brand-text" checked={on.includes(d)} disabled={busy} onChange={(x) => setOn((o) => (x.target.checked ? [...o, d].sort((a, b) => a - b) : o.filter((y) => y !== d)))} />
            {t(`lim.day.${DAY_WORD[d] ?? "sun"}`)}
          </label>
        ))}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <label className="flex items-center gap-2 text-sm">{t("lim.ctl.calls.from")}
          <select className={`${fieldInput} !w-auto`} value={f} disabled={busy} onChange={(x) => setF(x.target.value)}>
            {[...new Set([from, ...fromOpts])].sort((a, b) => a - b).map((m) => (<option key={m} value={m}>{minuteWords(m)}</option>))}
          </select>
        </label>
        <label className="flex items-center gap-2 text-sm">{t("lim.ctl.calls.to")}
          <select className={`${fieldInput} !w-auto`} value={e} disabled={busy} onChange={(x) => setE(x.target.value)}>
            {[...new Set([to, ...toOpts])].sort((a, b) => a - b).map((m) => (<option key={m} value={m}>{minuteWords(m)}</option>))}
          </select>
        </label>
        <button type="button" className={btnQuiet} disabled={busy || !changed || on.length === 0} onClick={() => onSave(on, Number(f), Number(e))}>{t("lim.ctl.calls.go")}</button>
      </div>
      <p className={`${fieldHelp} m-0`}>{t("lim.ctl.calls.help")}</p>
      {note}
    </div>
  );
}
