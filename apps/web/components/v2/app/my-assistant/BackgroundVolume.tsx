"use client";

import * as React from "react";

import { backgroundAddress } from "@/lib/browser-voice/background";
import { browserContext, playBed, type BedPlayer } from "@/lib/talk-training/bed-player";
import type { BackgroundVolumeState } from "@/lib/talk-training/speaks";

import { btnMain, btnQuiet, fieldHelp } from "../ui";
import { makeT, type Words } from "../words";

const loopName = (sampleUrl: string | null): string | null => /\/background-samples\/([a-z0-9_]{1,40})\.mp3$/.exec(sampleUrl ?? "")?.[1] ?? null;

/**
 * How loud the background sound is behind the assistant on a call (owner, 1 Dec 2026). Drawn only when the API sends a level, and not while the background is off. A native slider (arrow keys, and its value is said in words), "Hear it" plays
 * the chosen background ALONE at exactly that level (moving the slider changes what is playing), and nothing is saved until "Save". "Usual level" goes back to the API's own.
 * The parent gives it `key` = the background and the saved level, so another background or a new saved level starts afresh (and stops the sound).
 */
export function BackgroundVolume({ words, volume, sampleUrl, canEdit, saving, onSave, make = browserContext }: { words?: Words; volume: BackgroundVolumeState; sampleUrl: string | null; canEdit: boolean; saving: boolean; onSave: (db: number | null) => void; make?: typeof browserContext }) {
  const t = makeT(words);
  const id = React.useId();
  const [db, setDb] = React.useState(volume.value);
  const [state, setState] = React.useState<"idle" | "loading" | "playing" | "failed">("idle");
  const player = React.useRef<BedPlayer | null>(null);
  const turn = React.useRef(0);
  const stop = React.useCallback(() => {
    turn.current += 1;
    player.current?.stop();
    player.current = null;
    setState("idle");
  }, []);
  React.useEffect(() => () => {
    turn.current += 1;
    player.current?.stop();
  }, []);
  const name = loopName(sampleUrl);
  const hear = () => {
    if (state !== "idle" && state !== "failed") return stop();
    const url = name ? backgroundAddress(window.location.pathname, name) : null;
    const context = url ? make() : null; // made in the tap itself, before anything is waited for
    if (!url || !context) return setState("failed");
    const mine = ++turn.current;
    setState("loading");
    void playBed(context, url, db).then((started) => {
      if (turn.current !== mine) return started?.stop();
      player.current = started;
      setState(started ? "playing" : "failed");
    });
  };
  const move = (next: number) => {
    setDb(next);
    player.current?.setLevel(next);
  };
  const said = db === volume.def ? t("vc.bgv.usual") : t(db < volume.def ? "vc.bgv.softer" : "vc.bgv.stronger", { n: Math.abs(db - volume.def) });
  const on = state === "playing" || state === "loading";
  return (
    <div data-part="vc-bg-volume" className="mt-3 flex max-w-sm flex-col gap-2 border-t border-line pt-3">
      <label htmlFor={id} className="text-[15px] font-semibold text-ink">{t("vc.bgv.t")}</label>
      <input
        id={id}
        type="range"
        min={volume.min}
        max={volume.max}
        step={1}
        value={db}
        disabled={!canEdit}
        aria-valuetext={said}
        aria-describedby={`${id}-said`}
        onChange={(e) => move(Number(e.target.value))}
        className="min-h-11 w-full accent-[var(--v2-ink)]"
      />
      <div aria-hidden="true" className="flex justify-between gap-3 text-sm text-muted">
        <span>{t("vc.bgv.quieter")}</span>
        <span>{t("vc.bgv.louder")}</span>
      </div>
      <p id={`${id}-said`} data-part="vc-bg-level" className="m-0 text-[15px] text-ink">{said}</p>
      <div className="flex flex-wrap items-center gap-2">
        {name ? (
          <button type="button" aria-pressed={on} onClick={hear} data-part="vc-bg-hear" className={btnQuiet}>
            {t(on ? "vt.stop" : "vt.play")}
          </button>
        ) : null}
        {canEdit ? (
          <>
            <button type="button" disabled={saving || db === volume.value} onClick={() => onSave(db)} data-part="vc-bg-save" className={btnMain}>{t("vc.bgv.save")}</button>
            {volume.saved ? (
              <button type="button" disabled={saving} onClick={() => onSave(null)} data-part="vc-bg-reset" className={btnQuiet}>{t("vc.bgv.reset")}</button>
            ) : null}
          </>
        ) : null}
      </div>
      {state === "failed" ? <p role="alert" className="m-0 text-sm text-ink">{t("vc.bgv.err")}</p> : null}
      <p className={`${fieldHelp} mt-0`}>{t("vc.bgv.d")}</p>
    </div>
  );
}
