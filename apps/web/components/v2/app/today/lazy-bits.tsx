"use client";

import dynamic from "next/dynamic";

/**
 * Parts of Today's cards that only some cards draw, as chunks of their own so Today's first load does not carry them (the route-JS budget, scripts/audit-route-js.mjs; Today had 236 B of room before this): the photos of a held message,
 * the fresh-picture links, the dictation box of an edited message and the "ask first" buttons. They are drawn on the server too (the words are in the page at once). Tests that draw these cards mock this module to the real components.
 */
export const DictTextarea = dynamic(() => import("../voice-input/Dictatable").then((m) => m.DictTextarea));
export const MessagePhotos = dynamic(() => import("../catalogue/MessagePhotos").then((m) => m.MessagePhotos));
export const AskFirstActions = dynamic(() => import("../ask-first/AskFirstActions").then((m) => m.AskFirstActions));
