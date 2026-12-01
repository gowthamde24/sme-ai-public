"use client";

import { useEffect, useRef, useState } from "react";

import { SAMPLE_LANG_NAMES, clock, linesAt, type SampleCall, type SampleSide } from "@/lib/site/sample-calls-types";

export type SampleWords = { play: string; pause: string; seek: string; /** "{at} of {total}" */ time: string; show: string; hide: string; label: string; failed: string; who: Record<SampleSide, string> };

const PLAY = "M8 5l11 7-11 7z";
const PAUSE = "M7 5h4v14H7zM13 5h4v14h-4z";

/**
 * The sample calls (website-voice-samples.md): for each, its title, language and the line that says what it is, then Play / Pause, a time bar (a native slider: arrow keys, its value said as "0:12 of 0:58") and the transcript, with the line being
 * heard marked. One sound element for all of them, made at the first press: nothing is fetched before Play, nothing plays by itself, and only one sample plays at a time. The sound is one ready file: no volume control here.
 */
export function SampleCallsClient({ samples, words, titleLang }: { samples: readonly SampleCall[]; words: SampleWords; titleLang: string }) {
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

  return (
    <ul className="smp-list">
      {samples.map((s) => {
        const mine = current === s.id;
        const now = mine ? at : 0;
        const heard = mine ? linesAt(s.lines, now) : [];
        const title = s.title[titleLang] ?? s.title.en;
        const said = words.time.replace("{at}", clock(now)).replace("{total}", clock(s.seconds));
        return (
          <li key={s.id} className="smp" data-sample={s.id} data-playing={mine && playing ? "" : undefined}>
            <div className="smp-top">
              <h3>{title}</h3>
              <span className="smp-lang" lang={s.language}>{SAMPLE_LANG_NAMES[s.language]}</span>
            </div>
            <p className="smp-label">{words.label}</p>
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
      })}
    </ul>
  );
}
