"use client";

import dynamic from "next/dynamic";

/** The job's questions editor as a chunk of its own: one card of one page, drawn only for a job the API gives questions for, so it is not in the first load of the route (the route-JS budget counts that). */
export const JobQuestions = dynamic(() => import("./JobQuestions").then((m) => m.JobQuestions));
