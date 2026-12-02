"use client";

import { Loader2 } from "lucide-react"; // (no Play icon here: a third importer of it made the bundler move it into another chunk and the shared chunks of other pages grew by a few bytes)
import * as React from "react";

import { STEP_WORD, sameOptions, saveOptions, stepOf, stepsFor, type Address, type NumberControl, type OptionPreset, type OptionStyle, type OptionVoice, type Options, type OptionsPreview } from "@/lib/voice-picker/options";

import { alertBox, btnMain, btnQuiet, fieldHelp, okBox } from "../ui";
import { makeT, type Words } from "../words";

export type HearOptions = (options: Record<string, unknown>) => Promise<{ ok: true; preview: OptionsPreview } | { ok: false; error: string }>;
export type UseOptions = (options: Record<string, unknown>, heard: string) => Promise<{ ok: true } | { ok: false; error: string }>;

const MAIN: readonly NumberControl[] = ["speed", "volume"];
const MORE: readonly NumberControl[] = ["pitch", "variation"];
const STYLE_WORDS: Record<Exclude<OptionStyle, "auto">, string> = { friendly: "vc.tone.friendly", respectful: "vc.tone.respectful", quick: "vc.tone.quick", professional: "otp.style.professional", calm_caring: "otp.style.calm_caring", cheerful: "otp.style.cheerful", confident: "otp.style.confident" };

/** One choice among several: the chosen one is FILLED and has a tick (never colour alone), at least 44 px high, so it reads at 360 px and under a thumb. */
function Choice({ on, label, onClick, disabled }: { on: boolean; label: string; onClick: () => void; disabled: boolean }) {
  return (
    <button type="button" role="radio" aria-checked={on} disabled={disabled} onClick={onClick} className={`min-h-[44px] rounded-md border px-2 py-1 text-[14px] font-semibold leading-tight disabled:opacity-60 ${on ? "border-ink bg-ink text-bg" : "border-edge bg-surface text-ink hover:bg-surface-2"}`}>
      {on ? <span aria-hidden="true">✓ </span> : null}
      {label}
    </button>
  );
}

