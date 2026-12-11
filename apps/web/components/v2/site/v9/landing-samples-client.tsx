"use client";

import * as React from "react";

import { clockOf, LANDING_LANG_NAMES, LANDING_LANGS, type LandingLang, type LandingSample } from "@/lib/site/landing-samples-types";
import { fetchSample } from "@/lib/site/sample-fetch";
import { createSamplePlayer, silentModeMayMute, type SamplePlayer } from "@/lib/site/sample-player";

import { PLAYING_EVENT } from "./events";

export type LandingWords = { play: string; pause: string; voice: string; tagIn: string; tagOut: string; langAria: string; fail: string; silent: string };

type Active = { id: string; mode: "loading" | "playing" | "paused" };

/**
 * The compact sample section's island (owner, 10 Dec 2026): a row of language pills (each in its own script), under it ten small cards for that language. One call plays at a time; the strip under a card's text fills
 * while it plays, and a pause keeps its place. Only a card's label, its one-line story, its length, its direction and the assistant's voice name are shown: no transcript.
 * The sound is fetched for the press and played from memory (lib/site/sample-player.ts): the page holds no audio element and no address of a file (owner, 11 Dec 2026).
 */
export function LandingSamplesClient({ samples, first, words }: { samples: readonly LandingSample[]; first: LandingLang; words: LandingWords }) {
  const langs = LANDING_LANGS.filter((l) => samples.some((s) => s.language === l));
  const [lang, setLang] = React.useState<LandingLang>(langs.includes(first) ? first : (langs[0] ?? "en"));
  const [active, setActive] = React.useState<Active | null>(null);
  const [at, setAt] = React.useState(0);
  const [failed, setFailed] = React.useState<string | null>(null);
  const [mayMute, setMayMute] = React.useState(false);
  const player = React.useRef<SamplePlayer | null>(null);
  const loaded = React.useRef<{ id: string; buffer: AudioBuffer } | null>(null);
  const turn = React.useRef(0);
  const asking = React.useRef<AbortController | null>(null);
  const me = React.useRef<symbol>(Symbol("samples"));
  const device = (): SamplePlayer =>
    (player.current ??= createSamplePlayer((place) => {
      setAt(place);
      setActive((a) => (a ? { id: a.id, mode: "paused" } : a));
    }));
  const drop = () => {
    turn.current += 1;
    asking.current?.abort();
    asking.current = null;
  };
  React.useEffect(() => () => { drop(); player.current?.close(); player.current = null; }, []);
  // another sample on the page started: this one keeps its place and stops
  React.useEffect(() => {
    const self = me.current;
    const other = (e: Event) => {
      if ((e as CustomEvent<symbol>).detail === self) return;
      drop();
      const at = player.current?.stop() ?? 0;
      setAt(at);
      setActive((a) => (a && a.mode !== "paused" ? { id: a.id, mode: "paused" } : a));
    };
    window.addEventListener(PLAYING_EVENT, other);
    return () => window.removeEventListener(PLAYING_EVENT, other);
  }, []);
  const playing = active?.mode === "playing";
  React.useEffect(() => {
    if (!playing) return;
    const tick = window.setInterval(() => setAt(player.current?.position() ?? 0), 200);
    return () => window.clearInterval(tick);
  }, [playing]);
  const reset = () => {
    drop();
    player.current?.stop();
    setActive(null);
    setAt(0);
    setFailed(null);
  };
  const choose = (l: LandingLang) => {
    reset();
    setLang(l);
  };
  const toggle = async (s: LandingSample) => {
    const here = active?.id === s.id ? active.mode : null;
    if (here === "loading") return reset();
    if (here === "playing") {
      setAt(device().stop());
      setActive({ id: s.id, mode: "paused" });
      return;
    }
    const from = here === "paused" ? device().position() : 0;
    const kept = loaded.current?.id === s.id ? loaded.current.buffer : null;
    drop();
    device().stop();
    setFailed(null);
    const mine = turn.current;
    const fail = () => {
      if (mine !== turn.current) return;
      setActive(null);
      setAt(0);
      setFailed(s.id);
    };
    if (!device().unlock()) return fail(); // inside the tap: iPhone Safari starts sound only from one
    window.dispatchEvent(new CustomEvent(PLAYING_EVENT, { detail: me.current }));
    setAt(from);
    setActive({ id: s.id, mode: "loading" });
    setMayMute(silentModeMayMute());
    try {
      let sound: ArrayBuffer | AudioBuffer | null = kept;
      if (!sound) {
        asking.current = new AbortController();
        sound = await fetchSample(s.id, asking.current.signal);
      }
      if (mine !== turn.current) return;
      const buffer = await device().play(
        sound,
        from,
        () => {
          setActive(null);
          setAt(0);
        },
        () => mine === turn.current,
      );
      if (mine !== turn.current) return;
      if (!buffer) return fail();
      loaded.current = { id: s.id, buffer };
      setActive({ id: s.id, mode: "playing" });
    } catch {
      fail();
    }
  };
  const shown = samples.filter((s) => s.language === lang);
  return (
    <div className="lsp" data-part="landing-samples" onContextMenu={(e) => e.preventDefault()}>
      <div className="lsp-pills" role="group" aria-label={words.langAria}>
        {langs.map((l) => (
          <button key={l} type="button" className="lsp-pill" aria-pressed={l === lang} lang={l} onClick={() => choose(l)}>
            {LANDING_LANG_NAMES[l]}
          </button>
        ))}
      </div>
      {mayMute && active ? <p className="lsp-silent">{words.silent}</p> : null}
      <ul className="lsp-grid" lang={lang}>
        {shown.map((s) => {
          const mine = active?.id === s.id ? active.mode : null;
          const on = mine === "loading" || mine === "playing";
          return (
            <li key={s.id} className="lsp-card" data-playing={on ? "1" : undefined} data-loading={mine === "loading" ? "1" : undefined} data-kind={s.kind}>
              <p className="lsp-type" lang="en">{s.type}</p>
              <p className="lsp-what">{s.what}</p>
              <p className="lsp-meta">
                <span className="lsp-dur">{clockOf(s.seconds)}</span>
                <span className="lsp-dir" data-out={s.outbound ? "1" : undefined}>{s.outbound ? words.tagOut : words.tagIn}</span>
              </p>
              {s.assistant ? <p className="lsp-voice">{words.voice.replace("{name}", s.assistant)}</p> : null}
              <div className="lsp-row">
                <button type="button" className="lsp-play" aria-pressed={on} aria-label={(on ? words.pause : words.play).replace("{what}", s.what)} aria-busy={mine === "loading" || undefined} onClick={() => void toggle(s)}>
                  {on ? (
                    <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><rect x="6" y="5" width="4" height="14" rx="1" fill="currentColor" /><rect x="14" y="5" width="4" height="14" rx="1" fill="currentColor" /></svg>
                  ) : (
                    <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path d="M8 5.5v13a1 1 0 0 0 1.5.9l10.5-6.5a1 1 0 0 0 0-1.8L9.5 4.6A1 1 0 0 0 8 5.5z" fill="currentColor" /></svg>
                  )}
                </button>
                <progress className="lsp-wave" max={s.seconds} value={mine ? Math.min(at, s.seconds) : 0} aria-hidden="true" />
              </div>
              {failed === s.id ? <p className="lsp-fail" role="status">{words.fail}</p> : null}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
