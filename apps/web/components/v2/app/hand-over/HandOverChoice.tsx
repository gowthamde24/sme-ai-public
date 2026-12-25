"use client";

import * as React from "react";

import type { HandOver, HandOverInput } from "@/lib/api/hand-over";

import { weekdayWord } from "../date-words";
import { alertBox, btnMain, btnQuiet, fieldHelp, fieldInput, fieldLabel, okBox } from "../ui";
import { makeT, type Words } from "../words";

export type SaveHandOver = (input: HandOverInput) => Promise<{ ok: true; setting: HandOver } | { ok: false; error: string }>;

const clock = (m: number): string => `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
/** Every half hour; a time saved elsewhere that is not one of them stays in the list. */
const times = (from: number, to: number, now: number): number[] => [...new Set([...Array.from({ length: (to - from) / 30 + 1 }, (_, i) => from + i * 30), now])].sort((a, b) => a - b);
/** An Indian mobile as people write it: ten digits, or with 0, 91 or +91 before them. The API checks again. */
export const isMobile = (raw: string): boolean => /^(?:\+?91|0)?[6-9]\d{9}$/.test(raw.replace(/[\s()-]/g, ""));
/** The number as it will be called, easy to compare: "+91 90000 00011". Empty for anything else. */
const shown = (raw: string): string => (isMobile(raw) ? raw.replace(/\D/g, "").slice(-10).replace(/^(\d{5})(\d{5})$/, "+91 $1 $2") : "");

/**
 * "When a caller asks for a person": somebody calls back (the usual), or the assistant tries to connect the caller to the owner's own phone on the chosen days and hours. It says what is not known: whether somebody picked up, so the
 * call-back to-do is kept every time. Only the Owner saves; the others read it. ONE Save; a new number is shown once more before it is saved: a wrong digit would send customers to a stranger.
 */
export function HandOverChoice({ words, lang, initial, canEdit, save }: { words: Words; lang: string; initial: HandOver; canEdit: boolean; save: SaveHandOver }) {
  const t = makeT(words);
  const [on, setOn] = React.useState(initial.enabled);
  const [phone, setPhone] = React.useState(initial.phone ?? "");
  const [days, setDays] = React.useState<readonly number[]>(initial.days);
  const [from, setFrom] = React.useState(initial.from);
  const [to, setTo] = React.useState(initial.to);
  const [busy, startBusy] = React.useTransition();
  /** the number in force ("" = callers are called back): another one is asked about first */
  const [inForce, setInForce] = React.useState(initial.enabled ? shown(initial.phone ?? "") : "");
  const [asking, setAsking] = React.useState(false);
  const yes = React.useRef<HTMLButtonElement>(null);
  const box = React.useRef<HTMLInputElement>(null);
  React.useEffect(() => {
    if (asking) yes.current?.focus();
  }, [asking]);
  const [said, setSaid] = React.useState<{ ok: true; on: boolean } | { ok: false; error: string } | null>(null);
  const change = <T,>(set: (v: T) => void) => (v: T) => (set(v), setSaid(null), setAsking(false));
  const problem = !on ? null : !isMobile(phone) ? "phone" : days.length === 0 ? "days" : from >= to ? "hours" : null;
  const send = (sure: boolean) => {
    if (busy) return;
    if (problem) return setSaid({ ok: false, error: problem });
    setSaid(null);
    if (on && !sure && shown(phone) !== inForce) return setAsking(true);
    setAsking(false);
    startBusy(async () => {
      // turned off with something unfinished in the boxes: the choice is saved, the unfinished parts are not
      const input = { enabled: on, phone: isMobile(phone) ? phone : null, days: days.length ? [...days] : initial.days, from: from < to ? from : initial.from, to: from < to ? to : initial.to };
      const out = await save(input).catch(() => ({ ok: false as const, error: "unconfirmed" }));
      if (out.ok) {
        setPhone(out.setting.phone ?? "");
        setInForce(out.setting.enabled ? shown(out.setting.phone ?? "") : "");
        setSaid({ ok: true, on: out.setting.enabled });
      } else setSaid(out);
    });
  };
  const locked = !canEdit || busy;
  return (
    <fieldset data-part="hand-over" className="m-0 flex min-w-0 flex-col gap-4 border-0 p-0" disabled={!canEdit}>
      <legend className="mb-1 p-0 text-[16px] font-semibold text-ink">{t("sg.ho.title")}</legend>
      <div role="radiogroup" aria-label={t("sg.ho.title")} className="flex flex-col gap-2">
        {([false, true] as const).map((v) => (
          <label key={String(v)} className={`flex cursor-pointer items-start gap-3 rounded-lg border p-3 ${on === v ? "border-ink bg-surface-2" : "border-line bg-surface"}`}>
            <input type="radio" name="hand-over" checked={on === v} onChange={() => change(setOn)(v)} className="mt-1 size-4 shrink-0" disabled={locked} />
            <span className="min-w-0">
              <span className="block text-[16px] font-semibold text-ink">{t(v ? "sg.ho.connect" : "sg.ho.back")}</span>
              <span className="block text-sm text-muted">{t(v ? "sg.ho.connect.d" : "sg.ho.back.d")}</span>
            </span>
          </label>
        ))}
      </div>
      {on ? (
        <div data-part="hand-over-details" className="flex flex-col gap-4">
          <div>
            <label htmlFor="ho-phone" className={fieldLabel}>{t("sg.ho.phone")}</label>
            <input ref={box} id="ho-phone" type="tel" inputMode="tel" autoComplete="tel" maxLength={20} value={phone} disabled={locked} onChange={(e) => change(setPhone)(e.target.value)} className={fieldInput} aria-describedby="ho-phone-help" />
            <p id="ho-phone-help" className={fieldHelp}>{t("sg.ho.phone.help")}</p>
          </div>
          <div role="group" aria-labelledby="ho-days">
            <p id="ho-days" className={fieldLabel}>{t("sg.ho.days")}</p>
            <div className="flex flex-wrap gap-2">
              {[1, 2, 3, 4, 5, 6, 7].map((d) => (
                <label key={d} className={`inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-lg border px-3 text-base ${days.includes(d) ? "border-ink bg-surface-2 font-semibold" : "border-line bg-surface"}`}>
                  <input type="checkbox" checked={days.includes(d)} disabled={locked} onChange={() => change(setDays)(days.includes(d) ? days.filter((x) => x !== d) : [...days, d].sort((a, b) => a - b))} className="size-4 shrink-0" />
                  {weekdayWord(lang, d - 1)}
                </label>
              ))}
            </div>
          </div>
          <div className="grid max-w-md grid-cols-2 gap-3">
            {([["ho-from", "sg.ho.from", from, setFrom, 0, 1410], ["ho-to", "sg.ho.to", to, setTo, 30, 1440]] as const).map(([id, key, value, set, least, most]) => (
              <div key={id}>
                <label htmlFor={id} className={fieldLabel}>{t(key)}</label>
                <select id={id} value={value} disabled={locked} onChange={(e) => change(set)(Number(e.target.value))} className={`${fieldInput} tabular-nums`}>
                  {times(least, most, value).map((m) => (
                    <option key={m} value={m}>{clock(m)}</option>
                  ))}
                </select>
              </div>
            ))}
          </div>
          <p data-part="hand-over-honest" className={`${fieldHelp} m-0`}>{t("sg.ho.honest")}</p>
        </div>
      ) : null}
      {canEdit && asking ? (
        <div role="group" aria-labelledby="ho-check" data-part="hand-over-check" className="flex flex-col gap-3 rounded-lg border border-ink bg-surface-2 p-4">
          <p id="ho-check" className="m-0 text-base text-ink">
            {t("sg.ho.check")} <strong className="block whitespace-nowrap text-xl tabular-nums">{shown(phone)}</strong>
          </p>
          <div className="flex flex-wrap gap-3">
            <button ref={yes} type="button" onClick={() => send(true)} className={btnMain}>{t("sg.ho.check.yes")}</button>
            <button type="button" onClick={() => (setAsking(false), box.current?.focus())} className={btnQuiet}>{t("sg.ho.check.no")}</button>
          </div>
        </div>
      ) : canEdit ? (
        <div>
          <button type="button" data-part="hand-over-save" disabled={busy} onClick={() => send(false)} className={btnMain}>{t(busy ? "sg.a.saving" : "sg.a.save")}</button>
        </div>
      ) : (
        <p className={`${fieldHelp} m-0`}>{t("sg.a.owneronly")}</p>
      )}
      {said?.ok ? <p role="status" className={`${okBox} m-0`}>{t(said.on ? "sg.ho.saved.on" : "sg.ho.saved.off")}</p> : null}
      {said && !said.ok ? <p role="alert" className={`${alertBox} m-0`}>{t(words[`sg.ho.err.${said.error}`] ? `sg.ho.err.${said.error}` : words[`sg.a.err.${said.error}`] ? `sg.a.err.${said.error}` : "sg.a.err.unconfirmed")}</p> : null}
    </fieldset>
  );
}
