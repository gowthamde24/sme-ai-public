"use client";

import { Loader2 } from "lucide-react"; // (no Play icon here: a third importer of it made the bundler move it into another chunk and the shared chunks of other pages grew by a few bytes)
import * as React from "react";

import { sameOptions, saveOptions, snap, type Address, type NumberControl, type OptionPreset, type OptionStyle, type OptionVoice, type Options, type OptionsPreview } from "@/lib/voice-picker/options";

import { alertBox, btnMain, btnQuiet, fieldHelp, okBox } from "../ui";
import { makeT, type Words } from "../words";

export type HearOptions = (options: Record<string, unknown>) => Promise<{ ok: true; preview: OptionsPreview } | { ok: false; error: string }>;
export type UseOptions = (options: Record<string, unknown>, heard: string) => Promise<{ ok: true } | { ok: false; error: string }>;

const NUMBERS: readonly NumberControl[] = ["speed", "volume", "pitch", "variation"];
const STYLE_WORDS: Record<Exclude<OptionStyle, "auto">, string> = { friendly: "vc.tone.friendly", respectful: "vc.tone.respectful", quick: "vc.tone.quick", professional: "otp.style.professional", calm_caring: "otp.style.calm_caring", cheerful: "otp.style.cheerful", confident: "otp.style.confident" };
const field = "w-full min-h-11 rounded-md border border-edge bg-surface px-3 text-[15px] text-ink";

/**
 * "Adjust" beside a voice (owner, 2 Dec 2026: "fix the previews so that I can know how it speaks before the call"). Only the controls THIS voice has (C1's `controls`; docs/contracts/voice-options-preview.md), what it does not have in
 * plain words, ONE "Hear it" that plays a short SAMPLE OF THE REAL CALL with EVERY option as it stands (never only the last one changed), and "Use this voice" that saves exactly what was last heard (the API refuses anything else).
 * A change clears the sample: "Press Hear it to hear this setting". Sir and madam can be saved, with a plain warning that every caller will be called that. A chunk of its own, loaded only when someone presses Adjust. Nothing plays or loads before "Hear it".
 */
