"use client";

import dynamic from "next/dynamic";

/** "Who does it" as a chunk of its own: the task and job pages have almost no room, and only the Owner or an Admin in a workspace with more than one AI employee needs it. */
export const AssignPicker = dynamic(() => import("./AssignPicker").then((m) => m.AssignPicker));
