"use client";

import dynamic from "next/dynamic";

/** The report of a finished task as a chunk of its own: a task that waits for an approval or is running has none (the route-JS budget counts what a page loads first). It is still drawn on the server. */
export const TaskReport = dynamic(() => import("./TaskReport").then((m) => m.TaskReport));
