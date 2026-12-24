import { shownJobs, type Job } from "@/lib/jobs/types";
import { jobsScreens } from "@/lib/screens/flag";

/**
 * Is "Find customers" in the menu (owner, 23 Dec 2026: the Lead finder comes after launch)? By the rule of the AI Team list (`shownJobs`): only where the shop uses it. Jobs that cannot be read = not shown (the address works all the same); without the
 * Jobs screens there is nothing to ask, so the menu stays as it was. SERVER ONLY: the menu gets the answer as a missing module, so it has no code of its own for it.
 */
export const finderInMenu = (jobs: readonly Job[] | null): boolean => jobsScreens() === "off" || shownJobs(jobs ?? []).some((j) => j.kind === "researcher");

/** The pack the MENU reads, without the Lead finder. The page guards keep the full list. */
export const menuPack = <P extends { modules: readonly string[] }>(pack: P | null): P | null => (pack ? { ...pack, modules: pack.modules.filter((m) => m !== "lead_finder") } : null);
