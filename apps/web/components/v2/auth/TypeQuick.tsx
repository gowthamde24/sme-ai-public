"use client";

import { Check } from "lucide-react";
import dynamic from "next/dynamic";
import { useMemo, useState } from "react";

import { closest } from "@/lib/packs/match";

import { type TypeGroup, type TypeOption, type TypeWords, OTHER_MAX, OTHER_MIN } from "./TypeCombobox";
import { authField, authHint, authLabel } from "./ui";

// the full list of types opens only when asked ("More types"): its code is not in the first screen's JavaScript
const TypeTiles = dynamic(() => import("./TypeTiles").then((m) => m.TypeTiles), { ssr: false });

/** The one-screen words (owner, 14 Dec 2026): the describe box, what was picked, the quick picks, the list link. */
export type QuickWords = { what: string; hint: string; picked: string; picks: string; more: string; fewer: string };

const pill = "inline-flex min-h-11 items-center rounded-full border px-4 text-base font-semibold transition-colors";
const pillOff = "border-edge bg-surface text-ink hover:bg-surface-2";
const pillOn = "border-ink bg-ink text-surface";

/**
 * The business type on ONE screen (owner, 14 Dec 2026: "too lengthy to scroll"), for the sign-up's first step and the first-login set-up:
 * one box "What does your business do?" where a few words in any language pick the type at once (the "Find my type" matching, lib/packs/match.ts, as the person types); six quick picks under it, taken in turn from each group
 * the API sends (no business type is named or assumed here); "Something else" (`otherId`); and "More types", which opens the full list only when asked. `onChange` gets the chosen id (or null) at every change.
 * With `askOther`, choosing "Something else" shows the required "What is your business?" (2 to 60 letters, `other_label`), filled from the words typed.
 */
export function TypeQuick({ groups, words, quick, otherId = null, askOther = true, initial = null, otherText = "", onOtherText, onChange }: { groups: readonly TypeGroup[]; words: TypeWords; quick: QuickWords; otherId?: string | null; askOther?: boolean; initial?: string | null; otherText?: string; onOtherText?: (text: string) => void; onChange: (id: string | null) => void }) {
  const all = useMemo(() => groups.flatMap((g) => g.options), [groups]);
  const typed = useMemo(() => all.filter((o) => o.id !== otherId), [all, otherId]);
  const [described, setDescribed] = useState("");
  const [picked, setPicked] = useState<string | null>(initial && all.some((o) => o.id === initial) ? initial : null);
  const [listOpen, setListOpen] = useState(false);
  // what the words typed point to, at once (nothing below the matcher's floor is guessed)
  const guessOf = (text: string) => (text.trim().length >= 3 ? (closest(text, typed) as TypeOption | null) : null);
  const guess = useMemo(() => (described.trim().length >= 3 ? (closest(described, typed) as TypeOption | null) : null), [described, typed]);
  const chosen = picked ?? guess?.id ?? null;
  const chosenOption = chosen !== null ? all.find((o) => o.id === chosen) : undefined;
  // six quick picks, taken in turn from each group (the first of each, then the second...): every kind of business gets a near choice
  const picks = useMemo(() => {
    const lists = groups.map((g) => g.options.filter((o) => o.id !== otherId));
    const out: TypeOption[] = [];
    for (let i = 0; out.length < 6 && lists.some((l) => l.length > i); i++) for (const l of lists) if (l[i] && out.length < 6) out.push(l[i]);
    return out;
  }, [groups, otherId]);
  const other = otherId !== null ? all.find((o) => o.id === otherId) : undefined;
  const noMatch = described.trim().length >= 3 && guess === null && picked === null;
  const choose = (id: string) => {
    setPicked(id);
    setDescribed("");
    onChange(id);
  };
  return (
    <div className="flex flex-col" data-part="type-quick">
      <label htmlFor="type-quick-what" className={authLabel}>
        {quick.what}
      </label>
      <input
        id="type-quick-what"
        type="search"
        value={described}
        maxLength={160}
        autoComplete="off"
        enterKeyHint="next"
        onChange={(e) => {
          setDescribed(e.target.value);
          setPicked(null);
          onChange(guessOf(e.target.value)?.id ?? null);
        }}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.nativeEvent.isComposing) e.preventDefault(); // Enter never sends a half-filled form
        }}
        className={authField}
      />
      {chosenOption ? (
        <p role="status" data-part="type-picked" className="m-0 mt-2 flex items-center gap-2 text-base text-ink">
          <Check className="size-5 shrink-0 text-green-text" aria-hidden="true" />
          <span>{quick.picked.replace("{name}", "").trim()}</span> <b>{chosenOption.name}</b>
        </p>
      ) : noMatch ? (
        <p role="status" data-part="type-none" className={authHint}>
          {words.describeNone ?? words.none}
        </p>
      ) : (
        <p className={authHint}>{quick.hint}</p>
      )}
      <div className="mt-3 flex flex-wrap gap-2" role="group" aria-label={quick.picks} data-part="type-picks">
        {picks.map((o) => (
          <button key={o.id} type="button" aria-pressed={o.id === chosen} data-pack-card={o.id} onClick={() => choose(o.id)} className={`${pill} ${o.id === chosen ? pillOn : pillOff}`}>
            {o.name}
          </button>
        ))}
        {other ? (
          <button
            type="button"
            aria-pressed={chosen === other.id}
            data-pack-card={other.id}
            onClick={() => {
              if (!otherText) onOtherText?.(described.trim().slice(0, OTHER_MAX));
              choose(other.id);
            }}
            className={`${pill} ${chosen === other.id ? pillOn : pillOff}`}
          >
            {other.name}
          </button>
        ) : null}
        <button type="button" aria-expanded={listOpen} data-part="type-more" onClick={() => setListOpen((v) => !v)} className="inline-flex min-h-11 items-center px-2 text-base font-semibold text-brand-text underline underline-offset-4">
          {listOpen ? quick.fewer : quick.more}
        </button>
      </div>
      {listOpen ? (
        <div className="mt-3 max-h-[45vh] overflow-y-auto rounded-lg border border-line p-3" data-part="type-list">
          <TypeTiles
            groups={groups}
            words={{ ...words, describeLabel: undefined }}
            name="type_list"
            otherId={otherId}
            askOther={false}
            initial={chosen}
            onChoose={(id) => {
              choose(id);
              setListOpen(false);
            }}
          />
        </div>
      ) : null}
      {askOther && otherId !== null && chosen === otherId ? (
        <div className="mt-3 flex flex-col" data-part="other-label">
          <label htmlFor="type-quick-other" className={authLabel}>
            {words.otherAsk}
          </label>
          <input id="type-quick-other" name="other_label" type="text" value={otherText} onChange={(e) => onOtherText?.(e.target.value)} required minLength={OTHER_MIN} maxLength={OTHER_MAX} autoComplete="off" className={authField} />
        </div>
      ) : null}
    </div>
  );
}
