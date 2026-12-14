import { apiPublicRequest } from "@/lib/api/client";

/**
 * THE LAUNCH SWITCH (owner, 14 Dec 2026; C1's docs/contracts/launch.md): the product goes public when the owner presses ONE button in the staff console; nothing is redeployed. The site and the app read
 * `GET /v1/public/launch` at REQUEST time (never baked in at build) and keep it 20 seconds per server instance. Closed unless the API says open: a failure keeps the last answer, with none it is closed.
 * The build setting `NEXT_PUBLIC_SIGNUP_OPEN` says which: `auto` = follow the switch (what the deploy scripts build, staging and production), `0` = never (the hard override), unset or anything else = open as it always was
 * (a local stack, the real-stack runs, the tests). SERVER ONLY.
 */
export type Launch = { open: boolean; since: string | null };
export const CLOSED: Launch = { open: false, since: null };
const KEEP_MS = 20_000;

let last: { value: Launch; at: number } | null = null;

/** The API's answer, checked: `{open: false}` or `{open: true, since}`; anything else is closed. */
export function parseLaunch(json: unknown): Launch {
  const r = typeof json === "object" && json !== null ? (json as Record<string, unknown>) : {};
  if (r.open !== true) return CLOSED;
  const since = typeof r.since === "string" && /^\d{4}-\d{2}-\d{2}T/.test(r.since) && !Number.isNaN(Date.parse(r.since)) ? r.since : null;
  return { open: true, since };
}

export type SignupMode = "never" | "switch" | "open";
/** What the build setting says: `0` never, `auto` the switch, anything else (or nothing) open. */
export const signupMode = (value: string | undefined = process.env.NEXT_PUBLIC_SIGNUP_OPEN): SignupMode => (value === "0" ? "never" : value === "auto" ? "switch" : "open");

/** The switch as the API says it (with the hard "never" applied); only `auto` builds ask. */
export async function readLaunch(now: number = Date.now()): Promise<Launch> {
  const mode = signupMode();
  if (mode === "never") return CLOSED;
  if (mode === "open") return { open: true, since: null };
  if (last && now - last.at < KEEP_MS) return last.value;
  try {
    const value = parseLaunch(await apiPublicRequest("/v1/public/launch"));
    last = { value, at: now };
    return value;
  } catch {
    // the API could not be asked: the last answer stands (kept a little longer), with none it is closed
    return last?.value ?? CLOSED;
  }
}

/** Is public sign-up open now? (The sign-up page and its two actions; replaces the build-time check.) */
export async function signupOpen(): Promise<boolean> {
  return (await readLaunch()).open;
}

/** Does the public site show its after-launch words (Start free, no early access)? Only when the switch is really open: a build that is merely "open" (a local stack, unset) keeps the site's words as they are. */
export async function siteLaunched(): Promise<boolean> {
  return signupMode() === "switch" && (await readLaunch()).open;
}

/** For tests: forget the kept answer. */
export function forgetLaunch(): void {
  last = null;
}
