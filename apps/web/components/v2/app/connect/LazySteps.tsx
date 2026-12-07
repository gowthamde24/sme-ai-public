"use client";

import dynamic from "next/dynamic";

/** The step screens as chunks of their own: the start list stays light, and only the tool being set up loads its script. */
export const LazyFormSteps = dynamic(() => import("./FormSteps").then((m) => m.FormSteps));
export const LazyFacebookSteps = dynamic(() => import("./FacebookSteps").then((m) => m.FacebookSteps));
export const LazySheetSteps = dynamic(() => import("./SheetSteps").then((m) => m.SheetSteps));
/** The WhatsApp number's own form (the panel's WhatsApp row). */
export const LazyConnectWhatsapp = dynamic(() => import("../whatsapp/ConnectWhatsapp").then((m) => m.ConnectWhatsapp));
/** The lead sources' own cards (the Connect page's side panel shows one when a lead source has no step screen): a chunk of its own, loaded only when a panel opens it. */
export const LazySourceCards = dynamic(() => import("../lead-desk/SourceCards").then((m) => m.SourceCards));
