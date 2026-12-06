"use client";

import dynamic from "next/dynamic";

/** The step screens as chunks of their own: the start list stays light, and only the tool being set up loads its script. */
export const LazyFormSteps = dynamic(() => import("./FormSteps").then((m) => m.FormSteps));
export const LazyFacebookSteps = dynamic(() => import("./FacebookSteps").then((m) => m.FacebookSteps));
export const LazySheetSteps = dynamic(() => import("./SheetSteps").then((m) => m.SheetSteps));
