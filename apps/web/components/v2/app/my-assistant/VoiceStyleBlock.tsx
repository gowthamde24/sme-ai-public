"use client";

import { Loader2 } from "lucide-react"; // (no Play icon here, as in VoiceAdjust: a third importer of it moves it into another chunk)
import * as React from "react";

import { backgroundAddress } from "@/lib/browser-voice/background";
import { browserContext, playBed, type BedPlayer } from "@/lib/talk-training/bed-player";
import type { NamedChoice, OptionsPreview, VoiceStyles } from "@/lib/voice-picker/options";

import { alertBox, btnMain, okBox } from "../ui";
import { makeT, type Words } from "../words";

type Context = ReturnType<typeof browserContext>;
/** A press of "Play" on a voice's own row: which voice, and the audio context made inside that tap (a browser starts sound only from a tap). */
export type Ask = { n: number; voiceId: string; context: Context };
export type StyleMoves = {
  hear: (options: Record<string, unknown>) => Promise<{ ok: true; preview: OptionsPreview } | { ok: false; error: string }>;
  use: (options: Record<string, unknown>, heard: string) => Promise<{ ok: true } | { ok: false; error: string }>;
};
export type VoiceStyleBlockProps = StyleMoves & {
  words: Words;
  uiLang: string;
  voice: { id: string; name: string };
  choices: VoiceStyles;
  /** what the workspace saved for the voice in use: where the two rows start */
  saved: { style?: string; loudness?: string };
  /** the background place saved on this screen and its level; null = none is sent */
  background: { id: string; db: number | null } | null;
  ask: Ask | null;
  /** the style or the loudness was changed: what was heard before is not what is shown now */
  changed: () => void;
  make?: typeof browserContext;
};

const startAt = (list: NamedChoice[], saved: string | undefined): string => list.find((x) => x.id === saved)?.id ?? list.find((x) => x.isDefault)?.id ?? list[0]?.id ?? "";

/**
 * "How {name} speaks" (owner, 10 Dec 2026: ready-made styles in place of the "Adjust" panel; C1's docs/contracts/voice-styles-ui.md): the style, how loud the voice is, ONE "Hear it" that plays a short sample of a real call
 * as the caller hears it on the phone, and "Use this voice" that saves exactly what was heard. The screen never sends a pace, a pitch or a temperature: only the two words. The sample's audio is already filtered by the API
 * (never filtered again here); only the background loop is mixed here, through the same phone band. Nothing plays or loads before a press.
 */
