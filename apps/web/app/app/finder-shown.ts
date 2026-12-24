import { cache } from "react";

import { readJobs } from "@/lib/api/jobs";
import { finderInMenu } from "@/lib/lead-finder/in-menu";

import { readFinderAccessCached } from "./frame-data";

/** May a page speak of the Lead finder ("Find businesses near ...")? Only where the API says it is on AND the shop uses it (the menu's rule): asked once per request, and a read that fails is "no". The shop's jobs are read only where it is on. */
export const readFinderShown = cache(async (token: string, tenantId: string): Promise<boolean> => {
  try {
    return (await readFinderAccessCached(token, tenantId)).access === "on" && finderInMenu(await readJobs(token, tenantId));
  } catch {
    return false;
  }
});
