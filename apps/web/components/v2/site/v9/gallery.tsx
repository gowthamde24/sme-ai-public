"use client";

import { useEffect, useRef, useState } from "react";

import { GALLERY_LANGS, GALLERY_LANG_NAMES, GALLERY_PATH, parseGallery, type GalleryLang, type GalleryVoice } from "@/lib/site/voice-gallery-types";
import liveLanguages from "@/lib/site/live-languages.json";

export type GalleryWords = { open: string; close: string; label: string; tag: string; play: string; stop: string; lang: string; female: string; male: string; loading: string; failed: string; failedOne: string };

/** Points the one sound element at a voice. */
function load(el: HTMLAudioElement, src: string, ended: () => void, error: () => void): void {
  el.pause();
  el.src = src;
  el.onended = ended;
  el.onerror = error;
}

/**
 * The voices, one language at a time. Every card is marked as an AI-generated scripted demo. One sound element for all of them, made at the first press: nothing is fetched before Play, nothing plays by itself, one at a time. There are
 * no browser audio controls, so no download control.
 */
export function Gallery({ words, first }: { words: GalleryWords; first: string }) {
  const [voices, setVoices] = useState<GalleryVoice[] | null | "failed">(null);
  const [lang, setLang] = useState<GalleryLang | null>(null);
  const [playing, setPlaying] = useState<string | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const audio = useRef<HTMLAudioElement | null>(null);
  useEffect(() => {
    let live = true;
    void fetch(`${GALLERY_PATH}/manifest.json`)
      .then(async (r) => (r.ok ? parseGallery(await r.json()) : []))
      .catch(() => [])
      .then((list) => {
        if (live) setVoices(list.length > 0 ? list : "failed");
      });
    return () => {
      live = false;
      audio.current?.pause();
    };
  }, []);

  if (voices === null) return <p className="smp-label" role="status">{words.loading}</p>;
  if (voices === "failed") return <p className="smp-failed" role="alert">{words.failed}</p>;
  // only the languages served for real calls (planner, 24 Dec 2026; lib/site/live-languages.json)
  const languages = GALLERY_LANGS.filter((l) => (liveLanguages.live as readonly string[]).includes(l) && voices.some((v) => v.language === l));
  const shown = lang ?? (languages as readonly string[]).find((l) => l === first) ?? languages[0];

  const stop = () => {
    audio.current?.pause();
    setPlaying(null);
  };
  const toggle = (v: GalleryVoice) => {
    if (playing === v.id) return stop();
    let el = audio.current;
    if (!el) {
      el = new Audio();
      el.preload = "none";
      audio.current = el;
    }
    load(el, v.src, () => setPlaying(null), () => {
      setPlaying(null);
      setFailed(v.id);
    });
    setFailed(null);
    setPlaying(v.id);
    void el.play()?.catch(() => {
      setPlaying(null);
      setFailed(v.id);
    });
  };

  return (
    <>
      <p className="smp-label">{words.label}</p>
      <div className="vg-langs" role="group" aria-label={words.lang}>
        {languages.map((l) => (
          <button key={l} type="button" className="vg-lang" aria-pressed={l === shown} lang={l} onClick={() => { stop(); setLang(l); }}>
            {GALLERY_LANG_NAMES[l]}
          </button>
        ))}
      </div>
      <ul className="vg-list">
        {voices.filter((v) => v.language === shown).map((v) => (
          <li key={v.id} className="vg-item" data-voice={v.id}>
            <button type="button" className="smp-btn" aria-label={`${playing === v.id ? words.stop : words.play}: ${v.name}`} onClick={() => toggle(v)}>
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d={playing === v.id ? "M7 5h4v14H7zM13 5h4v14h-4z" : "M8 5l11 7-11 7z"} /></svg>
            </button>
            <span className="vg-text">
              <b>{v.name}</b>
              <span>{v.gender === "female" ? words.female : words.male}</span>
              <small>{words.tag}</small>
              {failed === v.id ? <span className="smp-failed" role="alert">{words.failedOne}</span> : null}
            </span>
          </li>
        ))}
      </ul>
    </>
  );
}
