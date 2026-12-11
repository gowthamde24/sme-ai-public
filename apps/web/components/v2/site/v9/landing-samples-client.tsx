"use client";

import * as React from "react";

import { clockOf, LANDING_LANG_NAMES, LANDING_LANGS, type LandingLang, type LandingSample } from "@/lib/site/landing-samples-types";

export type LandingWords = { play: string; pause: string; voice: string; tagIn: string; tagOut: string; langAria: string };

/**
 * The compact sample section's island (owner, 10 Dec 2026): a row of language pills (each in its own script), under it ten small cards for that language. One call plays at a time, from one shared audio element; the
 * strip under a card's text fills while it plays. Only a card's label, its one-line story, its length, its direction and the assistant's voice name are shown: no transcript.
 */
export function LandingSamplesClient({ samples, first, words }: { samples: readonly LandingSample[]; first: LandingLang; words: LandingWords }) {
  const langs = LANDING_LANGS.filter((l) => samples.some((s) => s.language === l));
  const [lang, setLang] = React.useState<LandingLang>(langs.includes(first) ? first : (langs[0] ?? "en"));
  const [playing, setPlaying] = React.useState<string | null>(null);
  const [at, setAt] = React.useState(0);
  const audio = React.useRef<HTMLAudioElement | null>(null);
  const player = (): HTMLAudioElement => {
    if (!audio.current) {
      const a = new Audio();
      a.preload = "none";
      a.addEventListener("timeupdate", () => setAt(a.currentTime));
      a.addEventListener("ended", () => { setPlaying(null); setAt(0); });
      a.addEventListener("error", () => { setPlaying(null); setAt(0); });
      audio.current = a;
    }
    return audio.current;
  };
  React.useEffect(() => () => audio.current?.pause(), []);
  const choose = (l: LandingLang) => {
    audio.current?.pause();
    setPlaying(null);
    setAt(0);
    setLang(l);
  };
  const toggle = (s: LandingSample) => {
    const a = player();
    if (playing === s.id) {
      a.pause();
      setPlaying(null);
      return;
    }
    a.pause();
    a.src = s.src;
    a.currentTime = 0;
    setAt(0);
    setPlaying(s.id);
    void a.play().catch(() => setPlaying(null));
  };
  const shown = samples.filter((s) => s.language === lang);
  return (
    <div className="lsp" data-part="landing-samples">
      <div className="lsp-pills" role="group" aria-label={words.langAria}>
        {langs.map((l) => (
          <button key={l} type="button" className="lsp-pill" aria-pressed={l === lang} lang={l} onClick={() => choose(l)}>
            {LANDING_LANG_NAMES[l]}
          </button>
        ))}
      </div>
      <ul className="lsp-grid" lang={lang}>
        {shown.map((s) => {
          const on = playing === s.id;
          return (
            <li key={s.id} className="lsp-card" data-playing={on ? "1" : undefined} data-kind={s.kind}>
              <p className="lsp-type">{s.type}</p>
              <p className="lsp-what">{s.what}</p>
              <p className="lsp-meta">
                <span className="lsp-dur">{clockOf(s.seconds)}</span>
                <span className="lsp-dir" data-out={s.outbound ? "1" : undefined}>{s.outbound ? words.tagOut : words.tagIn}</span>
              </p>
              {s.assistant ? <p className="lsp-voice">{words.voice.replace("{name}", s.assistant)}</p> : null}
              <div className="lsp-row">
                <button type="button" className="lsp-play" aria-pressed={on} aria-label={(on ? words.pause : words.play).replace("{what}", s.what)} onClick={() => toggle(s)}>
                  {on ? (
                    <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><rect x="6" y="5" width="4" height="14" rx="1" fill="currentColor" /><rect x="14" y="5" width="4" height="14" rx="1" fill="currentColor" /></svg>
                  ) : (
                    <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path d="M8 5.5v13a1 1 0 0 0 1.5.9l10.5-6.5a1 1 0 0 0 0-1.8L9.5 4.6A1 1 0 0 0 8 5.5z" fill="currentColor" /></svg>
                  )}
                </button>
                <progress className="lsp-wave" max={s.seconds} value={on ? Math.min(at, s.seconds) : 0} aria-hidden="true" />
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
