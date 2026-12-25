"use client";

import dynamic from "next/dynamic";

/** The opening hours form as a chunk of its own: one view of Visits (`?view=hours`), so the day's visits do not carry it in the first load of the route (the route-JS budget counts that). Tests mock this module to the real component. */
export const HoursForm = dynamic(() => import("./HoursForm").then((m) => m.HoursForm));