export default function VoiceStyleBlock({ words, uiLang, voice, choices, saved, background, ask, changed, hear, use, make = browserContext }: VoiceStyleBlockProps) {
  const t = makeT(words);
  const named = (c: NamedChoice, from: "label" | "blurb") => c[from][uiLang] ?? c[from].en ?? "";
  const [style, setStyle] = React.useState(() => startAt(choices.styles, saved.style));
  const [loud, setLoud] = React.useState(() => startAt(choices.loudness, saved.loudness));
  const [heard, setHeard] = React.useState<{ key: string; preview: OptionsPreview; src: string } | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [savedKey, setSavedKey] = React.useState<string | null>(null);
  const [busy, startBusy] = React.useTransition();
  const key = `${voice.id}|${style}|${loud}`;
  const upToDate = heard !== null && heard.key === key;
  const audio = React.useRef<HTMLAudioElement | null>(null);
  const context = React.useRef<Context>(null);
  const bed = React.useRef<BedPlayer | null>(null);
  const run = React.useRef(0); // which press the answer that is coming back belongs to
  const stopBed = React.useCallback(() => {
    bed.current?.stop();
    bed.current = null;
    context.current = null;
  }, []);
  const asked = React.useRef(0); // the last row press answered
  React.useEffect(
    () => () => {
      run.current += 1;
      asked.current = 0; // (a development double mount asks again, so the answer is not lost)
      stopBed();
    },
    [stopBed],
  );
  React.useEffect(() => {
    if (!heard) return;
    return () => URL.revokeObjectURL(heard.src);
  }, [heard]);

  const sent = (): Record<string, unknown> => ({ voice_style: style, ...(loud ? { loudness: loud } : {}) });
  const pressHear = (given: Context) => {
    const mark = ++run.current;
    const asked = key;
    stopBed();
    context.current = given ?? (background && background.id !== "off" ? make() : null);
    setHeard(null);
    setError(null);
    startBusy(async () => {
      const place = background ? { background: background.id, ...(background.db !== null ? { background_volume_db: background.db } : {}) } : {};
      const out = await hear({ ...sent(), ...place }).catch(() => ({ ok: false as const, error: "down" }));
      if (run.current !== mark) return;
      if (!out.ok) return setError(out.error);
      const p = out.preview;
      // a blob: address, not a data: one: the page's media rule allows only this app's own address and blob: (lib/security/csp.ts)
      const src = URL.createObjectURL(new Blob([Uint8Array.from(atob(p.base64), (c) => c.charCodeAt(0))], { type: p.mime }));
      setHeard({ key: asked, preview: p, src });
      window.setTimeout(() => void audio.current?.play().catch(() => undefined), 0); // a phone may refuse to start by itself: the player is there to press
    });
  };
  // a press of "Play" on a voice's row: the same as "Hear it", for that voice (it is `voice` by the time this runs)
  React.useEffect(() => {
    if (!ask || ask.n === asked.current || ask.voiceId !== voice.id) return;
    asked.current = ask.n;
    pressHear(ask.context);
    // pressHear reads the state of this render; only a new press starts it
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ask, voice.id]);

  const startBed = () => {
    const loop = heard?.preview.bed;
    const url = loop ? backgroundAddress(window.location.pathname, loop.name) : null;
    if (!loop || !url || bed.current) return;
    const ctx = context.current ?? make();
    if (!ctx) return;
    context.current = ctx;
    const db = 20 * Math.log10(loop.speakingGain); // the level under a voice that is speaking, as in the call
    void playBed(ctx, url, db, fetch, loop.band).then((player) => {
      if (!player) return;
      if (context.current !== ctx || audio.current?.paused) return player.stop();
      bed.current = player;
    });
  };
  const pressUse = () => {
    if (!heard || !upToDate) return;
    const mark = ++run.current;
    setError(null);
    startBusy(async () => {
      const out = await use(sent(), heard.preview.previewId).catch(() => ({ ok: false as const, error: "down" }));
      if (run.current !== mark) return;
      if (out.ok) setSavedKey(heard.key);
      else setError(out.error);
    });
  };
  const row = (part: string, title: string, list: NamedChoice[], value: string, set: (id: string) => void) =>
    list.length < 2 ? null : (
      <div data-row={part} className="flex flex-col gap-1.5">
        <p id={`vs-${part}`} className="m-0 text-[15px] font-semibold text-ink">
          {title}
        </p>
        <div role="radiogroup" aria-labelledby={`vs-${part}`} className="flex flex-wrap gap-1.5">
          {list.map((c) => (
            <button key={c.id} type="button" role="radio" data-choice={c.id} aria-checked={value === c.id} disabled={busy} onClick={() => value !== c.id && (audio.current?.pause(), setError(null), changed(), set(c.id))} className={`min-h-[44px] rounded-md border px-3.5 text-[14px] font-semibold disabled:opacity-60 ${value === c.id ? "border-brand-edge bg-brand-bg text-brand-text" : "border-line bg-surface text-ink hover:bg-surface-2"}`}>
              {value === c.id ? <span aria-hidden="true">✓ </span> : null}
              {named(c, "label")}
            </button>
          ))}
        </div>
      </div>
    );
  const blurb = choices.styles.find((c) => c.id === style);
  const errText = error ? (words[`vo.err.${error}`] ? t(`vo.err.${error}`) : t("vo.err.down")) : null;
  return (
    <section data-part="vc-style" data-voice={voice.id} aria-labelledby="vs-h" className="mt-3 flex flex-col gap-4 rounded-xl border border-line bg-surface-2 p-4">
      <h3 id="vs-h" className="m-0 font-display text-[17px] font-bold text-ink">
        {t("vc.st.title", { name: voice.name })}
      </h3>
      {row("style", t("vc.st.style"), choices.styles, style, setStyle)}
      {blurb && named(blurb, "blurb") ? <p data-part="vc-style-blurb" className="m-0 -mt-2 text-sm text-muted">{named(blurb, "blurb")}</p> : null}
      {row("loudness", t("vc.st.loud"), choices.loudness, loud, setLoud)}
      <div className="flex flex-col gap-1.5">
        <button type="button" data-part="vc-style-hear" disabled={busy} onClick={() => pressHear(null)} className={`${btnMain} inline-flex items-center gap-1.5 self-start`}>
          {busy ? <Loader2 className="size-4 animate-spin" aria-hidden="true" /> : null}
          {busy ? t("vo.hearing") : t("vo.hear")}
        </button>
        <p className="m-0 text-sm text-muted">{t("vc.st.phone")}</p>
      </div>
      <div aria-live="polite" className="flex flex-col gap-3">
        {errText ? (
          <p role="alert" data-part="vc-style-error" className={`${alertBox} m-0`}>
            {errText}
          </p>
        ) : null}
        {heard ? (
          <div data-part="vc-style-sample" className="flex flex-col gap-2">
            <audio ref={audio} controls src={heard.src} preload="auto" className="w-full" onPlay={startBed} onPause={stopBed} onEnded={stopBed} />
            {heard.preview.script.length > 0 ? (
              <ol aria-label={t("vo.script")} className="m-0 flex list-none flex-col gap-1.5 p-0 text-[14px] leading-snug">
                {heard.preview.script.map((l, i) => (
                  <li key={i} data-who={l.who} className={l.who === "caller" ? "text-muted" : "text-ink"}>
                    <span className="font-semibold">{l.who === "caller" ? t("vo.customer") : t("vo.assistant")}: </span>
                    {l.text}
                  </li>
                ))}
              </ol>
            ) : null}
          </div>
        ) : null}
      </div>
      <div className="flex flex-col gap-2 border-t border-line pt-3">
        <button type="button" data-part="vc-style-use" disabled={busy || !upToDate} onClick={pressUse} className={`${btnMain} disabled:!border-edge disabled:!bg-surface-2 disabled:!text-muted disabled:!opacity-100`}>
          {upToDate ? t("vo.use") : t("vo.use.first")}
        </button>
        {savedKey === key ? (
          <p role="status" data-part="vc-style-saved" className={`${okBox} m-0`}>
            {t("vo.used", { name: voice.name })}
          </p>
        ) : null}
      </div>
    </section>
  );
}
