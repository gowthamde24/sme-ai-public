"use client";

import dynamic from "next/dynamic";

/**
 * "Book this visit" as a chunk of its own for Today: it is only drawn on the card of a caller who asked for a visit, so Today's first load does not carry it (the route-JS budget, scripts/audit-route-js.mjs).
 * The Calls panel imports `BookThisVisit` itself. Tests mock this module to the real component.
 */
export const BookThisVisit = dynamic(() => import("./BookThisVisit").then((m) => m.BookThisVisit), { ssr: false });
