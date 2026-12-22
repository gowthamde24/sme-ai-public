import type { Policy } from "./types";

/**
 * Where the calling hours a rule really follows can be changed, with that part of Settings open. One set wins and the API names it (`policy.hours.from`): the call settings' own hours when they exist, else the assistant's hours (C1,
 * 22 Dec 2026). Changing the other set would change nothing, so the link opens only the one that counts. Straight to /settings/all: the short address goes there anyway, and a redirect may lose the part after "#".
 */
export const hoursPlace = (base: string, from: Policy["hours"]["from"]): string => `${base}/settings/all?section=assistant${from === "call_settings" ? "&open=calls#advanced" : "#behaviour"}`;
