"use client";

import { Loader2 } from "lucide-react"; // (no Play icon here: a third importer of it made the bundler move it into another chunk and the shared chunks of other pages grew by a few bytes)
import * as React from "react";

import { STEP_WORD, sameOptions, saveOptions, stepOf, stepsFor, type Address, type NumberControl, type OptionPreset, type OptionStyle, type OptionVoice, type Options, type OptionsPreview, type Step } from "@/lib/voice-picker/options";

import { alertBox, btnMain, btnQuiet, fieldHelp, okBox } from "../ui";
import { makeT, type Words } from "../words";

export type HearOptions = (options: Record<string, unknown>) => Promise<{ ok: true; preview: OptionsPreview } | { ok: false; error: string }>;
export type UseOptions = (options: Record<string, unknown>, heard: string) => Promise<{ ok: true } | { ok: false; error: string }>;

const STYLE_WORDS: Record<Exclude<OptionStyle, "auto">, string> = { friendly: "vc.tone.friendly", respectful: "vc.tone.respectful", quick: "vc.tone.quick", professional: "otp.style.professional", calm_caring: "otp.style.calm_caring", cheerful: "otp.style.cheerful", confident: "otp.style.confident" };

/** One choice among several: the chosen one has the app's soft brand tint, a brand border and a tick (never colour alone; owner 5 Dec: no heavy black fills), at least 44 px high, so it reads at 360 px and under a thumb. */
function Choice({ on, label, onClick, disabled }: { on: boolean; label: string; onClick: () => void; disabled: boolean }) {
  return (
    <button type="button" role="radio" aria-checked={on} disabled={disabled} onClick={onClick} className={`min-h-[44px] rounded-md border px-2 py-1 text-[14px] font-semibold leading-tight disabled:opacity-60 ${on ? "border-brand-edge bg-brand-bg text-brand-text" : "border-line bg-surface text-ink hover:bg-surface-2"}`}>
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
  // the panel is opened INLINE under its voice: focus moves into it (without scrolling the page: the voice the person pressed stays where it was)
  const root = React.useRef<HTMLElement | null>(null);
  React.useEffect(() => {
    root.current?.focus({ preventScroll: true });
  }, []);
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
  // ONE number row: the buttons of the steps it is given; the chosen one is filled (the nearest step of an old saved value)
  const numberRow = (k: NumberControl, id: string, title: string, list: readonly Step[], wordOf: (s: Step) => string) => {
    const r = controls[k];
    if (!r || list.length === 0) return null;
    const chosen = stepOf(k, r, opts[k]);
    return (
      <div key={id} data-control={k} data-row={id} className="flex flex-col gap-1.5">
        <p id={`vo-${id}`} className="m-0 text-[15px] font-semibold text-ink">
          {title}
        </p>
        <div role="radiogroup" aria-labelledby={`vo-${id}`} className={`grid gap-1.5 ${list.length >= 3 ? "grid-cols-3" : "grid-cols-2"}`}>
          {list.map((x) => (
            <Choice key={x.id} on={chosen === x.id} disabled={busy} label={wordOf(x)} onClick={() => change({ ...opts, [k]: x.value })} />
          ))}
        </div>
      </div>
    );
  };
  const stepWord = (x: Step) => (STEP_WORD[x.id] ? t(STEP_WORD[x.id]) : (x.label ?? x.id));
  // SPEED: three buttons on the first level (Slower, Normal, Faster: the steps just below and above Normal); a voice with five steps keeps the two outer ones (Very slow, Very fast) under More
  const sr = controls.speed;
  const sorted = sr ? [...stepsFor("speed", sr)].sort((x, y) => (x.value ?? sr.default) - (y.value ?? sr.default)) : [];
  const at = sorted.findIndex((x) => x.value === null);
  const speedMain = at >= 0 ? sorted.slice(Math.max(0, at - 1), at + 2) : sorted;
  const speedOuter = at >= 0 ? [...sorted.slice(0, Math.max(0, at - 1)), ...sorted.slice(at + 2)] : [];
  const speedWord = (x: Step) => (x.value === null ? t("vo.step.normal") : x.value < (sr?.default ?? 1) ? t("vo.speed.slower") : t("vo.speed.faster"));
  const outerWord = (x: Step) => (x.value !== null && x.value < (sr?.default ?? 1) ? t("vo.step.slowest") : t("vo.step.fastest"));
  const hasMore = Boolean(controls.volume || controls.style || controls.pitch || controls.variation || speedOuter.length > 0 || (voice.noControls ?? []).includes("volume"));
  const notApplied = heard?.preview.notApplied ?? [];
  const errText = error ? (words[`vo.err.${error}`] ? t(`vo.err.${error}`) : t("vo.err.down")) : null;
  return (
    <section ref={root} tabIndex={-1} data-part="vo-adjust" data-voice={voice.id} aria-labelledby="vo-h" className="flex flex-col gap-4 rounded-xl border border-line bg-surface-2 p-4 outline-none focus-visible:ring-2 focus-visible:ring-[var(--v2-ink)]">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 id="vo-h" className="m-0 font-display text-[17px] font-bold text-ink">
            {t("vo.title", { name: voice.name })}
          </h3>
        </div>
        <button type="button" onClick={onClose} className={btnQuiet}>
          {t("vo.close")}
        </button>
      </div>

      {shownPresets.length > 0 ? (
        <div data-part="vo-presets" className="flex flex-col gap-1.5">
          <p id="vo-presets-h" className="m-0 text-[15px] font-semibold text-ink">
            {t("vo.presets")}
          </p>
          <div role="radiogroup" aria-labelledby="vo-presets-h" className="grid grid-cols-3 gap-1.5">
            {shownPresets.map((p) => (
              <Choice key={p.id} on={presetOn(p)} disabled={busy} label={p.name} onClick={() => change({ ...opts, ...filled(p) })} />
            ))}
          </div>
        </div>
      ) : null}

      {numberRow("speed", "speed", t("vo.speed"), speedMain, speedWord)}

      {controls.address ? (
        <div data-control="address" data-row="address" className="flex flex-col gap-1.5">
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

      {hasMore ? (
        <details data-part="vo-more" className="rounded-md border border-line bg-surface px-3">
          <summary className="flex min-h-11 cursor-pointer list-none items-center text-[15px] font-semibold text-ink">{t("vo.more")}</summary>
          <div className="flex flex-col gap-4 pb-3">
            {numberRow("volume", "volume", t("vo.volume"), controls.volume ? stepsFor("volume", controls.volume) : [], stepWord)}
            {!controls.volume && (voice.noControls ?? []).includes("volume") ? (
              <p data-part="vo-none" className="m-0 text-sm text-muted">
                {t("vo.no.volume")}
              </p>
            ) : null}
            {controls.style ? (
              <div data-control="style" data-row="style" className="flex flex-col gap-1.5">
                <p id="vo-style" className="m-0 text-[15px] font-semibold text-ink">
                  {t("vo.style")}
                </p>
                <p data-part="vo-tone-help" className={`${fieldHelp} m-0`}>
                  {t("vo.style.help")}
                </p>
                <div role="radiogroup" aria-labelledby="vo-style" className="flex flex-col gap-1.5">
                  {controls.style.map((x) => {
                    const on = (opts.style ?? "auto") === x;
                    return (
                      <button key={x} type="button" role="radio" aria-checked={on} disabled={busy} onClick={() => change({ ...opts, style: x === "auto" ? null : x })} className={`flex min-h-[44px] flex-col items-start rounded-md border px-3 py-1.5 text-left disabled:opacity-60 ${on ? "border-brand-edge bg-brand-bg text-brand-text" : "border-line bg-surface text-ink hover:bg-surface-2"}`}>
                        <span data-part="vo-tone-name" className="text-[14px] font-semibold leading-tight">
                          {on ? <span aria-hidden="true">✓ </span> : null}
                          {x === "auto" ? t("vo.style.auto") : t(STYLE_WORDS[x])}
                        </span>
                        <span className={`text-[13px] leading-snug ${on ? "text-brand-text" : "text-muted"}`}>{t(`vo.style.d.${x}`)}</span>
                      </button>
                    );
                  })}
                </div>
              </div>
            ) : null}
            {numberRow("speed", "speed-outer", t("vo.speed.outer"), speedOuter, outerWord)}
            {numberRow("pitch", "pitch", t("vo.pitch"), controls.pitch ? stepsFor("pitch", controls.pitch) : [], stepWord)}
            {numberRow("variation", "variation", t("vo.variation"), controls.variation ? stepsFor("variation", controls.variation) : [], stepWord)}
          </div>
        </details>
      ) : null}

      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-3">
          <button type="button" data-part="vo-hear" disabled={busy} onClick={pressHear} className={`${btnMain} inline-flex items-center gap-1.5`}>
            {busy && !saved ? <Loader2 className="size-4 animate-spin" aria-hidden="true" /> : null}
            {busy ? t("vo.hearing") : t("vo.hear")}
          </button>
          {Object.keys(opts).length > 0 ? (
            <button type="button" data-part="vo-reset" disabled={busy} onClick={() => change({})} className={btnQuiet}>
              {t("vo.reset")}
            </button>
          ) : null}
        </div>
        <p data-part="vo-hear-note" className="m-0 text-sm text-muted">
          {t("vo.hear.note")}
        </p>
      </div>

      <div aria-live="polite" className="flex flex-col gap-3">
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
        <button type="button" data-part="vo-use" disabled={busy || !upToDate} onClick={pressUse} className={`${btnMain} disabled:!border-edge disabled:!bg-surface-2 disabled:!text-muted disabled:!opacity-100`}>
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
