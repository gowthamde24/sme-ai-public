"use client";

import dynamic from "next/dynamic";

/** The one-screen Add leads as a chunk of its own (file reading, the columns and the consent question are only needed on this one page, so they are not in the route's first load). */
export const LazyAddLeads = dynamic(() => import("./AddLeads").then((m) => m.AddLeads));
