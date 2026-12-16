import { ApiRequestError, apiRequest } from "@/lib/api/client";
import { bool, int, list, oneOf, optIso, optStr, rec, str, word } from "@/lib/api/shape";
import { requireUser } from "@/lib/auth/session";
import { staffConsole } from "@/lib/screens/flag";

import { type SignupSettings, readSignup } from "./launch-settings";
import { type Result, attempt } from "./source";
import type { StaffRole } from "./types";

/**
 * The LAUNCH switch in the staff console (owner, 14 Dec 2026; C1's docs/contracts/launch.md): `GET /v1/admin/launch` (owner, support) is the state and the pre-flight list (green / amber / red / info, from real state:
 * never a value or a key); `POST /v1/admin/launch/open {confirm: "LAUNCH", reason}` and `.../close {confirm: "CLOSE", reason}` are the OWNER's, with the typed word and a reason; no authenticator code per action (asked at
 * sign-in only). Opening also opens the assistant to every workspace; closing only closes sign-ups. SERVER ONLY.
 */
export const PREFLIGHT_STATUSES = ["green", "amber", "red", "info"] as const;
export type PreflightStatus = (typeof PREFLIGHT_STATUSES)[number];
export type PreflightItem = { key: string; label: string; status: PreflightStatus; ok: boolean; detail: string | null };
export type LaunchState = { open: boolean; since: string | null; by: string | null; closedAt: string | null; waitlistCount: number; preflight: PreflightItem[]; signup: SignupSettings | null };
export const CONFIRM_WORD = { open: "LAUNCH", close: "CLOSE" } as const;
export type LaunchKind = keyof typeof CONFIRM_WORD;

export function parseLaunchState(raw: unknown): LaunchState {
  const o = rec(raw, "launch");
  return {
    open: bool(o.open, "open"),
    since: optIso(o.since, "since"),
    by: optStr(o.by, "by", 200),
    closedAt: optIso(o.closed_at, "closed_at"),
    waitlistCount: o.waitlist_count === undefined || o.waitlist_count === null ? 0 : int(o.waitlist_count, "waitlist_count"),
    preflight: list(o.preflight, "preflight", 60).map((r) => {
      const x = rec(r, "preflight item");
      return { key: word(x.key, "preflight key", 60), label: str(x.label, "preflight label", 200), status: oneOf(x.status, PREFLIGHT_STATUSES, "preflight status"), ok: bool(x.ok, "preflight ok"), detail: optStr(x.detail, "preflight detail", 500) };
    }),
    signup: readSignup(o.signup), // C1's #1518: optional (today's production has none); a broken one is no card, never a broken page
  };
}

/** The made-up state for the screens without the API (STAFF_CONSOLE unset or mock): closed, with a pre-flight of each colour. */
export function sampleLaunchJson() {
  return {
    open: false,
    since: null,
    by: null,
    closed_at: null,
    waitlist_count: 42,
    preflight: [
      { key: "api", label: "API answering", status: "green", ok: true, detail: null },
      { key: "auth_signups", label: "Login service allows new users", status: "red", ok: false, detail: "Supabase, Authentication: turn on “Allow new users to sign up” before you launch." },
      { key: "phone_code", label: "Phone codes", status: "amber", ok: true, detail: "Test sender: codes are not really sent." },
      { key: "waitlist", label: "Waiting list", status: "info", ok: true, detail: "42 people are waiting." },
    ],
    signup: { phone_required: true, free_start_paise: 10000, email_only_paise: 3000, free_start_daily_cap: 100, email_only_daily_cap: 50, free_starts_today: 7 },
  };
}

export async function readLaunchState(role: StaffRole): Promise<Result<LaunchState>> {
  if (staffConsole() === "on") {
    const t = (await requireUser()).accessToken;
    return attempt(async () => parseLaunchState(await apiRequest("/v1/admin/launch", t)), "launch");
  }
  return attempt(async () => {
    if (role !== "owner" && role !== "support") throw new ApiRequestError(403, "forbidden", "Not allowed for this role.");
    return parseLaunchState(sampleLaunchJson());
  }, "launch");
}

/** What the screen says after a press: done, or one closed word (the API's, or the form's own). */
export const LAUNCH_OUTCOMES = ["opened", "closed", "confirm_mismatch", "reason", "already", "not_owner", "failed", "signed_out"] as const;
export type LaunchOutcome = (typeof LAUNCH_OUTCOMES)[number];

/** Press the button (the owner): the typed word and the reason, checked here and again by the API. */
export async function pressLaunch(kind: LaunchKind, confirm: string, reason: string): Promise<LaunchOutcome> {
  if (confirm.trim() !== CONFIRM_WORD[kind]) return "confirm_mismatch";
  const why = reason.trim();
  if (why.length < 3 || why.length > 300) return "reason";
  if (staffConsole() !== "on") return kind === "open" ? "opened" : "closed"; // the made-up console: nothing is sent
  const t = (await requireUser()).accessToken;
  try {
    await apiRequest(`/v1/admin/launch/${kind}`, t, { method: "POST", body: JSON.stringify({ confirm: CONFIRM_WORD[kind], reason: why }) });
    return kind === "open" ? "opened" : "closed";
  } catch (error) {
    if (error instanceof ApiRequestError) {
      if (error.status === 401) return "signed_out";
      if (error.status === 403) return "not_owner";
      if (error.status === 409) return "already";
      if (error.code === "confirm_mismatch") return "confirm_mismatch";
    }
    return "failed";
  }
}
