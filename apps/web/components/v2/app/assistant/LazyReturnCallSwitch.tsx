"use client";

import dynamic from "next/dynamic";

/** A chunk of its own: one small part of one screen, not in the first load of the route. */
export const ReturnCallSwitch = dynamic(() => import("./ReturnCallSwitch").then((m) => m.ReturnCallSwitch));
