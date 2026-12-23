"use client";

import * as React from "react";

import { NOTHING, readTyped, typedKey, typeLanguage, typeText, watchTyped } from "@/lib/chats/typed-store";

/** The words and the language in the reply box of this chat, for this person (lib/chats/typed-store.ts): every box that shows this chat reads the same ones. */
export function useTyped(userId: string, leadId: string) {
  const key = typedKey(userId, leadId);
  const now = React.useSyncExternalStore(watchTyped, () => readTyped(key), () => NOTHING);
  const setText = React.useCallback((v: string) => typeText(key, v), [key]);
  const setLanguage = React.useCallback((v: string) => typeLanguage(key, v), [key]);
  return { key, text: now.text, setText, language: now.language, setLanguage };
}
