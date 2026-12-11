"use client";

import { useState } from "react";

import { clockOf } from "@/lib/site/landing-samples-types";

import { useSample } from "./use-sample";

export type CallLine = { at: number; who: "a" | "c"; text: string };
export type CallLang = { code: string; name: string; /** the sample's id when there is a sound to play */ id: string | null; seconds: number; lines: readonly CallLine[] };
export type CallWords = { title: string; shop: string; play: string; pause: string; summary: string; assistant: string; caller: string; langAria: string; fail: string; silent: string };

const PlayIcon = ({ on }: { on: boolean }) =>
  on ? (
    <svg viewBox="0 0 24 24" width="26" height="26" aria-hidden="true"><rect x="6" y="5" width="4" height="14" rx="1" fill="currentColor" /><rect x="14" y="5" width="4" height="14" rx="1" fill="currentColor" /></svg>
  ) : (
    <svg viewBox="0 0 24 24" width="26" height="26" aria-hidden="true"><path d="M8 5.5v13a1 1 0 0 0 1.5.9l10.5-6.5a1 1 0 0 0 0-1.8L9.5 4.6A1 1 0 0 0 8 5.5z" fill="currentColor" /></svg>
  );

/**
 * The first screen's call (owner, 11 Dec 2026): one real sample that plays at once, with its words following the sound (two or three lines, the one being said marked) and, at the end, the chip that says where the summary
 * goes. Without a sound file the same card shows the first lines and has no play button.
 */
export function CallCard({ langs, first, words }: { langs: readonly CallLang[]; first: string; words: CallWords }) {
  const [code, setCode] = useState(langs.some((l) => l.code === first) ? first : langs[0].code);
  const call = langs.find((l) => l.code === code) ?? langs[0];
  const { state, toggle, stop } = useSample();
  const mine = call.id !== null && state.id === call.id ? state.mode : "idle";
  const on = mine === "playing" || mine === "loading";
  const at = mine === "playing" || mine === "paused" || mine === "loading" ? state.at : 0;
  // the line being said, and the one or two before it; before a press, the first two; at the end, the last two
  let now = -1;
  call.lines.forEach((l, i) => {
    if ((mine === "playing" || mine === "paused") && l.at <= at + 0.15) now = i;
  });
  const to = mine === "ended" ? call.lines.length : now < 0 ? 2 : Math.max(2, now + 1);
  const shown = call.lines.slice(Math.max(0, to - 3), to);
  const from = Math.max(0, to - 3);
  return (
    <div className="call9" data-part="call-card" data-mode={mine}>
      <div className="call9-top">
        <div>
          <p className="call9-title">{words.title}</p>
          <p className="call9-shop">{words.shop}</p>
        </div>
        {call.id !== null ? <span className="call9-dur">{mine === "idle" || mine === "failed" || mine === "ended" ? clockOf(call.seconds) : clockOf(at)}</span> : null}
      </div>
      <div className="call9-act">
        {call.id !== null ? (
          <button type="button" className="call9-play" aria-pressed={on} aria-label={on ? words.pause : words.play} aria-busy={mine === "loading" || undefined} onClick={() => toggle(call.id as string)}>
            <PlayIcon on={on} />
          </button>
        ) : null}
        <div className="call9-langs" role="group" aria-label={words.langAria}>
          {langs.map((l) => (
            <button
              key={l.code}
              type="button"
              lang={l.code}
              aria-pressed={l.code === call.code}
              onClick={() => {
                stop();
                setCode(l.code);
              }}
            >
              {l.name}
            </button>
          ))}
        </div>
      </div>
      {call.id !== null ? <progress className="call9-bar" max={call.seconds} value={Math.min(at, call.seconds)} aria-hidden="true" /> : null}
      <ol className="call9-lines" lang={call.code}>
        {shown.map((l, i) => (
          <li key={`${call.code}-${from + i}`} data-who={l.who} data-now={from + i === now ? "1" : undefined}>
            <span className="sr-only">{l.who === "a" ? words.assistant : words.caller}: </span>
            {l.text}
          </li>
        ))}
      </ol>
      <p className="call9-done" data-on={mine === "ended" ? "1" : undefined} role="status">
        {mine === "ended" ? words.summary : ""}
      </p>
      {mine === "failed" ? <p className="call9-note" role="status">{words.fail}</p> : null}
      {on && state.mayMute ? <p className="call9-note">{words.silent}</p> : null}
    </div>
  );
}
