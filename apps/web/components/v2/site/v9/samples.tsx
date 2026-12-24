"use client";

import type * as React from "react";
import { useEffect, useRef, useState } from "react";

import { SAMPLE_LANG_NAMES, SAMPLE_LANGS, clock, linesAt, type SampleCall, type SampleCallLang, type SampleSide } from "@/lib/site/sample-calls-types";

import langNames from "@/lib/site/sample-lang-names.json";
import liveLanguages from "@/lib/site/live-languages.json";

const LANG_NAMES_EN = langNames;
// only the languages the product serves for real calls are shown (planner, 24 Dec 2026: Tamil, Malayalam and Marathi samples off until they are live); lib/site/live-languages.json decides
const SAMPLE_LANG_ORDER = SAMPLE_LANGS.filter((l) => (liveLanguages.live as readonly string[]).includes(l));

export type SampleWords = {
  /** "Calls your assistant answers" */ groupIn: string;
  /** "Next on our plan: calling your leads" */ groupOut: string;
  /** says outgoing calls are not available yet */ groupOutNote: string;
  /** "Inbound" */ tagIn: string;
  /** "Outbound · planned" */ tagOut: string;
  /** "Language" (the selector's name) */ langAria: string;
  /** "All languages" (the first chip: every sample, the page's language first) */ langAll: string;
  /** "Coming soon: not available for live calls yet" (the heading of the languages the product does not serve for real calls yet) */ soonH: string;
  /** "Draft" (the tag of a sample in such a language) */ tagDraft: string;
  /** "Draft sample. {language} is not available for live calls yet." */ soonNote: string;
  /** "No samples in {language} yet." (a quiet line when the visitor's language has no sample; {language} is its English name) */ none: string;
  /** "Previous" / "Next" (the arrows of a row of cards) */ prev: string; next: string;
  /** "Sample {n} of {total}" (a carousel dot) */ dot: string;
  /** "{first} and {second}: voices you can choose in {brand}." (every sample whose two voices are not both tuned) */ voices: string;
  /** wording A, "{first} and {second}: voices you can choose in {brand}, tuned by {brand} for delivery, pace, greeting style and background sound." Only for a sample whose BOTH voices are tuned. */ voicesTuned: string;
  play: string; pause: string; seek: string; /** "{at} of {total}" */ time: string; show: string; hide: string; label: string; failed: string; who: Record<SampleSide, string>;
};

const PLAY = "M8 5l11 7-11 7z";
const PAUSE = "M7 5h4v14H7zM13 5h4v14h-4z";

/**
 * The sample calls (website-voice-samples.md): for each, its title, language and the line that says what it is, then Play / Pause, a time bar (a native slider: arrow keys, its value said as "0:12 of 0:58") and the transcript, with the line being
 * heard marked. One sound element for all of them, made at the first press: nothing is fetched before Play, nothing plays by itself, and only one sample plays at a time. The sound is one ready file: no volume control here.
 */
/** The bars of a sample's picture: made from its id, so each sample has its own and a reload draws the same. It is a picture of the sound's length only (it measures nothing); the real position is the slider's. */
const BARS = 44;
function bars(id: string): number[] {
  let h = 2166136261;
  for (const c of id) h = Math.imul(h ^ c.charCodeAt(0), 16777619) >>> 0;
  return Array.from({ length: BARS }, (_, i) => {
    h = Math.imul(h ^ (i + 1), 2246822519) >>> 0;
    return 22 + ((h >>> 8) % 72);
  });
}

/** One row of cards you can swipe (or scroll with the keys), with a dot for each card. */
function Row({ label, count, dot, prev, next, grid, children }: { label: string; count: number; dot: string; prev: string; next: string; /** still grid: every card in view, nothing to scroll (owner, 9 Dec 2026) */ grid?: boolean; children: React.ReactNode }) {
  const track = useRef<HTMLUListElement | null>(null);
  const [on, setOn] = useState(0);
  const go = (i: number) => {
    const to = Math.min(count - 1, Math.max(0, i));
    const kid = track.current?.children[to] as HTMLElement | undefined;
    kid?.scrollIntoView?.({ behavior: "smooth", inline: "start", block: "nearest" });
    setOn(to);
  };
  if (grid) return <ul className="smp-list smp-grid" aria-label={label}>{children}</ul>;
  return (
    <div className="smp-row">
      <ul className="smp-list" ref={track} aria-label={label} onScroll={(e) => {
        const el = e.currentTarget;
        const first = el.children[0] as HTMLElement | undefined;
        if (first) setOn(Math.min(count - 1, Math.max(0, Math.round(el.scrollLeft / (first.offsetWidth + 20)))));
      }}>{children}</ul>
      {count > 1 ? (
        <>
          <button type="button" className="smp-arrow smp-arrow-prev" aria-label={prev} disabled={on === 0} onClick={() => go(on - 1)}>
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7" /></svg>
          </button>
          <button type="button" className="smp-arrow smp-arrow-next" aria-label={next} disabled={on >= count - 1} onClick={() => go(on + 1)}>
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5l7 7-7 7" /></svg>
          </button>
          <div className="smp-dots" role="group" aria-label={label}>
            {Array.from({ length: count }, (_, i) => (
              <button key={i} type="button" className="smp-dot" aria-label={dot.replace("{n}", String(i + 1)).replace("{total}", String(count))} aria-current={on === i ? "true" : undefined} onClick={() => go(i)} />
            ))}
          </div>
        </>
      ) : null}
    </div>
  );
}

