"use client";

import dynamic from "next/dynamic";

/** The "assistant is away" message as a chunk of its own: one part of one screen, so it is not in the first load of the route (the route-JS budget counts that). */
export const AwayReply = dynamic(() => import("./AwayReply").then((m) => m.AwayReply));