export default function VoiceAdjust({ words, voice, presets, hear, use, onClose }: { words: Words; voice: OptionVoice; presets: readonly OptionPreset[]; hear: HearOptions; use: UseOptions; onClose: () => void }) {
  const t = makeT(words);
  const controls = voice.controls;
  const [opts, setOpts] = React.useState<Options>(voice.savedOptions ?? {});
  const [heard, setHeard] = React.useState<{ preview: OptionsPreview; opts: Options } | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [saved, setSaved] = React.useState(false);
  const [busy, startBusy] = React.useTransition();
  const [src, setSrc] = React.useState<string | null>(null);
  const audio = React.useRef<HTMLAudioElement | null>(null);
  const run = React.useRef(0); // which press the answer that is coming back belongs to
  React.useEffect(
    () => () => {
      run.current += 1;
    },
    [],
  );
  React.useEffect(() => {
    if (!src) return;
    return () => URL.revokeObjectURL(src);
  }, [src]);
  if (!controls) return null;
  const upToDate = heard !== null && sameOptions(controls, heard.opts, opts);
  const change = (next: Options) => {
    setOpts(next);
    setSaved(false);
    setError(null);
    if (heard) {
      audio.current?.pause();
      setHeard(null); // a change clears the old sample: what was heard is not what is set now
      setSrc(null);
    }
  };
  const pressHear = () => {
    const mark = ++run.current;
    const asked = opts;
    setError(null);
    setSaved(false);
    startBusy(async () => {
      const out = await hear(saveOptions(controls, asked)).catch(() => ({ ok: false as const, error: "down" }));
      if (run.current !== mark) return;
      if (!out.ok) {
        setError(out.error);
        return;
      }
      const p = out.preview;
      // a blob: address, not a data: one: the page's media rule allows only this app's own address and blob: (lib/security/csp.ts)
      const url = URL.createObjectURL(new Blob([Uint8Array.from(atob(p.base64), (c) => c.charCodeAt(0))], { type: p.mime }));
      setHeard({ preview: p, opts: asked });
      setSrc(url);
      window.setTimeout(() => void audio.current?.play().catch(() => undefined), 0); // a phone may refuse to start by itself: the player is there to press
    });
  };
  const pressUse = () => {
    if (!heard || !upToDate) return;
    const mark = ++run.current;
    setError(null);
    startBusy(async () => {
      const out = await use(saveOptions(controls, heard.opts), heard.preview.previewId).catch(() => ({ ok: false as const, error: "down" }));
      if (run.current !== mark) return;
      if (out.ok) setSaved(true);
      else setError(out.error);
    });
  };
  const num = (k: NumberControl) => {
    const r = controls[k];
    if (!r) return null;
    const value = opts[k] ?? r.default;
    return (
      <div key={k} data-control={k} className="flex flex-col gap-1">
        <div className="flex items-baseline justify-between gap-3">
          <label htmlFor={`vo-${k}`} className="text-[15px] font-semibold text-ink">
            {t(`vo.${k}`)}
          </label>
          <output htmlFor={`vo-${k}`} aria-live="off" className="tabular-nums text-muted">
            {value}
          </output>
        </div>
        <input id={`vo-${k}`} type="range" min={r.min} max={r.max} step={r.step} value={value} disabled={busy} onChange={(e) => change({ ...opts, [k]: snap(Number(e.target.value), r) })} className="min-h-11 w-full accent-[var(--v2-ink)]" />
      </div>
    );
  };
  const none = (voice.noControls ?? []).filter((k) => !controls[k]);
  const notApplied = heard?.preview.notApplied ?? [];
  const errText = error ? (words[`vo.err.${error}`] ? t(`vo.err.${error}`) : t("vo.err.down")) : null;
  return (
    <section data-part="vo-adjust" data-voice={voice.id} aria-labelledby="vo-h" className="flex flex-col gap-4 rounded-xl border border-line bg-surface-2 p-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 id="vo-h" className="m-0 font-display text-[17px] font-bold text-ink">
            {t("vo.title", { name: voice.name })}
          </h3>
          <p className={fieldHelp}>{t("vo.intro")}</p>
        </div>
        <button type="button" onClick={onClose} className={btnQuiet}>
          {t("vo.close")}
        </button>
      </div>

      {presets.length > 0 ? (
        <div data-part="vo-presets" className="flex flex-wrap gap-2" role="group" aria-label={t("vo.presets")}>
          {presets.map((p) => (
            <button key={p.id} type="button" disabled={busy} onClick={() => change({ ...opts, ...p.options })} className={btnQuiet}>
              {p.name}
            </button>
          ))}
        </div>
      ) : null}

      {NUMBERS.map((k) => num(k))}

      {controls.address ? (
        <div data-control="address" className="flex flex-col gap-1">
          <label htmlFor="vo-address" className="text-[15px] font-semibold text-ink">
            {t("vo.address")}
          </label>
          <select id="vo-address" value={opts.address ?? "auto"} disabled={busy} onChange={(e) => change({ ...opts, address: e.target.value === "auto" ? null : (e.target.value as Address) })} className={field}>
            {controls.address.map((a) => (
              <option key={a} value={a}>
                {t(`vo.addr.${a}`)}
              </option>
            ))}
          </select>
          {opts.address === "sir" || opts.address === "madam" ? (
            <p data-part="vo-addr-warn" role="note" className={`${fieldHelp} m-0 font-medium text-ink`}>
              {t(`vo.addr.warn.${opts.address}`)}
            </p>
          ) : (
            <p data-part="vo-addr-help" className={`${fieldHelp} m-0`}>
              {t("vo.addr.auto.help")}
            </p>
          )}
        </div>
      ) : null}

      {controls.style ? (
        <div data-control="style" className="flex flex-col gap-1">
          <label htmlFor="vo-style" className="text-[15px] font-semibold text-ink">
            {t("vo.style")}
          </label>
          <select id="vo-style" value={opts.style ?? "auto"} disabled={busy} onChange={(e) => change({ ...opts, style: e.target.value === "auto" ? null : (e.target.value as OptionStyle) })} className={field}>
            {controls.style.map((s) => (
              <option key={s} value={s}>
                {s === "auto" ? t("vo.style.auto") : t(STYLE_WORDS[s])}
              </option>
            ))}
          </select>
        </div>
      ) : null}

      {none.length > 0 ? (
        <ul data-part="vo-none" className="m-0 flex list-none flex-col gap-0.5 p-0 text-sm text-muted">
          {none.map((k) => (
            <li key={k}>{t(`vo.no.${k}`)}</li>
          ))}
        </ul>
      ) : null}

      <div className="flex flex-wrap items-center gap-3">
        <button type="button" data-part="vo-hear" disabled={busy} onClick={pressHear} className={`${btnMain} inline-flex items-center gap-1.5`}>
          {busy && !saved ? <Loader2 className="size-4 animate-spin" aria-hidden="true" /> : null}
          {busy ? t("vo.hearing") : t("vo.hear")}
        </button>
        <button type="button" data-part="vo-reset" disabled={busy || Object.keys(opts).length === 0} onClick={() => change({})} className={btnQuiet}>
          {t("vo.reset")}
        </button>
      </div>

      <div aria-live="polite" className="flex flex-col gap-3">
        {heard === null && !busy && !errText ? (
          <p data-part="vo-stale" className="m-0 text-sm text-muted">
            {t("vo.stale")}
          </p>
        ) : null}
        {errText ? (
          <p role="alert" data-part="vo-error" className={`${alertBox} m-0`}>
            {errText}
          </p>
        ) : null}
        {heard && src ? (
          <div data-part="vo-sample" className="flex flex-col gap-2">
            <p className="m-0 text-sm text-muted">{t("vo.sample", { name: voice.name })}</p>
            <audio ref={audio} controls src={src} preload="auto" className="w-full" />
            {notApplied.length > 0 ? (
              <p data-part="vo-notapplied" className="m-0 text-sm text-muted">
                {t("vo.notapplied", { what: notApplied.map((k) => (words[`vo.${k}`] ? t(`vo.${k}`) : k).toLowerCase()).join(", ") })}
              </p>
            ) : null}
            {heard.preview.script.length > 0 ? (
              <ol data-part="vo-script" aria-label={t("vo.script")} className="m-0 flex list-none flex-col gap-1.5 p-0 text-[14px] leading-snug">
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
        <button type="button" data-part="vo-use" disabled={busy || !upToDate} onClick={pressUse} className={btnMain}>
          {upToDate ? t("vo.use") : t("vo.use.first")}
        </button>
        {saved ? (
          <p role="status" data-part="vo-saved" className={`${okBox} m-0`}>
            {t("vo.used", { name: voice.name })}
          </p>
        ) : null}
      </div>
    </section>
  );
}

