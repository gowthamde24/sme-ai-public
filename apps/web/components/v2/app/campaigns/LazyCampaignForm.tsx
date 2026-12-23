"use client";

import dynamic from "next/dynamic";

/** The reminder form as a chunk of its own, like the offer form (LazyOffer): the route-JS budget counts a page's first load, and only the pages that make or change a reminder ever load it. */
export const CampaignForm = dynamic(() => import("./CampaignForm").then((m) => m.CampaignForm));
