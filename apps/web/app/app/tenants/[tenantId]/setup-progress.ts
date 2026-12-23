import { readJar, writeJar } from "@/lib/mock/jar";

/**
 * How far the Owner got with the guided setup (/setup), per workspace, in one small cookie of this browser, so the SERVER can tell Today whether to show "Set up your assistant" or "Continue setup" (the wizard's own
 * memory is in the browser's storage, which a server cannot read). `started`: past the first screen; `done`: the last screen reached; `skipped`: "Set up later". A workspace not in it has not started. Checked on every
 * read, never trusted; nothing is sent anywhere. SERVER ONLY.
 */
export const PROGRESS_COOKIE = "sme_guided_setup";
export type SetupProgress = "none" | "started" | "done" | "skipped";
const MAX_KEPT = 8;
const DAYS = 365;
const STATES = ["started", "done", "skipped"] as const;

const parse = (v: unknown): Record<string, Exclude<SetupProgress, "none">> | null => {
  if (typeof v !== "object" || v === null || Array.isArray(v)) return null;
  const out: Record<string, Exclude<SetupProgress, "none">> = {};
  for (const [k, s] of Object.entries(v)) if (/^[0-9a-f-]{36}$/i.test(k) && (STATES as readonly unknown[]).includes(s)) out[k] = s as Exclude<SetupProgress, "none">;
  return out;
};

export async function readSetupProgress(tenantId: string): Promise<SetupProgress> {
  return (await readJar(PROGRESS_COOKIE, parse, {}))[tenantId] ?? "none";
}

/** `started` never takes the place of `done` or `skipped` (opening the setup again after finishing is not starting over). */
export async function writeSetupProgress(tenantId: string, state: Exclude<SetupProgress, "none">): Promise<SetupProgress> {
  const kept = await readJar(PROGRESS_COOKIE, parse, {});
  const now = kept[tenantId];
  if (state === "started" && (now === "done" || now === "skipped")) return now;
  const next = Object.fromEntries([...Object.entries(kept).filter(([k]) => k !== tenantId), [tenantId, state]].slice(-MAX_KEPT));
  await writeJar(PROGRESS_COOKIE, next, DAYS);
  return state;
}
