"use client";

import dynamic from "next/dynamic";

/**
 * The older command bar of Today is drawn only when the new design (v6) is off (`v6 ? null`): it is a chunk of its own, loaded when it is drawn and never otherwise
 * (29 Dec 2026, speed table: it was about 13 KB of script on every phone for a bar the page never drew; the route's first-load budget had no room left).
 */
export const CommandBar = dynamic(() => import("./CommandBar").then((m) => m.CommandBar));
