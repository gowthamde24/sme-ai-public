"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { fetchSample } from "@/lib/site/sample-fetch";
import { createSamplePlayer, silentModeMayMute, type SamplePlayer } from "@/lib/site/sample-player";

import { PLAYING_EVENT } from "./events";

export type SampleState = { id: string | null; mode: "idle" | "loading" | "playing" | "paused" | "ended" | "failed"; at: number; mayMute: boolean };
const IDLE: SampleState = { id: null, mode: "idle", at: 0, mayMute: false };

/**
 * One sample at a time for the hero card and the business panel: fetched for the press (lib/site/sample-fetch.ts: no address of a file is in the page), played from memory (lib/site/sample-player.ts), nothing loaded before
 * a tap. A pause keeps its place. A press made while another is still loading wins.
 */
export function useSample(): { state: SampleState; toggle: (id: string) => void; stop: () => void } {
  const [state, setState] = useState<SampleState>(IDLE);
  const player = useRef<SamplePlayer | null>(null);
  const loaded = useRef<{ id: string; buffer: AudioBuffer } | null>(null);
  const turn = useRef(0);
  const asking = useRef<AbortController | null>(null);
  const me = useRef<symbol>(Symbol("sample"));
  const live = useRef<SampleState>(IDLE);
  const put = useCallback((next: SampleState) => {
    live.current = next;
    setState(next);
  }, []);
  const device = useCallback(
    (): SamplePlayer =>
      (player.current ??= createSamplePlayer((at) => put({ ...live.current, mode: "paused", at }))),
    [put],
  );
  const drop = useCallback(() => {
    turn.current += 1;
    asking.current?.abort();
    asking.current = null;
  }, []);
  const stop = useCallback(() => {
    drop();
    player.current?.stop();
    put(IDLE);
  }, [drop, put]);
  useEffect(() => {
    const self = me.current;
    const other = (e: Event) => {
      if ((e as CustomEvent<symbol>).detail !== self && (live.current.mode === "playing" || live.current.mode === "loading")) {
        drop();
        const at = player.current?.stop() ?? 0;
        put({ ...live.current, mode: "paused", at });
      }
    };
    window.addEventListener(PLAYING_EVENT, other);
    return () => {
      window.removeEventListener(PLAYING_EVENT, other);
      drop();
      player.current?.close();
      player.current = null;
    };
  }, [drop, put]);
  const playing = state.mode === "playing";
  useEffect(() => {
    if (!playing) return;
    const tick = window.setInterval(() => put({ ...live.current, at: player.current?.position() ?? 0 }), 200);
    return () => window.clearInterval(tick);
  }, [playing, put]);
  const toggle = useCallback(
    (id: string) => {
      const now = live.current;
      const here = now.id === id ? now.mode : "idle";
      if (here === "loading") return stop();
      if (here === "playing") return put({ ...now, mode: "paused", at: device().stop() });
      const from = here === "paused" ? now.at : 0;
      const kept = loaded.current?.id === id ? loaded.current.buffer : null;
      drop();
      device().stop();
      const mine = turn.current;
      const fail = () => {
        if (mine === turn.current) put({ id, mode: "failed", at: 0, mayMute: false });
      };
      if (!device().unlock()) return fail(); // inside the tap: iPhone Safari starts sound only from one
      window.dispatchEvent(new CustomEvent(PLAYING_EVENT, { detail: me.current }));
      const mayMute = silentModeMayMute();
      put({ id, mode: "loading", at: from, mayMute });
      void (async () => {
        try {
          let sound: ArrayBuffer | AudioBuffer | null = kept;
          if (!sound) {
            asking.current = new AbortController();
            sound = await fetchSample(id, asking.current.signal);
          }
          if (mine !== turn.current) return;
          const buffer = await device().play(sound, from, () => put({ id, mode: "ended", at: 0, mayMute }), () => mine === turn.current);
          if (mine !== turn.current) return;
          if (!buffer) return fail();
          loaded.current = { id, buffer };
          put({ id, mode: "playing", at: from, mayMute });
        } catch {
          fail();
        }
      })();
    },
    [device, drop, put, stop],
  );
  return { state, toggle, stop };
}
