"use client";

import dynamic from "next/dynamic";

/**
 * The parts of the Campaigns pages, each a chunk of its own (the route-JS budget counts a page's first load). Eight routes share these pages, and each used to carry the forms of all the others. Drawn on the server as before, so the first
 * paint, the names a screen reader hears and the place on the page are the same; a page only loads the script of the part it shows.
 */
export const ApprovalPanel = dynamic(() => import("./ApprovalPanel").then((m) => m.ApprovalPanel));
export const AudiencePanel = dynamic(() => import("./AudiencePanel").then((m) => m.AudiencePanel));
export const CallList = dynamic(() => import("./CallList").then((m) => m.CallList));
export const CampaignForm = dynamic(() => import("./CampaignForm").then((m) => m.CampaignForm));
