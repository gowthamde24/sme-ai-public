"use client";

import dynamic from "next/dynamic";

/** The refusal-check buttons as a chunk of their own for Today (the route-JS budget counts the first load). Tests mock this module to the real component. */
export const RefusalButtons = dynamic(() => import("./RefusalButtons").then((m) => m.RefusalButtons), { ssr: false });
