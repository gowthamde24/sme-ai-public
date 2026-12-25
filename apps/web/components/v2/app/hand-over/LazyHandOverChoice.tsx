"use client";

import dynamic from "next/dynamic";

/** "When a caller asks for a person" as a chunk of its own (only its own page draws it). */
export const HandOverChoice = dynamic(() => import("./HandOverChoice").then((m) => m.HandOverChoice));
