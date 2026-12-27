"use client";

import Link from "next/link";
import * as React from "react";

import { byVoice, type AnsweredLine, type AnsweredLines, type MoreLines, type Teammate } from "@/lib/employees/copy";
import type { Done, Refusal } from "@/lib/employees/types";

import { AskOn, LostNote } from "../../jobs/AskOn";
import { alertBox, btnMain, fieldInput, fieldLabel } from "../../ui";
import { makeT, type Words } from "../../words";
import { quietButton } from "@/components/v2/quiet-button";

export type LineActions = { answeredBy: (lineId: string, employeeId: string | null) => Promise<Done<AnsweredLines>>; look: () => Promise<Done<AnsweredLines>> };

/**
 * "Who answers which number": every number of the shop with the one who answers it NOW. A change is asked once first, with both names, and holds from the next call. `only` = the new employee's own view: one button on each number, "Let Arjun answer it"
 * (otherwise a choice of everybody who is on). An employee that is off does not answer: the main assistant does, and the row says so. Not the Owner or an Admin: reads only.
 */
export function NumbersList({ first, team, mainName, words, canEdit, actions, only, single, onLines, paused = false, more = null }: { /** the shop paused its assistant: nobody answers now, whoever is chosen */ paused?: boolean; /** the Owner can add a line */ more?: MoreLines; /** the list after a change or a look */ onLines?: (now: AnsweredLines) => void; first: AnsweredLines; team: readonly Teammate[]; mainName: string; words: Words; canEdit: boolean; actions: LineActions; only?: { id: string; name: string }; /** ONE number, on its own card (Phone numbers page): no number, no count and no price (the card and the block beside it say them), and "Change" opens the choice */ single?: string }) {
  const t = makeT(words);
  const uid = React.useId();
  const [now, setNow] = React.useState(first);
  const [ask, setAsk] = React.useState<{ line: AnsweredLine; to: string | null } | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<{ line: string; what: Refusal } | null>(null);
  const [done, setDone] = React.useState<{ line: string; text: string } | null>(null);
  const running = React.useRef(false);
  const [choosing, setChoosing] = React.useState(false);
  const rows = React.useRef<Record<string, HTMLLIElement | null>>({});
  const others = team.filter((p) => !p.isDefault);
  const nameOf = (id: string | null): string => (id === null ? mainName : (others.find((p) => p.id === id)?.name ?? t("emp.copy.who.other")));
  const whoOf = (l: AnsweredLine): string | null => (l.employeeId !== null && l.answering ? l.employeeId : null);
  const answers = (l: AnsweredLine): string => nameOf(whoOf(l));
  // a paused shop is silent on every number; a number whose calls are off is silent by itself
  const say = (key: string, l: AnsweredLine, id: string | null, vars: Record<string, string>): string => t(paused ? `${key}.paused` : l.callsOn === false ? `${key}.nocalls` : byVoice(key, (id === null ? team.find((p) => p.isDefault) : others.find((p) => p.id === id))?.gender), vars);

  const close = (line: string) => {
    setAsk(null);
    setChoosing(false);
    rows.current[line]?.focus();
  };
  const change = async (line: AnsweredLine, to: string | null) => {
    if (running.current) return;
    running.current = true;
    close(line.id);
    setBusy(true);
    setError(null);
    setDone(null);
    const out = await actions.answeredBy(line.id, to).catch(() => ({ ok: false as const, error: "unavailable" as const }));
    running.current = false;
    setBusy(false);
    if (!out.ok) return setError({ line: line.id, what: out.error });
    setNow(out.data);
    onLines?.(out.data);
    // what is said is what the API answered, not what was pressed
    const after = out.data.lines.find((l) => l.id === line.id);
    if (after) setDone({ line: line.id, text: say("emp.copy.who.done", after, whoOf(after), { name: answers(after), number: after.display }) });
  };
  const look = async () => {
    setBusy(true);
    const out = await actions.look().catch(() => null);
    setBusy(false);
    if (!out?.ok) return;
    setNow(out.data);
    onLines?.(out.data);
    setError(null);
  };

  return (
    <div className="flex flex-col gap-3" data-part="who-answers">
      <ul className="m-0 flex list-none flex-col divide-y divide-line p-0">
        {(single ? now.lines.filter((l) => l.id === single) : now.lines).map((l) => {
          const off = l.employeeId !== null && !l.answering;
          const asked = ask?.line.id === l.id ? ask : null;
          const mine = only !== undefined && l.employeeId === only.id;
          return (
            <li
              key={l.id}
              ref={(el) => {
                rows.current[l.id] = el;
              }}
              tabIndex={-1}
              data-line={l.id}
              className="flex flex-col gap-2 py-3 outline-none first:pt-0 last:pb-0"
            >
              {single ? null : <p className="m-0 text-base font-semibold text-ink">{l.display}</p>}
              <div className={single ? "flex min-h-11 flex-wrap items-center gap-x-3 gap-y-1" : undefined}>
                <p className={single ? "m-0 min-w-0 text-base font-semibold text-ink" : "m-0 text-[15px] text-muted"} data-part="who-now">
                  {off && !paused && l.callsOn !== false ? say("emp.copy.who.off", l, null, { name: nameOf(l.employeeId), main: mainName }) : say("emp.copy.who.now", l, whoOf(l), { name: answers(l) })}
                </p>
                {single && canEdit && others.length > 0 && !choosing && !asked ? (
                  <button type="button" disabled={busy} data-part="who-change" onClick={() => (setDone(null), setChoosing(true))} className={quietButton}>
                    {t("pick.kyc.type.change")} <span className="sr-only">{t("emp.copy.who.choose.aria", { number: l.display })}</span>
                  </button>
                ) : null}
              </div>
              {!canEdit || asked ? null : only ? (
                mine ? null : (
                  <button type="button" disabled={busy} onClick={() => setAsk({ line: l, to: only.id })} data-part="who-let" className={`${btnMain} self-start max-sm:w-full`}>
                    {t("emp.copy.who.let", { name: only.name, number: l.display })}
                  </button>
                )
              ) : others.length > 0 && (!single || choosing) ? (
                <div>
                  <label htmlFor={`${uid}-${l.id}`} className={fieldLabel}>
                    {t("emp.copy.who.choose")}
                  </label>
                  <select
                    id={`${uid}-${l.id}`}
                    autoFocus={single !== undefined}
                    aria-label={t("emp.copy.who.choose.aria", { number: l.display })}
                    value={l.employeeId ?? ""}
                    disabled={busy}
                    onChange={(e) => {
                      setDone(null);
                      setAsk({ line: l, to: e.target.value === "" ? null : e.target.value });
                    }}
                    className={`${fieldInput} max-w-sm`}
                  >
                    <option value="">{mainName}</option>
                    {l.employeeId !== null && !others.some((p) => p.id === l.employeeId) ? <option value={l.employeeId}>{nameOf(l.employeeId)}</option> : null}
                    {others
                      .filter((p) => p.on || p.id === l.employeeId)
                      .map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name}
                        </option>
                      ))}
                  </select>
                  {single ? (
                    <div className="mt-2">
                      <button type="button" data-part="who-keep" onClick={() => close(l.id)} className={quietButton}>
                        {t("emp.calls.cancel")}
                      </button>
                    </div>
                  ) : null}
                </div>
              ) : null}
              {asked ? <AskOn name={l.display} question={say("emp.copy.who.ask", l, asked.to, { name: nameOf(asked.to), number: l.display, now: answers(l) })} yes={t("emp.copy.who.yes")} no={t("emp.calls.cancel")} onYes={() => void change(l, asked.to)} onNo={() => close(l.id)} /> : null}
              <p role="status" className="m-0 text-[15px] font-semibold text-green-text empty:hidden">
                {done?.line === l.id ? done.text : ""}
              </p>
              {error?.line !== l.id ? null : error.what === "unavailable" ? (
                <LostNote text={t("emp.lost")} look={t("emp.look")} busy={busy} onLook={() => void look()} />
              ) : (
                <p role="alert" className={`${alertBox} m-0`}>
                  {t(`emp.err.${error.what}`)}
                </p>
              )}
            </li>
          );
        })}
      </ul>
      {!single && (now.callsAtOnce === 1 || (now.callsAtOnce > 1 && now.lines.length > 1)) ? (
        <p data-part="who-share" className="m-0 text-[15px] text-ink">
          {now.callsAtOnce === 1 ? t("emp.copy.who.share.one") : t("emp.copy.who.share", { n: now.callsAtOnce })}
        </p>
      ) : null}
      {more && !single && now.callsAtOnce === 1 ? (
        <Link href={more.href} prefetch={false} data-part="who-more" className={`${quietButton} w-fit`}>
          {t("emp.copy.who.more", { price: more.price })}
        </Link>
      ) : null}
    </div>
  );
}
