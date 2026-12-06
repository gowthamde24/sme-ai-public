"use client";

import * as React from "react";

import type { Card, Connection } from "@/lib/api/crm-push";

import { btnQuiet, fieldInput, fieldLabel } from "../ui";
import { makeT, type Words } from "../words";

const OTHER = "__other";

/** The body of the Advanced fold on a connected card: when to send (the events) and which field goes where (the mapping). Its own chunk (ConnectorCard loads it lazily). */
export default function Advanced({ card, conn, words, events, busy, onEvents, onMapping }: { card: Card; conn: Connection; words: Words; events: readonly string[]; busy: boolean; onEvents: (ev: string[]) => void; onMapping: (m: Record<string, string>) => void }) {
  return (
    <>
      <EventsForm words={words} events={events} conn={conn} busy={busy} onSave={onEvents} />
      <MappingTable card={card} conn={conn} words={words} busy={busy} onSave={onMapping} />
    </>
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
        <table className="block w-full border-collapse text-left text-[15px] sm:table">
          <thead className="sr-only sm:table-header-group">
            <tr>
              <th scope="col" className="border-b border-line px-2 py-2 text-[14px] font-semibold text-muted">
                {t("crm.map.ours")}
              </th>
              <th scope="col" className="border-b border-line px-2 py-2 text-[14px] font-semibold text-muted">
                {t("crm.map.theirs")}
              </th>
            </tr>
          </thead>
          <tbody className="block sm:table-row-group">
            {card.ourFields.map((f) => {
              const value = map[f.key] ?? "";
              const other = typing[f.key] === true || selectValue(value) === OTHER;
              const id = `${card.type}-map-${f.key}`;
              return (
                <tr key={f.key} className="block border-b border-line py-1 sm:table-row sm:border-0 sm:py-0">
                  <th scope="row" className="block px-2 pb-0 pt-2 text-left align-top text-[15px] font-normal text-ink sm:table-cell sm:border-b sm:border-line sm:py-2">
                    <label htmlFor={id}>{t(`crm.field.${f.key}` as "crm.field.name")}</label>
                  </th>
                  <td className="block px-2 pb-2 pt-1 align-top sm:table-cell sm:border-b sm:border-line sm:py-2">
                    <select
                      id={id}
                      lang="en"
                      className={`${fieldInput} w-full`}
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