export function SampleCallsClient({ samples: given, words, titleLang, types = [], pageLang, layout = "row" }: { samples: readonly SampleCall[]; words: SampleWords; titleLang: string; /** the business types the cards name: id -> the word */ types?: readonly { id: string; label: string }[]; /** the page's language: the selector starts on it when it has samples, else on every language */ pageLang?: string; /** "grid": the cards stand still in a grid, one language at a time (no arrows, no swiping, no "All languages"); "row" (default): the swipeable row */ layout?: "row" | "grid" }) {
  const samples = given.filter((x) => SAMPLE_LANG_ORDER.includes(x.language)); // a sample in a language not live yet is not shown at all
  const still = layout === "grid";
  const langs = SAMPLE_LANG_ORDER.filter((l) => samples.some((x) => x.language === l));
  // the selector opens on the page's own language when it has samples (owner, 9 Dec 2026), else on every sample; "All languages" is one press away
  const [picked, setPicked] = useState<SampleCallLang | null>(() => langs.find((l) => l === pageLang) ?? (still ? (langs.find((l) => samples.some((x) => x.language === l && x.support === "live")) ?? langs[0] ?? null) : null));
  const only: SampleCallLang | null = picked;
  const [current, setCurrent] = useState<string | null>(null);
  const [playing, setPlaying] = useState(false);
  const [at, setAt] = useState(0);
  const [open, setOpen] = useState<string | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const audio = useRef<HTMLAudioElement | null>(null);
  useEffect(() => () => audio.current?.pause(), []);

  const toggle = (s: SampleCall) => {
    let el = audio.current;
    if (!el) {
      el = new Audio();
      el.preload = "none";
      audio.current = el;
    }
    if (current === s.id && playing) {
      el.pause();
      return setPlaying(false);
    }
    setFailed(null);
    if (current !== s.id) {
      el.pause();
      el.src = s.src;
      setAt(0);
      setCurrent(s.id);
    }
    el.ontimeupdate = () => setAt(el.currentTime);
    el.onended = () => {
      setPlaying(false);
      setCurrent(null);
      setAt(0);
    };
    el.onerror = () => {
      setPlaying(false);
      setCurrent(null);
      setFailed(s.id);
    };
    setPlaying(true);
    void el.play()?.catch(() => {
      setPlaying(false);
      setFailed(s.id);
    });
  };
  const seek = (to: number) => {
    if (audio.current) audio.current.currentTime = to;
    setAt(to);
  };

  const first = (x: SampleCall) => (x.language === pageLang ? 0 : 1);
  const shown = only ? samples.filter((x) => x.language === only) : [...samples].sort((a, b) => first(a) - first(b));
  // a sample in a language the product does not serve for real calls yet is never mixed in with the live ones: it sits last, under its own heading, marked Draft
  const liveShown = shown.filter((x) => x.support === "live");
  const soonShown = shown.filter((x) => x.support === "coming_soon");
  const incoming = liveShown.filter((x) => x.direction === "incoming");
  const outgoing = liveShown.filter((x) => x.direction === "outgoing");
  const liveLangs = langs.filter((l) => samples.some((x) => x.language === l && x.support === "live"));
  const soonLangs = langs.filter((l) => !liveLangs.includes(l));
  const card = (s: SampleCall) => {
    const mine = current === s.id;
    const now = mine ? at : 0;
    const heard = mine ? linesAt(s.lines, now) : [];
    const title = s.title[titleLang] ?? s.title.en;
    const said = words.time.replace("{at}", clock(now)).replace("{total}", clock(s.seconds));
    // the voices' names, when the manifest gives both: "Bhavani and Divya: voices you can choose here ..."
    // "tuned by {brand}" is said only when BOTH voices are marked in the manifest as ones we tuned (the ten of lib/site/tuned-voices.json); every other pair gets the plain line
    const { assistant: a, customer: c, tuned } = s.voices;
    const named = a && c ? (tuned.assistant && tuned.customer ? words.voicesTuned : words.voices).replace("{first}", a).replace("{second}", c) : null;
    return (
      <li key={s.id} className="smp" data-sample={s.id} data-direction={s.direction} data-playing={mine && playing ? "" : undefined}>
        <div className="smp-top">
          <span className="smp-type">{types.find((x) => x.id === s.type)?.label ?? ""}</span>
          <span className="smp-tag" data-tag={s.direction}>{s.direction === "outgoing" ? words.tagOut : words.tagIn}</span>
          {s.support === "coming_soon" ? <span className="smp-tag" data-tag="draft">{words.tagDraft}</span> : null}
        </div>
        <h3>{title}</h3>
        {s.support === "coming_soon" ? <p className="smp-soon-note" data-part="draft-note">{words.soonNote.replace("{language}", LANG_NAMES_EN[s.language as keyof typeof LANG_NAMES_EN] ?? s.language)}</p> : null}
        {named ? <p className="smp-voices">{named}</p> : null}
        <p className="smp-label">{words.label}</p>
        <div className="smp-wave" aria-hidden="true">
          {bars(s.id).map((h, i) => (
            <i key={i} style={{ height: `${h}%` }} data-on={mine && i / BARS < now / s.seconds ? "" : undefined} />
          ))}
        </div>
        <div className="smp-play">
          <button type="button" className="smp-btn" aria-label={`${mine && playing ? words.pause : words.play}: ${title}`} onClick={() => toggle(s)}>
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d={mine && playing ? PAUSE : PLAY} /></svg>
          </button>
          <input type="range" className="smp-bar" min={0} max={Math.ceil(s.seconds)} step={1} value={Math.min(Math.round(now), Math.ceil(s.seconds))} disabled={!mine} aria-label={`${words.seek}: ${title}`} aria-valuetext={said} onChange={(e) => seek(Number(e.target.value))} />
          <span className="smp-time" aria-hidden="true">{clock(now)} / {clock(s.seconds)}</span>
        </div>
        {failed === s.id ? <p className="smp-failed" role="alert">{words.failed}</p> : null}
        <button type="button" className="smp-more" aria-expanded={open === s.id} aria-controls={`smp-${s.id}-text`} onClick={() => setOpen(open === s.id ? null : s.id)}>
          {open === s.id ? words.hide : words.show}
        </button>
        <ol className="smp-text" id={`smp-${s.id}-text`} hidden={open !== s.id}>
          {s.lines.map((l, i) => (
            <li key={i} data-who={l.who} aria-current={heard.includes(i) ? "true" : undefined}>
              <b>{words.who[l.who]}</b> <span lang={s.language}>{l.text}</span>
            </li>
          ))}
        </ol>
      </li>
    );
  };

  // a visitor whose language has no sample is told so, once, instead of being left to wonder (the samples of other languages are all still shown)
  const missing = LANG_NAMES_EN[pageLang as keyof typeof LANG_NAMES_EN];
  return (
    <div className="smp-groups">
      {missing && !samples.some((x) => x.language === pageLang) ? (
        <p className="smp-none" data-part="no-samples-in-language">
          {words.none.replace("{language}", missing)}
        </p>
      ) : null}
      {langs.length > 1 || soonLangs.length > 0 ? (
        <div className="smp-filter" role="group" aria-label={words.langAria}>
          {still ? null : (
            <button type="button" className="smp-chip" aria-pressed={only === null} onClick={() => setPicked(null)}>
              {words.langAll} <span className="smp-count">{samples.length}</span>
            </button>
          )}
          {liveLangs.map((l) => (
            <button key={l} type="button" className="smp-chip" lang={l} aria-pressed={only === l} onClick={() => setPicked(l)}>
              {SAMPLE_LANG_NAMES[l]} <span className="smp-count">{samples.filter((x) => x.language === l).length}</span>
            </button>
          ))}
          {soonLangs.length > 0 ? (
            <span className="smp-soon-chips" role="group" aria-label={words.soonH} data-part="soon-chips">
              <span className="smp-soon-h">{words.soonH}</span>
              {soonLangs.map((l) => (
                <button key={l} type="button" className="smp-chip" data-soon="" lang={l} aria-pressed={only === l} onClick={() => setPicked(l)}>
                  {SAMPLE_LANG_NAMES[l]} <span className="smp-count">{samples.filter((x) => x.language === l).length}</span>
                </button>
              ))}
            </span>
          ) : null}
        </div>
      ) : null}
      {incoming.length > 0 ? (
        <section aria-label={words.groupIn} data-group="incoming">
          <h3 className="smp-group">{words.groupIn}</h3>
          <Row label={words.groupIn} count={incoming.length} dot={words.dot} prev={words.prev} next={words.next} grid={still}>{incoming.map(card)}</Row>
        </section>
      ) : null}
      {outgoing.length > 0 ? (
        <section aria-label={words.groupOut} data-group="outgoing">
          <h3 className="smp-group">{words.groupOut}</h3>
          <p className="smp-group-note">{words.groupOutNote}</p>
          <Row label={words.groupOut} count={outgoing.length} dot={words.dot} prev={words.prev} next={words.next} grid={still}>{outgoing.map(card)}</Row>
        </section>
      ) : null}
      {soonShown.length > 0 ? (
        <section aria-label={words.soonH} data-group="soon">
          <h3 className="smp-group">{words.soonH}</h3>
          <Row label={words.soonH} count={soonShown.length} dot={words.dot} prev={words.prev} next={words.next} grid={still}>{soonShown.map(card)}</Row>
        </section>
      ) : null}
    </div>
  );
}
