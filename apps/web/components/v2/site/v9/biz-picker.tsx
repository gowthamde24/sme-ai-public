"use client";

import { BookOpen, BriefcaseBusiness, CalendarCheck, Car, Clock3, GraduationCap, House, IndianRupee, LayoutGrid, ListChecks, MapPin, Package, PhoneOutgoing, Scissors, ShieldCheck, Stethoscope, Store, Utensils, UtensilsCrossed, UserCheck, type LucideIcon } from "lucide-react";
import { useState } from "react";

import { clockOf } from "@/lib/site/landing-samples-types";

import { BIZ_EVENT } from "./events";
import { useSample } from "./use-sample";

const TILE: Record<string, LucideIcon> = { store: Store, stethoscope: Stethoscope, cap: GraduationCap, house: House, food: UtensilsCrossed, scissors: Scissors, car: Car, shield: ShieldCheck, grid: LayoutGrid };
const THING: Record<string, LucideIcon> = { price: IndianRupee, hours: Clock3, visit: MapPin, appt: CalendarCheck, batch: BookOpen, demo: GraduationCap, site: House, table: Utensils, time: Clock3, drive: Car, back: PhoneOutgoing, today: ListChecks, who: UserCheck, sells: Package };
const BARS = 36;

export type BizSound = { code: string; id: string; seconds: number; /** one line on what happens in the call, in its own language */ what: string };
export type BizTile = { key: string; label: string; icon: string; type: string; things: readonly { key: string; text: string }[]; /** this kind's sample call in each language that has one */ sounds: readonly BizSound[] };
export type BizWords = { group: string; play: string; pause: string; fail: string; silent: string; langAria: string };

/**
 * "What does your business do?" (owner, 11 Dec 2026): every kind as an icon tile, all visible, and one panel that changes in place: the kind's name, three things the assistant does for it, and that kind's sample call to
 * hear in any of the four languages. No written conversation (owner: it did not look good). One tile is chosen to start with, so the panel is never empty.
 */
export function BizPicker({ tiles, langs, first, words }: { tiles: readonly BizTile[]; langs: readonly { code: string; name: string }[]; first: string; words: BizWords }) {
  const [on, setOn] = useState(tiles[0].key);
  const [code, setCode] = useState(first);
  const tile = tiles.find((x) => x.key === on) ?? tiles[0];
  const sound = tile.sounds.find((s) => s.code === code) ?? tile.sounds.find((s) => s.code === first) ?? tile.sounds[0];
  const { state, toggle, stop } = useSample();
  const mine = sound && state.id === sound.id ? state.mode : "idle";
  const playing = mine === "playing" || mine === "loading";
  const at = mine === "playing" || mine === "paused" || mine === "loading" ? state.at : 0;
  const filled = sound ? Math.round((Math.min(at, sound.seconds) / sound.seconds) * BARS) : 0;
  const Badge = TILE[tile.icon] ?? BriefcaseBusiness;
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
                // a kind the form's endpoint does not have is shown there by its tile's own name (and stored as "other")
                window.dispatchEvent(new CustomEvent(BIZ_EVENT, { detail: { value: x.type === "other" ? `tile-${x.key}` : x.type, label: x.label } }));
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
        <div className="biz9-head">
          <span className="biz9-badge">
            <Badge width="26" height="26" aria-hidden="true" />
          </span>
          <h3>{tile.label}</h3>
        </div>
        <ul className="biz9-things">
          {tile.things.map((x) => {
            const Icon = THING[x.key] ?? ListChecks;
            return (
              <li key={x.key}>
                <Icon width="22" height="22" aria-hidden="true" />
                <span>{x.text}</span>
              </li>
            );
          })}
        </ul>
        {sound ? (
          <div className="biz9-player" data-part="biz-player">
            <div className="biz9-row">
              <button type="button" className="biz9-play" aria-pressed={playing} aria-busy={mine === "loading" || undefined} aria-label={playing ? words.pause : words.play} onClick={() => toggle(sound.id)}>
                <svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true">
                  {playing ? <><rect x="6" y="5" width="4" height="14" rx="1" fill="currentColor" /><rect x="14" y="5" width="4" height="14" rx="1" fill="currentColor" /></> : <path d="M8 5.5v13a1 1 0 0 0 1.5.9l10.5-6.5a1 1 0 0 0 0-1.8L9.5 4.6A1 1 0 0 0 8 5.5z" fill="currentColor" />}
                </svg>
              </button>
              <div className="biz9-mid">
                <p className="biz9-what" lang={sound.code}>{sound.what}</p>
                <div className="biz9-wave" aria-hidden="true">
                  {Array.from({ length: BARS }, (_, i) => (
                    <i key={i} className={i < filled ? "on" : undefined} />
                  ))}
                </div>
              </div>
              <span className="biz9-time">{clockOf(mine === "playing" || mine === "paused" ? at : sound.seconds)}</span>
            </div>
            <div className="biz9-langs" role="group" aria-label={words.langAria}>
              {langs.filter((l) => tile.sounds.some((s) => s.code === l.code)).map((l) => (
                <button key={l.code} type="button" lang={l.code} aria-pressed={l.code === sound.code} onClick={() => { stop(); setCode(l.code); }}>
                  {l.name}
                </button>
              ))}
            </div>
            {mine === "failed" ? <p className="biz9-note" role="status">{words.fail}</p> : null}
            {playing && state.mayMute ? <p className="biz9-note">{words.silent}</p> : null}
          </div>
        ) : null}
      </div>
    </div>
  );
}
