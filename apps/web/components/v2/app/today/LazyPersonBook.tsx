"use client";

import dynamic from "next/dynamic";

/**
 * "Book this visit" on Today (PersonBook) as a chunk of its own: Today's first load does not carry it (the route-JS budget, scripts/audit-route-js.mjs). While it loads, and if it fails to load, nothing is drawn in its place:
 * the card's own title already says the caller wants to visit, and PersonCard has already hidden or kept the Visits link, so no button appears and then goes. Tests mock this module to the real component.
 */
export const PersonBook = dynamic(() => import("./PersonBook").then((m) => m.PersonBook, () => () => null), { ssr: false, loading: () => null });
