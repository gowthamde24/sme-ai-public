"use client";

import dynamic from "next/dynamic";

/** The "Test lead" note as a chunk of its own: only a lead a Test button made draws it, so the lead's page does not load it for everyone (the route-JS budget counts the first load). */
export const TestLeadBar = dynamic(() => import("./TestLeadBar").then((m) => m.TestLeadBar));
