"use client";

import {
  BookOpen,
  BriefcaseBusiness,
  CalendarCheck,
  Car,
  Clock3,
  GraduationCap,
  House,
  IndianRupee,
  LayoutGrid,
  ListChecks,
  MapPin,
  Package,
  PhoneOutgoing,
  Scissors,
  ShieldCheck,
  Stethoscope,
  Store,
  Utensils,
  UtensilsCrossed,
  UserCheck,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useState, useSyncExternalStore } from "react";

import { announceBiz } from "./events";

const TILE: Record<string, LucideIcon> = {
  store: Store,
  stethoscope: Stethoscope,
  cap: GraduationCap,
  house: House,
  food: UtensilsCrossed,
  scissors: Scissors,
  car: Car,
  shield: ShieldCheck,
  grid: LayoutGrid,
};
const THING: Record<string, LucideIcon> = {
  price: IndianRupee,
  hours: Clock3,
  visit: MapPin,
  appt: CalendarCheck,
  batch: BookOpen,
  demo: GraduationCap,
  site: House,
  table: Utensils,
  time: Clock3,
  drive: Car,
  back: PhoneOutgoing,
  today: ListChecks,
  who: UserCheck,
  sells: Package,
};

export type BizTile = {
  key: string;
  label: string;
  icon: string;
  type: string;
  things: readonly { key: string; text: string }[];
  /** what lands on the owner's Today screen after a call of this kind (the approved sample call's outcome) */ outcome: {
    title: string;
    detail: string;
  };
};
export type BizWords = {
  group: string;
  today: string;
  fresh: string;
  /** null: the page has no sample calls to go to */ hear: string | null;
};

/**
 * "What does your business do?" (owner, 11 Dec 2026): every kind as an icon tile, all visible, and one panel that changes in place: three things the assistant does for that kind, and the row the owner then finds on
 * the Today screen, drawn like the app's own. No sound here: the sample calls are in one place, the section after this one, and the panel links there.
 */
const noSubscribe = () => () => undefined; // the address does not change while the page is open

export function BizPicker({
  tiles,
  words,
}: {
  tiles: readonly BizTile[];
  words: BizWords;
}) {
  // an advert's link can name the business (`?biz=clinic`, owner 12 Dec 2026): that tile is chosen and the sign-up form is told, as a tap would; nothing is stored. Read after hydration (the server has no address).
  const fromLink = useSyncExternalStore(noSubscribe, () => new URLSearchParams(window.location.search).get("biz"), () => null);
  const linked = fromLink ? tiles.find((t) => t.key === fromLink) : undefined;
  const [tapped, setOn] = useState<string | null>(null);
  const on = tapped ?? linked?.key ?? tiles[0].key;
  useEffect(() => {
    if (linked) announceBiz({ value: linked.type === "other" ? `tile-${linked.key}` : linked.type, label: linked.label });
  }, [linked]);
  const tile = tiles.find((x) => x.key === on) ?? tiles[0];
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
                setOn(x.key);
                // a kind the form's endpoint does not have is shown there by its tile's own name (and stored as "other")
                announceBiz({ value: x.type === "other" ? `tile-${x.key}` : x.type, label: x.label });
              }}
              onKeyDown={(e) => {
                const step =
                  e.key === "ArrowRight" || e.key === "ArrowDown"
                    ? 1
                    : e.key === "ArrowLeft" || e.key === "ArrowUp"
                      ? -1
                      : 0;
                if (!step) return;
                e.preventDefault();
                const next = (e.currentTarget.parentElement as HTMLElement)
                  .children[
                  (i + step + tiles.length) % tiles.length
                ] as HTMLButtonElement;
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
      <div
        className="biz9-panel"
        data-part="biz-panel"
        data-for={tile.key}
        aria-live="polite"
      >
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
        <div className="biz9-today" data-part="biz-today">
          <p className="biz9-today-h">{words.today}</p>
          <div className="biz9-row" key={tile.key}>
            <span className="biz9-badge">
              <Badge width="22" height="22" aria-hidden="true" />
            </span>
            <span className="biz9-text">
              <b>{tile.outcome.title}</b>
              <span>{tile.outcome.detail}</span>
            </span>
            <span className="biz9-new">{words.fresh}</span>
          </div>
        </div>
        {words.hear ? (
          <a href="#sample-calls" className="biz9-hear">
            <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
              <path
                d="M8 5.5v13a1 1 0 0 0 1.5.9l10.5-6.5a1 1 0 0 0 0-1.8L9.5 4.6A1 1 0 0 0 8 5.5z"
                fill="currentColor"
              />
            </svg>
            {words.hear}
          </a>
        ) : null}
      </div>
    </div>
  );
}
