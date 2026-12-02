"use client";

import dynamic from "next/dynamic";

/** The Limits controls as a chunk of their own (Settings is a page with a tight size budget; only the Owner on this one tab needs them). */
export const LimitsControls = dynamic(() => import("./LimitsControls").then((m) => m.LimitsControls));
