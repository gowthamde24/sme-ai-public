"use client";

import dynamic from "next/dynamic";

/**
 * The caller's number box, as a chunk of its own for Today: it is only drawn on a card of a caller who asked to be called back (Today's first load does not carry it: the route-JS budget, scripts/audit-route-js.mjs).
 * The Calls page imports `CallBackBox` itself. Tests mock this module to the real component.
 */
export const CallBackBox = dynamic(() => import("./CallBackBox").then((m) => m.CallBackBox), { ssr: false });