/**
 * "Adjust" beside a voice (owner, 2 Dec 2026: "fix the previews so that I can know how it speaks before the call"; later: simpler, buttons instead of sliders). Only the controls THIS voice has (C1's `controls`;
 * docs/contracts/voice-options-preview.md), each a row of BUTTONS with fixed steps (lib/voice-picker/options.ts STEPS: the same numbers every time, so a repeat is a cache hit); what the voice does not have in plain words;
 * ONE "Hear it" that plays a short SAMPLE OF THE REAL CALL with EVERY option as it stands (never only the last one changed); and "Use this voice" that saves exactly what was last heard (the API refuses anything else).
 * A change clears the sample: "Press Hear it to hear this setting". Sir and madam can be saved, with a plain warning that every caller will be called that. A chunk of its own, loaded only when someone presses Adjust.
 * Nothing plays or loads before "Hear it".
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
  // a preset FILLS the controls: the numbers it names, Normal for every number it does not name (C1: an absent key = Normal), and its style; the address is the person's own and is left alone.
  // Its numbers are the ones for THIS voice's provider; with no provider known (or none for it) there is nothing to fill, so the preset is not drawn.
  const presetOptions = (p: OptionPreset): Options | null => (p.byProvider ? (voice.provider ? (p.byProvider[voice.provider] ?? null) : null) : (p.options ?? null));
  const filled = (p: OptionPreset): Options | null => {
    const o = presetOptions(p);
    if (!o) return null;
    const out: Options = {};
    for (const k of ["speed", "volume", "pitch", "variation"] as const) if (controls[k]) out[k] = o[k] ?? null;
    if (controls.style) out.style = o.style ?? null;
    return out;
  };
  const presetOn = (p: OptionPreset) => {
    const f = filled(p);
    return f !== null && (Object.entries(f) as [keyof Options, unknown][]).every(([k, v]) => (opts[k] ?? null) === (v ?? null));
  };
  const shownPresets = presets.filter((p) => filled(p) !== null).slice(0, 3);
  const row = (k: NumberControl) => {
    const r = controls[k];
    if (!r) return null;
    const chosen = stepOf(k, r, opts[k]);
    const steps = stepsFor(k, r);
    const cols = steps.length >= 5 ? "grid-cols-3 sm:grid-cols-5" : steps.length === 3 ? "grid-cols-3" : "grid-cols-2"; // five buttons wrap 3 + 2 on a phone: one row of five is too narrow for the words at 360 px
    return (
      <div key={k} data-control={k} className="flex flex-col gap-1.5">
        <p id={`vo-${k}`} className="m-0 text-[15px] font-semibold text-ink">
          {t(`vo.${k}`)}
        </p>
        <div role="radiogroup" aria-labelledby={`vo-${k}`} className={`grid ${cols} gap-1.5`}>
          {steps.map((s) => (
            <Choice key={s.id} on={chosen === s.id} disabled={busy} label={STEP_WORD[s.id] ? t(STEP_WORD[s.id]) : (s.label ?? s.id)} onClick={() => change({ ...opts, [k]: s.value })} />
          ))}
        </div>
      </div>
    );
  };
  const none = (voice.noControls ?? []).filter((k) => !controls[k]);
  const more = MORE.filter((k) => controls[k]);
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

      {shownPresets.length > 0 ? (
        <div data-part="vo-presets" className="flex flex-col gap-1.5">
          <p id="vo-presets-h" className="m-0 flex flex-wrap items-baseline gap-2 text-[15px] font-semibold text-ink">
            {t("vo.presets")}
            <b data-part="vo-presets-badge" className="text-sm font-semibold text-brand-text">
              {t("vc.tuned")}
            </b>
          </p>
          <div role="radiogroup" aria-labelledby="vo-presets-h" className="grid grid-cols-3 gap-1.5">
            {shownPresets.map((p) => (
              <Choice key={p.id} on={presetOn(p)} disabled={busy} label={p.name} onClick={() => change({ ...opts, ...filled(p) })} />
            ))}
          </div>
        </div>
      ) : null}

      {MAIN.map((k) => row(k))}

      {controls.address ? (
        <div data-control="address" className="flex flex-col gap-1.5">
          <p id="vo-address" className="m-0 text-[15px] font-semibold text-ink">
            {t("vo.address")}
          </p>
          <div role="radiogroup" aria-labelledby="vo-address" className="grid grid-cols-2 gap-1.5">
            {controls.address.map((a) => (
              <Choice key={a} on={(opts.address ?? "auto") === a} disabled={busy} label={t(`vo.addr.${a}`)} onClick={() => change({ ...opts, address: a === "auto" ? null : (a as Address) })} />
            ))}
          </div>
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
        <div data-control="style" className="flex flex-col gap-1.5">
          <p id="vo-style" className="m-0 text-[15px] font-semibold text-ink">
            {t("vo.style")}
          </p>
          <div role="radiogroup" aria-labelledby="vo-style" className="flex flex-wrap gap-1.5">
            {controls.style.map((s) => (
              <Choice key={s} on={(opts.style ?? "auto") === s} disabled={busy} label={s === "auto" ? t("vo.style.auto") : t(STYLE_WORDS[s])} onClick={() => change({ ...opts, style: s === "auto" ? null : s })} />
            ))}
          </div>
        </div>
      ) : null}

      {more.length > 0 ? (
        <details data-part="vo-more" className="rounded-md border border-line bg-surface px-3">
          <summary className="flex min-h-11 cursor-pointer list-none items-center text-[15px] font-semibold text-ink">{t("vo.more")}</summary>
          <div className="flex flex-col gap-4 pb-3">{more.map((k) => row(k))}</div>
        </details>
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
