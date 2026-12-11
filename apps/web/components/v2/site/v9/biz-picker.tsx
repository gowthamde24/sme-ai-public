"use client";

import { BookOpen, BriefcaseBusiness, CalendarCheck, Car, Clock3, GraduationCap, House, IndianRupee, LayoutGrid, ListChecks, MapPin, Package, PhoneOutgoing, Scissors, ShieldCheck, Stethoscope, Store, Utensils, UtensilsCrossed, UserCheck, type LucideIcon } from "lucide-react";
import { useState } from "react";

import { BIZ_EVENT } from "./events";
import { useSample } from "./use-sample";

const TILE: Record<string, LucideIcon> = { store: Store, stethoscope: Stethoscope, cap: GraduationCap, house: House, food: UtensilsCrossed, scissors: Scissors, car: Car, shield: ShieldCheck, grid: LayoutGrid };
const THING: Record<string, LucideIcon> = { price: IndianRupee, hours: Clock3, visit: MapPin, appt: CalendarCheck, batch: BookOpen, demo: GraduationCap, site: House, table: Utensils, time: Clock3, drive: Car, back: PhoneOutgoing, today: ListChecks, who: UserCheck, sells: Package };

export type BizTile = {
  key: string;
  label: string;
  icon: string;
  type: string;
  /** the sample of this kind in the page's language, when there is one to play */
  id: string | null;
  things: readonly { key: string; text: string }[];
  lines: readonly { who: "a" | "c"; text: string }[];
};

/**
 * "What does your business do?" (owner, 11 Dec 2026): every kind as an icon tile, all visible, and one panel that changes in place: a small phone with a few lines of the approved sample call for that business, three
 * things the assistant does for it, and that call to hear. One tile is chosen to start with, so the panel is never empty.
 */
export function BizPicker({ tiles, lineLang, words }: { tiles: readonly BizTile[]; /** the language of the example lines */ lineLang: string; words: { group: string; hear: string; stop: string; fail: string; sample: string; assistant: string; caller: string } }) {
  const [on, setOn] = useState(tiles[0].key);
  const tile = tiles.find((x) => x.key === on) ?? tiles[0];
  const { state, toggle, stop } = useSample();
  const mine = tile.id !== null && state.id === tile.id ? state.mode : "idle";
  const playing = mine === "playing" || mine === "loading";
  return (
    <div className="biz9">
      <div className="biz9-tiles" role="radiogroup" aria-label={words.group}>
        {tiles.map((x, i) => {
          const Icon = TILE[x.icon] ?? BriefcaseBusiness;
          return (
            <button
              key={x.key}
              type="button"
              role="radio"
              aria-checked={x.key === on}
              tabIndex={x.key === on ? 0 : -1}
              data-tile={x.key}
              className="biz9-tile"
              onClick={() => {
                if (x.key !== on) stop();
                setOn(x.key);
                window.dispatchEvent(new CustomEvent(BIZ_EVENT, { detail: x.type }));
              }}
              onKeyDown={(e) => {
                const step = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0;
                if (!step) return;
                e.preventDefault();
                const next = (e.currentTarget.parentElement as HTMLElement).children[(i + step + tiles.length) % tiles.length] as HTMLButtonElement;
                next.focus();
                next.click();
              }}
            >
              <Icon width="24" height="24" aria-hidden="true" />
              <span>{x.label}</span>
            </button>
          );
        })}
      </div>
      <div className="biz9-panel" data-part="biz-panel" data-for={tile.key}>
        <div className="mini-phone biz9-phone">
          <p className="biz9-sample">{words.sample}</p>
          <ol lang={lineLang}>
            {tile.lines.map((l, i) => (
              <li key={`${tile.key}-${i}`} data-who={l.who}>
                <span className="sr-only">{l.who === "a" ? words.assistant : words.caller}: </span>
                {l.text}
              </li>
            ))}
          </ol>
        </div>
        <div className="biz9-side">
          <ul className="biz9-things">
            {tile.things.map((x) => {
              const Icon = THING[x.key] ?? ListChecks;
              return (
                <li key={x.key}>
                  <Icon width="20" height="20" aria-hidden="true" />
                  <span>{x.text}</span>
                </li>
              );
            })}
          </ul>
          {tile.id !== null ? (
            <button type="button" className="biz9-hear" aria-pressed={playing} aria-busy={mine === "loading" || undefined} onClick={() => toggle(tile.id as string)}>
              <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
                {playing ? <><rect x="6" y="5" width="4" height="14" rx="1" fill="currentColor" /><rect x="14" y="5" width="4" height="14" rx="1" fill="currentColor" /></> : <path d="M8 5.5v13a1 1 0 0 0 1.5.9l10.5-6.5a1 1 0 0 0 0-1.8L9.5 4.6A1 1 0 0 0 8 5.5z" fill="currentColor" />}
              </svg>
              {playing ? words.stop : words.hear}
            </button>
          ) : null}
          {mine === "failed" ? <p className="call9-note" role="status">{words.fail}</p> : null}
        </div>
      </div>
    </div>
  );
}
