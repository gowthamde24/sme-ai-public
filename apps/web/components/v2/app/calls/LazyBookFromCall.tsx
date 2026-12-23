"use client";

import dynamic from "next/dynamic";

/**
 * The "Book this visit" form, as a chunk of its own: it is only drawn after the person presses "Book this visit" (Today's and the call pages' first loads do not carry it, nor the free-times picker inside it: the route-JS budget,
 * scripts/audit-route-js.mjs). Tests mock this module to the real component.
 */
export const BookFromCallForm = dynamic(() => import("./BookFromCall").then((m) => m.BookFromCallForm), { ssr: false });
