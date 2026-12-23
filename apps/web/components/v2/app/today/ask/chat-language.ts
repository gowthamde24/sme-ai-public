"use client";

import { useCallback, useSyncExternalStore } from "react";

import { type VoiceLang } from "@/lib/browser-voice/langs";
import { LAUNCH_LANGS } from "@/lib/launch-langs";

/**
 * The language pill of the chat bar (owner 31 Oct): Auto, or one of the six languages the voice speaks. It starts on Auto (owner, 4 Nov) and is remembered for the person, per workspace (in the profile, and in this browser).
 * It decides what is SENT: the language the assistant answers and speaks in (`reply`), and the language the recogniser is pinned to (`stt`: the words of Telugu, Hindi, Kannada ... come in their script from the first one; Auto = no pin, the API
 * detects it as before). Dictation, Live talk and the sheet on a phone all read the same choice.
 */
export type ChatLang = "auto" | VoiceLang;
/**
 * The pill's options, in the owner's order, each in its own script (Auto is worded by the dictionary): Auto and the four launch languages of the ONE shared list (lib/languages.ts `LAUNCH_LANGS`). Tamil, Malayalam and Marathi are paused (owner,
 * 9 Nov 2026; found again in the live app 23 Dec): never offered here. A choice of one of them saved before (this browser or the profile) is read as Auto.
 */
const NATIVE: Record<(typeof LAUNCH_LANGS)[number], string> = { te: "తెలుగు", en: "English", hi: "हिंदी", kn: "ಕನ್ನಡ" };
const PILL_ORDER = ["te", "en", "hi", "kn"] as const satisfies readonly (typeof LAUNCH_LANGS)[number][];
export const CHAT_LANGS: readonly { code: ChatLang; native: string | null }[] = [{ code: "auto", native: null }, ...PILL_ORDER.filter((l) => (LAUNCH_LANGS as readonly string[]).includes(l)).map((code) => ({ code, native: NATIVE[code] }))];
/** A value the pill may hold: Auto or a launch language; anything else (a paused language, an old or unknown word) is not a choice. */
export const isPillLang = (v: unknown): v is ChatLang => v === "auto" || (typeof v === "string" && (LAUNCH_LANGS as readonly string[]).includes(v));
export type ChatLanguage = { pill: ChatLang; /** The language to answer and speak in (Auto: the app's). */ reply: VoiceLang; /** The language to pin the recogniser to; null = detect (Auto). */ stt: VoiceLang | null };

/** What a chat that has no pill (a test, an old call site) sends: the app language for the voice, the recogniser on detect. */
export const plainLanguage = (appLang: VoiceLang): ChatLanguage => ({ pill: "auto", reply: appLang, stt: null });
export const resolveLanguage = (pill: ChatLang, appLang: VoiceLang): ChatLanguage => (pill === "auto" ? plainLanguage(appLang) : { pill, reply: pill, stt: pill });

const KEY = "sme_chat_lang";
/** The browser's copy of the choice is kept PER WORKSPACE (owner, 4 Nov: switching workspaces keeps each one's own language; a pick in one must not follow you into another). `scope` names the workspace; none = the old shared key. */
const keyOf = (scope: string | null) => (scope ? `${KEY}:${scope}` : KEY);
const listeners = new Set<() => void>();
const read = (key: string): ChatLang | null => {
  try {
    const v = window.localStorage.getItem(key);
    return v === null ? null : isPillLang(v) ? v : "auto"; // a paused language chosen before falls back to Auto
  } catch {
    return null; // storage blocked: the pill follows the app language and forgets on reload
  }
};
const memory = new Map<string, ChatLang>(); // when storage cannot be written, the choice still holds for this visit
const subscribe = (l: () => void) => {
  listeners.add(l);
  const onStorage = (e: StorageEvent) => (e.key === KEY || e.key?.startsWith(`${KEY}:`)) && l();
  window.addEventListener("storage", onStorage);
  return () => {
    listeners.delete(l);
    window.removeEventListener("storage", onStorage);
  };
};

/** The chat's language choice: the pill's value, a setter that remembers it, and what to send. `scope` = the workspace (its id or address), so each workspace keeps its own choice. */
export function useChatLanguage(appLang: VoiceLang, saved: string | null = null, remember?: (l: ChatLang) => void, scope: string | null = null): ChatLanguage & { set: (l: ChatLang) => void } {
  const key = keyOf(scope);
  const snapshot = useCallback((): ChatLang | null => read(key) ?? memory.get(key) ?? null, [key]);
  const stored = useSyncExternalStore(subscribe, snapshot, () => null);
  const fromProfile: ChatLang | null = saved === null ? null : isPillLang(saved) ? saved : "auto";
  const set = useCallback((l: ChatLang) => {
    try {
      window.localStorage.setItem(key, l);
      memory.delete(key);
    } catch {
      memory.set(key, l); // blocked: it holds for this visit only
    }
    listeners.forEach((f) => f());
    remember?.(l); // and the person's profile keeps it (best effort)
  }, [remember, key]);
  // what the person chose in this browser now (in THIS workspace); else what their profile in this workspace says; else Auto (never chosen = auto, as the profile column says; owner, 4 Nov)
  const pill = stored ?? fromProfile ?? "auto";
  return { ...resolveLanguage(pill, appLang), set };
}
